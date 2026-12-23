package main

import (
	"agent-kit/internal/palace"
	kit "agent-kit/internal/runtime"
	"bufio"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"strings"
)

type object = map[string]any

func str(v any) string { s, _ := v.(string); return s }
func hook(client string) error {
	if client != "codex" && client != "claude" {
		return fmt.Errorf("cliente desconhecido")
	}
	if os.Getenv("AGENT_KIT_WORKER") == "1" {
		return nil
	}
	var event object
	if err := json.NewDecoder(io.LimitReader(os.Stdin, 8<<20)).Decode(&event); err != nil {
		return err
	}
	name := str(event["hook_event_name"])
	id := str(event["session_id"])
	if id == "" {
		return nil
	}
	op := map[string]string{"SessionStart": "start", "UserPromptSubmit": "prompt", "Context": "context", "Stop": "stop", "SessionEnd": "end", "PostToolUse": "tool", "PreCompact": "compact", "PostCompact": "compact", "Interrupt": "interrupt"}[name]
	if op == "" {
		return nil
	}
	r := kit.Request{Op: "hook", Session: client + "-" + palace.Digest(id)[:24], Cwd: str(event["cwd"]), Event: op}
	switch op {
	case "prompt":
		r.Text = str(event["prompt"])
	case "stop":
		r.Text = str(event["last_assistant_message"])
	case "tool":
		r.Text = str(event["tool_name"])
	}
	reply := send(r)
	text := str(reply.Result)
	if reply.Error != "" {
		text = "Agent Kit indisponível. Não presuma leitura ou gravação de memória."
	}
	if reply.Error == "" &&
		(op == "start" || op == "prompt" && aboutCapabilities.MatchString(r.Text)) {
		if report := inventory(r.Session, r.Cwd, client); report != "" {
			text += "\n" + report
		}
	}
	if (op == "start" || op == "prompt") && text != "" {
		return json.NewEncoder(os.Stdout).Encode(object{"hookSpecificOutput": object{"hookEventName": name, "additionalContext": text}})
	}
	return nil
}

var tools = map[string]string{
	"search": "Busca pessoal por texto, projeto e relações. Use a sessão informada pelo hook.",
	"read":   "Abre uma memória pelo id.", "related": "Consulta o grafo por id ou entidade.",
	"remember": "Adiciona conhecimento local com proveniência e referências. Nunca grave segredos.",
	"active":   "Consulta tarefas em andamento.", "claim": "Reserva arquivos antes de editar.",
	"release": "Libera a reserva.", "focus": "Define contextos explícitos.",
	"handoff": "Registra continuidade.", "propose": "Propõe mudança para aprovação humana.",
	"research": "Enfileira uma pesquisa.", "inbox": "Consulta pendências.", "session": "Consulta modo da sessão.",
}

func definitions() []object {
	defs := []object{}
	for op, desc := range tools {
		props := object{}
		required := []string{"session"}
		fields := "session"
		switch op {
		case "related", "read":
			fields += " id"
			required = append(required, "id")
		case "search":
			fields += " text context history"
		case "remember", "handoff", "propose", "research":
			fields += " text context links source kind replaces due"
			required = append(required, "text")
		case "claim":
			fields += " text files cwd"
			required = append(required, "text", "files")
		case "focus":
			fields += " context"
			required = append(required, "context")
		}
		for _, key := range strings.Fields(fields) {
			schema := object{"type": "string"}
			if key == "history" {
				schema["type"] = "boolean"
			}
			if key == "context" || key == "files" || key == "links" {
				schema = object{"type": "array", "items": object{"type": "string"}}
			}
			props[key] = schema
		}
		defs = append(defs, object{"name": op, "description": desc, "inputSchema": object{"type": "object", "properties": props, "required": required, "additionalProperties": false}})
	}
	return defs
}
func mcp() error {
	return serveMCP(os.Stdin, os.Stdout)
}
func serveMCP(in io.Reader, out io.Writer) error {
	tasks := taskStore{entries: make(map[string]*task)}
	modern := false
	sc := bufio.NewScanner(in)
	sc.Buffer(nil, 3<<20)
	enc := json.NewEncoder(out)
	for sc.Scan() {
		var req struct {
			ID     any
			Method string
			Params struct {
				Name            string
				Arguments       kit.Request
				ProtocolVersion string
				TaskID          string
				Meta            struct {
					Client struct {
						Extensions map[string]object
					} `json:"io.modelcontextprotocol/clientCapabilities"`
				} `json:"_meta"`
			}
		}
		if json.Unmarshal(sc.Bytes(), &req) != nil {
			continue
		}
		if req.ID == nil {
			continue
		}
		reply := object{"jsonrpc": "2.0", "id": req.ID}
		switch req.Method {
		case "server/discover":
			modern = true
			reply["result"] = object{
				"supportedVersions": []string{"2026-07-28"},
				"capabilities":      object{"tools": object{}, "extensions": object{tasksExtension: object{}}},
				"_meta":             object{"io.modelcontextprotocol/serverInfo": object{"name": "agent-kit", "version": "1.0.0"}},
				"ttlMs":             0, "cacheScope": "private",
			}
		case "initialize":
			modern = false
			version := req.Params.ProtocolVersion
			switch version {
			case "2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25":
			default:
				version = "2025-11-25"
			}
			reply["result"] = object{"protocolVersion": version, "serverInfo": object{"name": "agent-kit", "version": "1.0.0"}, "capabilities": object{"tools": object{}}}
		case "ping":
			reply["result"] = object{}
		case "tools/list":
			reply["result"] = object{"tools": definitions()}
		case "tools/call":
			r := req.Params.Arguments
			r.Op = req.Params.Name
			if _, ok := tools[r.Op]; !ok || r.Session == "" {
				reply["error"] = object{"code": -32602, "message": "Ferramenta ou sessão inválida"}
				break
			}
			if modern && req.Params.Meta.Client.Extensions[tasksExtension] != nil && (r.Op == "search" || r.Op == "related") {
				reply["result"] = tasks.query(r)
			} else {
				reply["result"] = toolResult(send(r))
			}
		case "tasks/get", "tasks/cancel":
			if !modern {
				reply["error"] = object{"code": -32601, "message": "Extensão de tarefas indisponível"}
			} else if result, ok := tasks.poll(req.Params.TaskID, req.Method == "tasks/cancel"); ok {
				reply["result"] = result
			} else {
				reply["error"] = object{"code": -32602, "message": "Tarefa desconhecida ou expirada"}
			}
		default:
			reply["error"] = object{"code": -32601, "message": fmt.Sprintf("Método desconhecido: %s", req.Method)}
		}
		if result, ok := reply["result"].(object); modern && ok && result["resultType"] == nil {
			result["resultType"] = "complete"
		}
		if err := enc.Encode(reply); err != nil {
			return err
		}
	}
	return sc.Err()
}
