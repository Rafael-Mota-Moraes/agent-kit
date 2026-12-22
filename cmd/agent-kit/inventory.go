package main

import (
	"agent-kit/internal/palace"
	kit "agent-kit/internal/runtime"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"time"
)

var aboutCapabilities = regexp.MustCompile("(?i)capacidades?|ferramentas?|habilidades?|inventário|consegue fazer|recursos disponíveis")

// A sonda usa o PATH do cliente. O PATH do daemon pode ser diferente.
// Só publica metadados de uma lista fechada, sem caminhos, argumentos ou valores de configuração.
func inventory(session, cwd, client string) string {
	state := send(kit.Request{Op: "session", Session: session})
	status, ok := state.Result.(map[string]any)
	if !ok || status["Mode"] != "normal" {
		return ""
	}
	host, _ := os.Hostname()
	env := client + "-" + palace.Digest(host + "\x00" + cwd)[:12]
	var items []string
	probe := func(name, path string) {
		item := name + " não localizado"
		if path != "" {
			if f, err := os.Stat(path); err == nil && f.Mode().IsRegular() {
				rev := palace.Digest(fmt.Sprint(f.Size(), ":", f.ModTime().UnixNano()))[:8]
				item = name + " rev-" + rev
			}
		}
		items = append(items, item)
	}
	for _, name := range []string{"agent-kit", "codex", "claude", "hc", "bwrap", "git", "python3"} {
		path, err := exec.LookPath(name)
		if err != nil || !filepath.IsAbs(path) {
			path = ""
		}
		probe(name, path)
	}
	home, err := os.UserHomeDir()
	if err == nil {
		roots := []string{".agents/skills"}
		switch client {
		case "codex":
			roots = append(roots, ".codex/skills")
		case "claude":
			roots = append(roots, ".claude/skills")
		}
		for _, skill := range []string{"gerente", "code-review", "tdd", "diagnosing-bugs", "research", "handoff", "codebase-design"} {
			path := ""
			for _, root := range roots {
				candidate := filepath.Join(home, root, skill, "SKILL.md")
				if info, err := os.Stat(candidate); err == nil && info.Mode().IsRegular() {
					path = candidate
					break
				}
			}
			probe("skill/"+skill, path)
		}
	}
	text := "Inventário local " + env + " · detecção de arquivos nesta sessão, sem prova de execução ou autorização. " + strings.Join(items, ", ")
	source := "inventory/" + env
	req := kit.Request{Session: session, Cwd: cwd, Op: "search", Text: env}
	previous, _ := send(req).Result.([]any)
	req.Op, req.Kind, req.Text, req.Source = "remember", "observation", text, source
	for _, raw := range previous {
		row, ok := raw.(map[string]any)
		if !ok || row["source"] != source || row["kind"] != "observation" {
			continue
		}
		at, _ := time.Parse(time.RFC3339Nano, str(row["at"]))
		if row["text"] == text && time.Since(at) >= 0 && time.Since(at) < 24*time.Hour {
			return text
		}
		req.Replaces = str(row["id"])
		break
	}
	if result := send(req); result.Error != "" {
		return text + " · histórico não sincronizado"
	}
	return text
}
