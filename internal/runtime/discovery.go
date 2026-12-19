package runtime

import (
	"agent-kit/internal/palace"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"time"
	"unicode/utf8"
)

type Source struct {
	Path   string
	Kind   string
	Domain string
	Before int64
}
type Config struct {
	Sources         []Source
	AIMemory        bool
	IntervalSeconds int
	BackupDir       string
	Retain          int
	Providers       []Provider
	Notify          bool
	StopAt          float64
	ExpiringStopAt  float64
	Reserve         float64
}

func ReadConfig(root string) (Config, error) {
	c := Config{IntervalSeconds: 120, Retain: 14}
	err := palace.Load(filepath.Join(root, "config.json"), &c)
	if os.IsNotExist(err) {
		err = palace.Save(filepath.Join(root, "config.json"), c)
	}
	if c.StopAt < 0 || c.StopAt > 100 || c.ExpiringStopAt < 0 || c.ExpiringStopAt > 100 || c.Reserve < 0 || c.Reserve > 100 {
		return c, errors.New("orçamento fora do intervalo 0 a 100")
	}
	if c.IntervalSeconds < 15 || c.Retain < 1 {
		return c, errors.New("intervalo mínimo 15s, retenção mínima 1")
	}
	return c, err
}
func (e *Engine) status() map[string]any {
	return map[string]any{"palace": e.Vault, "records": e.Count(), "invalid": e.Invalid, "active": len(e.active()), "pending": len(e.Queue), "providers": len(e.Config.Providers), "last_backup": e.LastBackup, "warning": e.Warning, "busy": e.Busy, "notices": len(e.inbox()), "sources": len(e.Config.Sources), "ai_memory": e.Config.AIMemory}
}

