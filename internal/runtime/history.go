package runtime

import (
	"agent-kit/internal/palace"
	"bufio"
	"database/sql"
	"encoding/json"
	"errors"
	"io"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// Only explicit user/assistant text from pre-installation JSONL histories.
// No tool payloads, system messages, reasoning traces or active transcripts.
func (e *Engine) importHistory(p string, src Source) error {
	compressed := strings.HasSuffix(p, ".jsonl.zst")
	if src.Before == 0 || (!compressed && filepath.Ext(p) != ".jsonl") {
		return nil
	}
	digest := palace.Digest(p)
	if mark := e.Sources[digest]; mark == "blocked" || mark == "history-v2" {
		return nil
	}
	f, err := os.Open(p)
	if err != nil {
		return err
	}
	defer f.Close()
	info, err := f.Stat()
	if err != nil || info.ModTime().Unix() >= src.Before {
		return err
	}
	var source io.Reader = f
	var decoder *exec.Cmd
	if compressed {
		decoder = exec.Command("zstd", "-dcq")
		decoder.Stdin = f
		source, err = decoder.StdoutPipe()
		if err != nil {
			return err
		}
		if err = decoder.Start(); err != nil {
			return err
		}
		defer func() {
			if decoder.ProcessState == nil {
				decoder.Process.Kill()
				decoder.Wait()
			}
		}()
	}
	scan := bufio.NewScanner(source)
	scan.Buffer(nil, 64<<20)
	var previous string
	for scan.Scan() {
		var row struct {
			Type, Timestamp, Role, Text string
			Payload                     struct {
				Type, Message string
				Item          struct {
					Type, Phase string
					Content     []struct{ Type, Text string }
				}
			}
			Message struct {
				Role    string
				Content json.RawMessage
			}
		}
		if json.Unmarshal(scan.Bytes(), &row) != nil {
			continue
		}
		stamp, err := time.Parse(time.RFC3339Nano, row.Timestamp)
		if err != nil || stamp.Unix() >= src.Before {
			continue
		}
		role, text := row.Role, row.Text
		switch row.Type {
		case "event_msg":
			switch row.Payload.Type {
			case "item_completed":
				item := row.Payload.Item
				switch item.Type {
				case "UserMessage":
					role = "user"
				case "AgentMessage":
					if item.Phase != "" && item.Phase != "final_answer" {
						continue
					}
					role = "assistant"
				default:
					continue
				}
				var parts []string
				for _, part := range item.Content {
					if strings.EqualFold(part.Type, "text") {
						parts = append(parts, part.Text)
					}
				}
				text = strings.Join(parts, "\n")
			case "user_message":
				role, text = "user", row.Payload.Message
			case "agent_message":
				role, text = "assistant", row.Payload.Message
			default:
				continue
			}
		case "user", "assistant":
			role = row.Message.Role
			if json.Unmarshal(row.Message.Content, &text) != nil {
				var parts []struct{ Type, Text string }
				if json.Unmarshal(row.Message.Content, &parts) != nil {
					continue
				}
				for _, part := range parts {
					if part.Type == "text" {
						text += part.Text + "\n"
					}
				}
			}
		case "", "message":
		default:
			continue
		}
		if (role != "user" && role != "assistant") || strings.TrimSpace(text) == "" || palace.Sensitive(text) || len(text) > 1<<20 {
			continue
		}
		if strings.HasPrefix(text, "<environment_context>") || strings.Contains(text, "<INSTRUCTIONS>") {
			continue
		}
		id := palace.Digest(digest + row.Timestamp + role + text)[:24]
		var links []string
		if role == "assistant" && previous != "" {
			links = []string{previous}
		}
		if role == "user" {
			previous = id
		}
		if _, exists := e.Get(id); exists {
			continue
		}
		if _, err = e.Put(palace.Record{ID: id, At: stamp.UTC().Format(time.RFC3339Nano), Kind: "episode", Source: p, Text: text, Context: unique([]string{src.Domain, role}), Links: links}); err != nil {
			return err
		}
	}
	if err := scan.Err(); err != nil {
		return err
	}
	if decoder != nil {
		if err := decoder.Wait(); err != nil {
			return errors.New("histórico zstd inválido")
		}
	}
	e.Sources[digest] = "history-v2"
	e.Dirty = true
	return nil
}

// OpenCode 2 stores prompts on the message and responses as individual parts.
// Use a point-in-time, read-only query and never select reasoning or tool rows.
func (e *Engine) importOpenCode(src Source) error {
	if src.Before <= 0 {
		return errors.New("importação requer data de corte")
	}
	key := palace.Digest(src.Path)
	if e.Sources[key] != "" {
		return nil
	}
	uri := url.URL{Scheme: "file", Path: src.Path, RawQuery: "mode=ro&_query_only=1"}
	db, err := sql.Open("sqlite3", uri.String())
	if err != nil {
		return err
	}
	defer db.Close()
	rows, err := db.Query(`SELECT m.session_id,m.id,m.type,m.time_created,coalesce(p.ordinal,-1),
 CASE WHEN m.type='user' THEN json_extract(m.data,'$.text') ELSE json_extract(p.data,'$.text') END
 FROM session_message m LEFT JOIN session_part p ON m.type='assistant' AND p.message_id=m.id AND p.type='text'
 WHERE (m.type='user' OR p.type='text') AND m.time_created<? AND m.time_updated<? AND coalesce(p.time_updated,0)<?
 ORDER BY m.session_id,m.seq,p.ordinal`, src.Before*1000, src.Before*1000, src.Before*1000)
	if err != nil {
		return err
	}
	defer rows.Close()
	previous := map[string]string{}
	for rows.Next() {
		var session, id, role string
		var text sql.NullString
		var at, n int64
		if err = rows.Scan(&session, &id, &role, &at, &n, &text); err != nil {
			return err
		}
		if strings.TrimSpace(text.String) == "" || palace.Sensitive(text.String) || len(text.String) > 1<<20 {
			continue
		}
		record := palace.Record{ID: palace.Digest("opencode/" + id + "/" + strconv.FormatInt(n, 10))[:24], At: time.UnixMilli(at).UTC().Format(time.RFC3339Nano), Kind: "episode", Source: src.Path, Text: text.String, Context: unique([]string{src.Domain, role, "opencode"})}
		if role == "user" {
			previous[session] = record.ID
		} else if previous[session] != "" {
			record.Links = []string{previous[session]}
		}
		if _, ok := e.Get(record.ID); ok {
			continue
		}
		if _, err = e.Put(record); err != nil {
			return err
		}
	}
	if err = rows.Err(); err != nil {
		return err
	}
	e.Sources[key] = "imported"
	e.Dirty = true
	return nil
}
