package main

import (
	"agent-kit/internal/palace"
	kit "agent-kit/internal/runtime"
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
)

// Diagnostics deliberately report only availability, never configuration bodies.
func doctor() error {
	result := map[string]any{}
	for _, bin := range []string{"git", "go", "gcc", "codex", "opencode", "claude", "ai-memory", "hc", "notify-send"} {
		_, err := exec.LookPath(bin)
		result[bin] = err == nil
	}
	base := os.Getenv("XDG_DATA_HOME")
	if base == "" {
		base = filepath.Join(os.Getenv("HOME"), ".local/share")
	}
	manifest := map[string]string{}
	var broken []string
	if palace.Load(filepath.Join(base, "agent-kit/installation.json"), &manifest) == nil {
		for name, digest := range manifest {
			info, err := os.Lstat(name)
			if err != nil || !info.Mode().IsRegular() || info.Size() > 100<<20 {
				broken = append(broken, filepath.Base(name))
				continue
			}
			b, err := os.ReadFile(name)
			if err != nil || palace.Digest(string(b)) != digest {
				broken = append(broken, filepath.Base(name))
			}
		}
	}
	result["managed_files"] = len(manifest)
	result["repair"] = broken
	home := os.Getenv("HOME")
	cfg := os.Getenv("XDG_CONFIG_HOME")
	if cfg == "" {
		cfg = filepath.Join(home, ".config")
	}
	codex := os.Getenv("CODEX_HOME")
	if codex == "" {
		codex = filepath.Join(home, ".codex")
	}
	for name, check := range map[string][2]string{
		"codex_mcp":        {filepath.Join(codex, "config.toml"), "[mcp_servers.agent_kit]"},
		"codex_capture":    {filepath.Join(codex, "hooks.json"), "hook codex"},
		"opencode_mcp":     {filepath.Join(cfg, "opencode/opencode.json"), "agent_kit"},
		"opencode_capture": {filepath.Join(cfg, "opencode/plugins/agent-kit.ts"), "agent-kit"},
		"claude_capture":   {filepath.Join(home, ".claude/settings.json"), "hook claude"},
	} {
		b, err := os.ReadFile(check[0])
		result[name] = err == nil && strings.Contains(string(b), check[1])
	}
	result["runtime"] = send(kit.Request{Op: "status"})
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	return enc.Encode(result)
}