// AI Memory is an optional, read-only federation. Never replay raw harness logs.
func (e *Engine) search(q string, ctx []string, history bool, n int) []palace.Record {
	out := e.Search(q, ctx, history, n)
	terms := palace.Words(q)
	if e.Config.AIMemory && e.Generation == 0 && len(terms) > 0 && !palace.Sensitive(q) {
		timeout, cancel := context.WithTimeout(context.Background(), 900*time.Millisecond)
		defer cancel()
		b, err := exec.CommandContext(timeout, "ai-memory", "search", "--global", "--json", "-n", "3", strings.Join(terms, " OR ")).Output()
		var hits []struct{ Project, Path, Snippet string }
		if err == nil && json.Unmarshal(b, &hits) == nil {
			for _, h := range hits {
				if !palace.Sensitive(h.Snippet) {
					out = append(out, palace.Record{Kind: "external", ID: "ai-memory/" + h.Path, Context: []string{h.Project}, Text: clip(h.Snippet, 550)})
				}
			}
		}
	}
	return out
}
func (e *Engine) scan(src Source) error {
	if !filepath.IsAbs(src.Path) || src.Path == "/" || palace.Hidden(src.Path) && src.Kind != "ai-memory" {
		return errors.New("fonte inválida")
	}
	real, err := filepath.EvalSymlinks(src.Path)
	if err != nil || real != src.Path {
		return errors.New("fonte ausente ou link")
	}
	if src.Kind == "opencode" {
		return e.importOpenCode(src)
	}
	if src.Kind != "project" && src.Kind != "library" && src.Kind != "ai-memory" && src.Kind != "experience" && src.Kind != "history" {
		return errors.New("tipo de fonte inválido")
	}
	return filepath.WalkDir(src.Path, func(p string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if p == e.Root || p == e.Config.BackupDir || palace.Hidden(p) && p != src.Path {
			if d.IsDir() {
				return fs.SkipDir
			}
			return nil
		}
		var text string
		kind := src.Kind
		if d.IsDir() {
			if kind != "project" {
				return nil
			}
			if _, err := os.Lstat(filepath.Join(p, ".git")); err != nil {
				return nil
			}
			text = "# " + filepath.Base(p) + "\n" + p
			for _, name := range []string{"go.mod", "pyproject.toml", "package.json", "Cargo.toml", "pom.xml", "requirements.txt", "Gemfile", "composer.json", "Dockerfile"} {
				if _, err := os.Lstat(filepath.Join(p, name)); err == nil {
					text += "\n" + name
				}
			}
		} else {
			if !d.Type().IsRegular() {
				return nil
			}
			if kind == "history" {
				return e.importHistory(p, src)
			}
			ext := strings.ToLower(filepath.Ext(p))
			if ext != ".md" && ext != ".txt" {
				return nil
			}
			if kind == "project" && strings.ToLower(d.Name()) != "readme.md" && d.Name() != "AGENTS.md" {
				return nil
			}
			if kind == "ai-memory" && strings.HasPrefix(d.Name(), "_") {
				return nil
			}
			info, err := d.Info()
			if err != nil || info.Size() > 512<<10 {
				return nil
			}
			if kind == "ai-memory" && src.Before > 0 && info.ModTime().Unix() >= src.Before {
				return nil
			}
			b, err := os.ReadFile(p)
			if err != nil || !utf8.Valid(b) {
				return nil
			}
			text = string(b)
			if kind == "ai-memory" || kind == "project" {
				kind = "observation"
			}
		}
		if strings.TrimSpace(text) == "" || palace.Sensitive(text) {
			return nil
		}
		digest := palace.Digest(text)
		key := palace.Digest(p)
		old, previous, _ := strings.Cut(e.Sources[key], "/")
		if old == digest || old == "blocked" {
			return nil
		}
		tags := []string{src.Domain}
		if src.Kind == "project" {
			dir := p
			if !d.IsDir() {
				dir = filepath.Dir(p)
			}
			tags = append([]string{project(dir)}, tags...)
		}
		if e.blocked(tags) {
			return nil
		}
		if _, ok := e.Get(previous); !ok {
			previous = ""
		}
		id := palace.Digest(key + digest + previous)[:24]
		if _, ok := e.Get(id); !ok {
			if _, err = e.Put(palace.Record{ID: id, Kind: kind, Text: text, Context: unique(tags), Source: p, Confidence: "observed", Replaces: previous}); err != nil {
				return err
			}
		}
		e.Sources[key] = digest + "/" + id
		e.Dirty = true
		return nil
	})
}
func (e *Engine) maintain(force bool) (any, error) {
	if err := e.Refresh(); err != nil {
		return nil, err
	}
	var problems []string
	for i, src := range e.Config.Sources {
		if err := e.scan(src); err != nil {
			problems = append(problems, fmt.Sprintf("fonte %d: %v", i, err))
		}
	}
	for _, v := range e.Query("SELECT record FROM docs d WHERE kind IN ('goal','reminder','intention') AND " + palace.Live) {
		when, err := time.Parse(time.RFC3339, v.Due)
		if err == nil && time.Now().After(when) {
			e.notify(v.ID)
		}
	}
	if len(e.Config.Providers) > 0 && time.Now().Unix()-e.LastReview >= 7*86400 {
		for _, v := range e.Query("SELECT record FROM docs d WHERE kind IN ('goal','interest','project','preference','experience') AND " + palace.Live + " ORDER BY at DESC LIMIT 12") {
			if v.Kind == "interest" {
				e.enqueue("research", v.ID)
			} else {
				e.enqueue("review", v.ID)
			}
		}
		e.LastReview = time.Now().Unix()
	}
	if time.Now().Unix()-e.LastCheckpoint >= 3600 || force {
		if err := e.checkpoint(); err != nil {
			problems = append(problems, err.Error())
		} else {
			e.LastCheckpoint = time.Now().Unix()
		}
		if e.Config.BackupDir != "" && time.Now().Unix()-e.LastBackup >= 86400 {
			if _, err := e.backup(); err != nil {
				problems = append(problems, err.Error())
			}
		}
	}
	if e.Config.Notify && time.Now().Unix() >= e.QuietUntil && len(e.inbox()) > 0 {
		id := e.inbox()[0].ID
		if !e.Seen["notified/"+id] {
			ctx, cancel := context.WithTimeout(context.Background(), time.Second)
			defer cancel()
			if exec.CommandContext(ctx, "notify-send", "Agent Kit", "Há atualizações no palácio. Consulte agent-kit inbox.").Run() == nil {
				e.Seen["notified/"+id] = true
			}
		}
	}
	e.Dirty = true
	e.Warning = strings.Join(problems, "; ")
	return e.status(), nil
}

func (e *Engine) Maintenance() {
	e.Lock()
	defer e.Unlock()
	if _, err := e.maintain(false); err != nil {
		e.Warning = err.Error()
	}
	if err := e.save(); err != nil {
		e.Warning = err.Error()
	}
}
