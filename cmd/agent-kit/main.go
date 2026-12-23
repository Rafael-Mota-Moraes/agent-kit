// Command agent-kit runs the user service, local client and stdio bridges.
package main

import (
	"agent-kit/internal/palace"
	kit "agent-kit/internal/runtime"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"os"
	"os/exec"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"
	"time"
)

func root() string {
	if v := os.Getenv("AGENT_KIT_HOME"); v != "" {
		return v
	}
	dir := os.Getenv("XDG_DATA_HOME")
	if dir == "" {
		dir = filepath.Join(os.Getenv("HOME"), ".local/share")
	}
	return filepath.Join(dir, "agent-kit/runtime")
}
func socket() string {
	dir := os.Getenv("XDG_RUNTIME_DIR")
	if dir != "" {
		return runtimeSocket(dir)
	}
	return filepath.Join(root(), "kit.sock")
}
func runtimeSocket(dir string) string {
	return filepath.Join(dir, "agent-kit-"+palace.Digest(root())[:10]+".sock")
}
func send(r kit.Request) kit.Response {
	return sendContext(context.Background(), r)
}
func sendContext(ctx context.Context, r kit.Request) kit.Response {
	d := net.Dialer{Timeout: time.Second}
	c, err := d.DialContext(ctx, "unix", socket())
	// Clientes stdio podem omitir XDG_RUNTIME_DIR mesmo com o serviço do usuário ativo.
	if errors.Is(err, os.ErrNotExist) && os.Getenv("XDG_RUNTIME_DIR") == "" {
		dir := fmt.Sprintf("/run/user/%d", os.Geteuid())
		if info, statErr := os.Lstat(dir); statErr == nil && info.IsDir() &&
			info.Mode().Perm()&0077 == 0 && info.Sys().(*syscall.Stat_t).Uid == uint32(os.Geteuid()) {
			c, err = d.DialContext(ctx, "unix", runtimeSocket(dir))
		}
	}
	if err != nil {
		return kit.Response{Error: "serviço local indisponível"}
	}
	defer c.Close()
	stop := context.AfterFunc(ctx, func() { c.Close() })
	defer stop()
	wait := time.Minute
	if r.Op == "hook" {
		wait = 3 * time.Second
	}
	c.SetDeadline(time.Now().Add(wait))
	var reply kit.Response
	if err = json.NewEncoder(c).Encode(r); err == nil {
		err = json.NewDecoder(c).Decode(&reply)
	}
	if err != nil {
		reply.Error = err.Error()
	}
	return reply
}
func lock() (*os.File, error) {
	f, err := os.OpenFile(filepath.Join(root(), "daemon.lock"), os.O_CREATE|os.O_RDWR, 0600)
	if err != nil {
		return nil, err
	}
	if syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB) != nil {
		f.Close()
		return nil, errors.New("serviço já ativo")
	}
	return f, nil
}
func serve() error {
	if err := palace.SafeDir(root()); err != nil {
		return err
	}
	lk, err := lock()
	if err != nil {
		return err
	}
	defer lk.Close()
	cfg, err := kit.ReadConfig(root())
	if err != nil {
		return err
	}
	e, err := kit.New(root(), cfg)
	if err != nil {
		return err
	}
	defer e.Close()
	if info, err := os.Lstat(socket()); err == nil && info.Mode()&os.ModeSocket != 0 {
		os.Remove(socket())
	}
	l, err := net.Listen("unix", socket())
	if err != nil {
		return err
	}
	defer l.Close()
	ctx, cancel := signal.NotifyContext(context.Background(), syscall.SIGINT, syscall.SIGTERM)
	defer cancel()
	go func() { <-ctx.Done(); l.Close() }()
	go func() {
		t := time.NewTicker(time.Duration(cfg.IntervalSeconds) * time.Second)
		defer t.Stop()
		for {
			e.Maintenance()
			e.Work()
			select {
			case <-ctx.Done():
				return
			case <-t.C:
			}
		}
	}()
	for {
		c, err := l.Accept()
		if err != nil {
			if ctx.Err() != nil {
				return nil
			}
			return err
		}
		go func() {
			defer c.Close()
			c.SetReadDeadline(time.Now().Add(4 * time.Second))
			var r kit.Request
			if json.NewDecoder(io.LimitReader(c, 3<<20)).Decode(&r) != nil {
				return
			}
			json.NewEncoder(c).Encode(e.Handle(r))
		}()
	}
}
func main() {
	syscall.Umask(0077)
	if err := execute(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}

const help = `agent-kit serve | doctor | status | refresh | checkpoint | backup | verify ARQUIVO
agent-kit restore ARQUIVO CHAVE PASTA_NOVA
agent-kit start | capabilities | mode normal|private|isolated | session | active | inbox | ack ID
agent-kit remember TIPO TEXTO | search TEXTO | read ID | related ID | focus TAG...
agent-kit handoff TEXTO | research ASSUNTO | propose TEXTO | queue | quota
agent-kit claim TAREFA ARQUIVO... | release | mute PROJETO | unmute PROJETO
agent-kit forget ID [CONFIRMAÇÃO] | promote ID TIPO ID
agent-kit request < pedido.json | mcp | hook codex|claude | team ...
Use AGENT_KIT_SESSION para selecionar uma sessão na CLI.`

func execute(a []string) error {
	if len(a) == 0 || a[0] == "--help" {
		fmt.Println(help)
		return nil
	}
	switch a[0] {
	case "doctor":
		return doctor()
	case "team":
		home := os.Getenv("CODEX_HOME")
		if home == "" {
			home = filepath.Join(os.Getenv("HOME"), ".codex")
		}
		manager := filepath.Join(home, "skills/gerente/scripts/gerente")
		if len(a) > 1 && a[1] == "delegate" {
			session := os.Getenv("AGENT_KIT_SESSION")
			if session == "" {
				session = "cli"
			}
			state := send(kit.Request{Op: "session", Session: session})
			obj, ok := state.Result.(map[string]any)
			if !ok || obj["Solo"] != false || obj["Mode"] != "normal" {
				return errors.New("delegação suspensa ou sessão indisponível")
			}
		}
		c := exec.Command(manager, a[1:]...)
		c.Stdin = os.Stdin
		c.Stdout = os.Stdout
		c.Stderr = os.Stderr
		return c.Run()
	case "serve":
		return serve()
	case "mcp":
		return mcp()
	case "restore":
		if len(a) != 4 {
			return errors.New(help)
		}
		return palace.Restore(a[1], a[2], a[3])
	case "hook":
		if len(a) != 2 {
			return errors.New(help)
		}
		return hook(a[1])
	}
	cwd, _ := os.Getwd()
	session := os.Getenv("AGENT_KIT_SESSION")
	if session == "" {
		session = "cli"
	}
	r := kit.Request{Op: a[0], Text: strings.Join(a[1:], " "), Session: session, Cwd: cwd}
	switch r.Op {
	case "capabilities":
		value := inventory(session, cwd, "terminal")
		if value == "" {
			return errors.New("inventário requer sessão normal ativa")
		}
		fmt.Println(value)
		return nil
	case "request":
		r = kit.Request{Session: session, Cwd: cwd}
		if err := json.NewDecoder(os.Stdin).Decode(&r); err != nil {
			return err
		}
	case "remember":
		if len(a) < 3 {
			return errors.New(help)
		}
		r.Kind = a[1]
		r.Text = strings.Join(a[2:], " ")
	case "claim":
		if len(a) < 3 {
			return errors.New(help)
		}
		r.Text = a[1]
		r.Files = a[2:]
	case "focus":
		r.Context = a[1:]
		r.Text = ""
	case "read", "related", "forget", "promote", "ack":
		if len(a) < 2 {
			return errors.New(help)
		}
		r.ID = a[1]
		r.Text = ""
		if len(a) >= 3 {
			r.Kind = a[2]
			r.Confirm = a[len(a)-1]
		}
	}
	resp := send(r)
	if resp.Error != "" {
		return errors.New(resp.Error)
	}
	enc := json.NewEncoder(os.Stdout)
	enc.SetIndent("", "  ")
	return enc.Encode(resp.Result)
}
