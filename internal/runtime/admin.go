package runtime

import (
	"agent-kit/internal/palace"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"
	"time"
)

func (e *Engine) checkpoint() error {
	if e.Invalid != 0 {
		return errors.New("corrija as notas inválidas antes do checkpoint")
	}
	gitDir := filepath.Join(e.Root, "history.git")
	if err := palace.SafeDir(gitDir); err != nil {
		return err
	}
	run := func(args ...string) error {
		cmd := exec.Command("git", append([]string{"--git-dir=" + gitDir, "--work-tree=" + e.Vault, "-c", "user.name=Agent Kit", "-c", "user.email=local@localhost", "-c", "core.hooksPath=/dev/null"}, args...)...)
		cmd.Dir = e.Vault
		cmd.Env = []string{"PATH=" + os.Getenv("PATH"), "GIT_CONFIG_GLOBAL=/dev/null", "GIT_CONFIG_NOSYSTEM=1", "GIT_ALLOW_PROTOCOL="}
		return cmd.Run()
	}
	if _, err := os.Stat(filepath.Join(gitDir, "HEAD")); os.IsNotExist(err) {
		if err = run("init", "--quiet"); err != nil {
			return err
		}
	}
	if err := run("add", "-A", "--", "notes", "episodes"); err != nil {
		return err
	}
	if run("diff", "--cached", "--quiet") == nil {
		return nil
	}
	return run("commit", "-qm", "Checkpoint local")
}
func (e *Engine) archives() []string {
	if e.Config.BackupDir == "" {
		return nil
	}
	entries, _ := os.ReadDir(e.Config.BackupDir)
	var out []string
	for _, d := range entries {
		if d.Type().IsRegular() && strings.HasPrefix(d.Name(), "palace-") && strings.HasSuffix(d.Name(), ".tar.gz.age") {
			out = append(out, filepath.Join(e.Config.BackupDir, d.Name()))
		}
	}
	return out
}
func (e *Engine) backup() (string, error) {
	if e.Invalid > 0 {
		return "", errors.New("palácio com arquivos inválidos")
	}
	dir := e.Config.BackupDir
	if dir == "" {
		return "", errors.New("defina BackupDir externo")
	}
	if fi, err := os.Stat(dir); err != nil || !fi.IsDir() {
		return "", errors.New("diretório de backup indisponível")
	}
	key := filepath.Join(e.Root, "backup.agekey")
	prior := e.archives()
	if len(prior) > 0 {
		if err := palace.Restore(prior[len(prior)-1], key, ""); err != nil {
			return "", errors.New("backup anterior inválido ou de outra instalação")
		}
	}
	name, err := e.Snapshot(dir)
	if err != nil {
		return "", err
	}
	e.LastBackup = time.Now().Unix()
	e.Dirty = true
	for len(prior) >= e.Config.Retain {
		if err := palace.Restore(prior[0], key, ""); err != nil {
			return name, err
		}
		if err = os.Remove(prior[0]); err != nil {
			return name, err
		}
		prior = prior[1:]
	}
	return name, nil
}
func (e *Engine) admin(r Request) (any, error) {
	switch r.Op {
	case "backup":
		return e.backup()
	case "verify":
		return "ok", palace.Restore(r.Text, filepath.Join(e.Root, "backup.agekey"), "")
	case "checkpoint":
		return "ok", e.checkpoint()
	}
	if err := e.Refresh(); err != nil {
		return nil, err
	}
	v, ok := e.Get(r.ID)
	if !ok {
		return nil, errors.New("registro não localizado")
	}
	if r.Op == "promote" {
		if v.Kind != "proposal" || r.Confirm != r.ID || !slices.Contains([]string{"identity", "skill", "preference"}, r.Kind) {
			return nil, errors.New("aprove a proposta pelo ID e escolha identity, skill ou preference")
		}
		rec, err := e.Put(palace.Record{Kind: r.Kind, Text: v.Text, Source: v.ID, Links: []string{v.ID}, Confidence: "confirmed", Replaces: r.Replaces})
		if err == nil {
			e.Dirty = true
			e.Seen[v.ID] = true
		}
		return rec, err
	}
	if e.Busy || e.Invalid != 0 {
		return nil, errors.New("aguarde o trabalho ativo e corrija notas inválidas")
	}
	// Plan a conservative transitive closure of references, including superseded versions.
	all := e.Query("SELECT record FROM docs")
	affected := map[string]bool{r.ID: true}
	for {
		n := len(affected)
		for _, item := range all {
			if affected[item.ID] {
				if item.Replaces != "" && !affected[item.Replaces] {
					if _, exists := e.Get(item.Replaces); !exists {
						continue
					}
					affected[item.Replaces] = true
				}
				continue
			}
			for _, link := range append(item.Links, item.Source, item.Replaces) {
				if affected[link] {
					affected[item.ID] = true
				}
			}
		}
		if len(affected) == n {
			break
		}
	}
	var ids []string
	for id := range affected {
		ids = append(ids, id)
	}
	slices.Sort(ids)
	files := e.archives()
	data, _ := json.Marshal([]any{ids, files, e.Count(), v})
	challenge := palace.Digest(string(data))[:16]
	if r.Confirm != challenge {
		return map[string]any{"confirm": challenge, "remove": ids, "backups": len(files), "effect": "recria todo histórico Git local e substitui snapshots gerenciados, bloqueia pesquisas externas"}, nil
	}
	if e.Config.BackupDir != "" {
		if _, err := os.Stat(e.Config.BackupDir); err != nil {
			return nil, err
		}
		if err := palace.SafeDir(e.Config.BackupDir); err != nil {
			return nil, err
		}
	}
	for _, file := range files {
		if err := palace.Restore(file, filepath.Join(e.Root, "backup.agekey"), ""); err != nil {
			return nil, err
		}
	}
	for _, item := range all {
		if affected[item.ID] && filepath.IsAbs(item.Source) {
			e.Sources[palace.Digest(item.Source)] = "blocked"
		}
	}
	e.Queue = slices.DeleteFunc(e.Queue, func(j Job) bool { return affected[j.ID] })
	e.Notices = slices.DeleteFunc(e.Notices, func(id string) bool { return affected[id] })
	for _, s := range e.Sessions {
		s.Last = ""
		s.Activity = ""
		s.Focus = nil
		s.Files = nil
	}
	e.Generation++
	e.Dirty = true
	if err := e.save(); err != nil {
		return nil, err
	}
	if err := e.Erase(affected); err != nil {
		return nil, err
	}
	if err := os.RemoveAll(filepath.Join(e.Root, "history.git")); err != nil {
		return nil, err
	}
	if err := e.checkpoint(); err != nil {
		return nil, err
	}
	if len(files) > 0 {
		if _, err := e.Snapshot(e.Config.BackupDir); err != nil {
			return nil, err
		}
		for _, file := range files {
			if err := os.Remove(file); err != nil {
				return nil, err
			}
		}
	}
	return fmt.Sprintf("%d registros removidos. Confira cópias independentes e fontes originais.", len(ids)), nil
}
