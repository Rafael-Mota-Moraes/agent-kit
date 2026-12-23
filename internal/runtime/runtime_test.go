package runtime

import (
	"agent-kit/internal/palace"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func engine(t *testing.T) *Engine {
	t.Helper()
	root := filepath.Join(t.TempDir(), "home")
	e, err := New(root, Config{Retain: 2, IntervalSeconds: 60})
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(e.Close)
	return e
}
func do(t *testing.T, e *Engine, r Request) any {
	t.Helper()
	if r.Session == "" {
		r.Session = "one"
	}
	x := e.Handle(r)
	if x.Error != "" {
		t.Fatal(r.Op, x.Error)
	}
	return x.Result
}
func openSession(t *testing.T, e *Engine, s string) { do(t, e, Request{Op: "start", Session: s}) }
func TestCrossContextAndPrivacy(t *testing.T) {
	e := engine(t)
	openSession(t, e, "one")
	p := do(t, e, Request{Op: "remember", Kind: "entity", Text: "Projeto Jatobá", Context: []string{"jatoba", "jabuti"}}).(palace.Record)
	do(t, e, Request{Op: "remember", Text: "PostgreSQL para relatórios", Context: []string{"jatoba"}, Links: []string{p.ID}})
	openSession(t, e, "two")
	got := do(t, e, Request{Op: "hook", Session: "two", Event: "prompt", Text: "Como está o jabuti?", Cwd: "/tmp/projetos"}).(string)
	if !strings.Contains(got, "PostgreSQL") {
		t.Fatal(got)
	}
	for _, m := range []string{"private", "isolated"} {
		n := e.Count()
		do(t, e, Request{Op: "mode", Text: m})
		do(t, e, Request{Op: "hook", Event: "prompt", Text: "exclusivo"})
		if e.Count() != n || e.Handle(Request{Op: "remember", Session: "one", Text: "proibido"}).Error == "" {
			t.Fatal(m)
		}
		res := e.Handle(Request{Op: "search", Session: "one", Text: "jatoba"})
		if (res.Error == "") != (m == "private") {
			t.Fatal(res)
		}
	}
	if e.Handle(Request{Op: "search", Session: "unknown"}).Error == "" {
		t.Fatal("unknown session")
	}
	fresh, err := New(e.Root, e.Config)
	if err != nil {
		t.Fatal(err)
	}
	defer fresh.Close()
	if fresh.Handle(Request{Op: "search", Session: "one", Text: "jabuti"}).Error == "" {
		t.Fatal("isolamento perdido")
	}
	if len(fresh.Search("jabuti", nil, false, 6)) == 0 {
		t.Fatal("índice não reconstruído")
	}
}
func TestRecordLifecycle(t *testing.T) {
	e := engine(t)
	openSession(t, e, "one")
	old := do(t, e, Request{Op: "remember", Text: "prefiro azul"}).(palace.Record)
	do(t, e, Request{Op: "remember", Text: "prefiro verde", Replaces: old.ID})
	if len(e.Search("azul", nil, false, 10)) != 0 || len(e.Search("azul", nil, true, 10)) != 1 {
		t.Fatal("versões")
	}
	if _, err := e.Put(palace.Record{Text: "token=secret-123", Kind: "fact"}); err == nil {
		t.Fatal("segredo")
	}
	doc := filepath.Join(e.Vault, "manual.md")
	if err := os.WriteFile(doc, []byte("# Minha nota sobre [[Jatobá]]"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := e.Refresh(); err != nil {
		t.Fatal(err)
	}
	if len(e.Related("jatobá", false)) != 1 {
		t.Fatal("links")
	}
	os.Remove(doc)
	e.Refresh()
	if len(e.Related("jatobá", false)) != 0 {
		t.Fatal("índice obsoleto")
	}
}
func TestSnapshotForget(t *testing.T) {
	e := engine(t)
	openSession(t, e, "one")
	e.Config.BackupDir = filepath.Join(t.TempDir(), "media")
	if err := palace.SafeDir(e.Config.BackupDir); err != nil {
		t.Fatal(err)
	}
	v := do(t, e, Request{Op: "remember", Text: "capivaras"}).(palace.Record)
	do(t, e, Request{Op: "remember", Text: "derivada", Links: []string{v.ID}})
	do(t, e, Request{Op: "checkpoint"})
	b := do(t, e, Request{Op: "backup"}).(string)
	data, err := os.ReadFile(b)
	if err != nil || strings.Contains(string(data), "capivaras") {
		t.Fatal("backup")
	}
	key := filepath.Join(e.Root, "backup.agekey")
	target := filepath.Join(t.TempDir(), "restore")
	if err = palace.Restore(b, key, target); err != nil {
		t.Fatal(err)
	}
	if err = palace.Restore(b, key, target); err == nil {
		t.Fatal("sobrescrita")
	}
	corrupted := filepath.Join(e.Root, "broken")
	os.WriteFile(corrupted, data[:len(data)-20], 0600)
	if err = palace.Restore(corrupted, key, ""); err == nil {
		t.Fatal("corrupção não detectada")
	}
	r := Request{Op: "forget", ID: v.ID}
	plan := do(t, e, r).(map[string]any)
	if e.Count() != 2 {
		t.Fatal("prévia alterou memória")
	}
	r.Confirm = plan["confirm"].(string)
	do(t, e, r)
	if e.Count() != 0 {
		t.Fatal(e.Count())
	}
	if _, err = os.Stat(b); !os.IsNotExist(err) {
		t.Fatal("backup antigo")
	}
}
func TestCoordination(t *testing.T) {
	e := engine(t)
	openSession(t, e, "one")
	openSession(t, e, "two")
	do(t, e, Request{Op: "claim", Text: "mudar", Files: []string{"/project/src"}})
	req := Request{Op: "claim", Session: "two", Text: "outra", Files: []string{"/project/src/a.go"}}
	if e.Handle(req).Error == "" {
		t.Fatal("conflito")
	}
	do(t, e, Request{Op: "release"})
	do(t, e, req)
}

func TestMemoryWithoutSelfImprovement(t *testing.T) {
	e := engine(t)
	openSession(t, e, "one")
	e.Config.Providers = []Provider{{Research: true}}
	for _, op := range []string{"propose", "promote"} {
		if e.Handle(Request{Session: "one", Op: op, Text: "descontinuado"}).Error == "" {
			t.Fatal(op)
		}
	}
	for _, kind := range []string{"identity", "skill", "proposal"} {
		if e.Handle(Request{Session: "one", Op: "remember", Kind: kind, Text: "antigo"}).Error == "" {
			t.Fatal(kind)
		}
		if _, err := e.Put(palace.Record{Kind: kind, Text: "legado " + kind}); err != nil {
			t.Fatal(err)
		}
	}
	if strings.Contains(do(t, e, Request{Op: "hook", Event: "prompt", Text: "legado"}).(string), "legado") {
		t.Fatal("identidade antiga no contexto")
	}
	do(t, e, Request{Op: "hook", Event: "stop", Text: "Final da tarefa"})
	do(t, e, Request{Op: "remember", Kind: "interest", Text: "Biblioteca"})
	do(t, e, Request{Op: "remember", Kind: "goal", Text: "Revisar entrega", Due: "2020-01-01T00:00:00Z"})
	do(t, e, Request{Op: "refresh"})
	if len(e.Queue) != 0 || len(e.inbox()) != 1 {
		t.Fatal(e.Queue, e.inbox())
	}
	do(t, e, Request{Op: "ack", ID: e.inbox()[0].ID})
	if len(e.inbox()) != 0 {
		t.Fatal("aviso ainda pendente")
	}
}

func TestArchiveOldJobs(t *testing.T) {
	e := engine(t)
	openSession(t, e, "one")
	do(t, e, Request{Op: "research", Text: "Fontes públicas"})
	e.Queue = append(e.Queue, Job{Kind: "reflect", ID: "a"}, Job{Kind: "review", ID: "b"})
	if err := e.save(); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 2; i++ {
		fresh, err := New(e.Root, e.Config)
		if err != nil {
			t.Fatal(err)
		}
		if len(fresh.ArchivedJobs) != 2 || len(fresh.Queue) != 1 || fresh.Queue[0].Kind != "research" || fresh.Count() != e.Count() {
			t.Fatal(fresh.ArchivedJobs, fresh.Queue)
		}
		if err := fresh.save(); err != nil {
			t.Fatal(err)
		}
		fresh.Close()
	}
}
func TestDiscovery(t *testing.T) {
	e := engine(t)
	root := t.TempDir()
	repo := filepath.Join(root, "meu-projeto")
	os.MkdirAll(filepath.Join(repo, ".git"), 0700)
	os.WriteFile(filepath.Join(repo, "README.md"), []byte("Primeiro registro"), 0600)
	os.Symlink(filepath.Join(repo, "README.md"), filepath.Join(root, "README.md"))
	e.Config.Sources = []Source{{Kind: "project", Path: root}}
	for i := 0; i < 2; i++ {
		do(t, e, Request{Op: "refresh"})
	}
	if e.Count() != 2 || e.Warning != "" {
		t.Fatal(e.Count(), e.Warning)
	}
	os.WriteFile(filepath.Join(repo, "README.md"), []byte("Nova versão"), 0600)
	do(t, e, Request{Op: "refresh"})
	if len(e.Search("primeiro", nil, false, 10)) != 0 {
		t.Fatal("fonte antiga vigente")
	}
}
func TestBudget(t *testing.T) {
	e := engine(t)
	p := Provider{Name: "sub", Research: true, Estimate: 0.5, Command: []string{"cat"}}
	now := time.Now()
	w := Window{20, now.Add(2 * time.Hour).Unix(), 300}
	e.Usage[bucket(p, w)] = 3.8
	if e.eligible(p, nil, now) || e.eligible(p, []Window{w}, now) {
		t.Fatal("teto")
	}
	late := Window{20, now.Add(20 * time.Minute).Unix(), 300}
	e.Usage[bucket(p, late)] = 5
	if !e.eligible(p, []Window{late}, now) || e.eligible(p, []Window{late, w}, now) {
		t.Fatal("outras janelas")
	}
	start := time.Now().Add(time.Hour).Unix()
	p.Meter = []string{"printf", fmt.Sprintf(`[{"Percent":30,"Minutes":300,"ResetsAt":%d}]`, start)}
	p.Command = []string{"printf", `[{"Kind":"journal","Text":"Análise"}]`}
	e.Config.Providers = []Provider{p}
	openSession(t, e, "one")
	do(t, e, Request{Op: "research", Text: "tema"})
	e.Work()
	if len(e.Queue) > 0 || len(e.Search("análise", nil, false, 3)) == 0 {
		t.Fatal(e.Queue, e.Warning)
	}
}

func TestHistoryCutoffAndBlockedSource(t *testing.T) {
	e := engine(t)
	root := t.TempDir()
	before := time.Now().Unix()
	src := Source{Path: root, Kind: "history", Before: before}
	old := filepath.Join(root, "session.jsonl")
	data := `{"timestamp":"2020-02-01T00:00:00Z","type":"event_msg","payload":{"type":"user_message","message":"texto autorizado"}}
{"timestamp":"2020-02-01T00:00:00Z","type":"event_msg","payload":{"type":"user_message","message":"senha: supersecreta"}}
{"timestamp":"2020-02-01T00:00:00Z","type":"assistant","message":{"role":"assistant","content":[{"type":"text","text":"aprendizado"}]}}
`
	os.WriteFile(old, []byte(data), 0600)
	os.WriteFile(filepath.Join(root, "current.jsonl"), []byte(strings.ReplaceAll(data, "autorizado", "privado")), 0600)
	earlier := time.Now().Add(-2 * time.Hour)
	os.Chtimes(old, earlier, earlier)
	if err := e.scan(src); err != nil {
		t.Fatal(err)
	}
	if e.Count() != 2 || len(e.Search("privado", nil, false, 10)) > 0 {
		t.Fatal(e.Count())
	}
	rootID := e.Search("autorizado", nil, false, 10)[0].ID
	req := Request{Op: "forget", ID: rootID}
	req.Confirm = do(t, e, req).(map[string]any)["confirm"].(string)
	do(t, e, req)
	if err := e.scan(src); err != nil || e.Count() != 0 {
		t.Fatal("reimportação", err, e.Count())
	}
}
func TestInvalidMeter(t *testing.T) {
	p := Provider{Meter: []string{"printf", fmt.Sprintf(`[{"Minutes":300,"ResetsAt":%d}]`, time.Now().Add(time.Hour).Unix())}}
	if meter(p) != nil {
		t.Fatal("medição incompleta aceita")
	}
}

func TestRecallThroughEntity(t *testing.T) {
	e := engine(t)
	a, err := e.Put(palace.Record{Kind: "fact", Text: "Caderno de ornitologia", Context: []string{"campo"}})
	if err != nil {
		t.Fatal(err)
	}
	b, err := e.Put(palace.Record{Kind: "experience", Text: "Avistamento de sabiás", Context: []string{"campo"}})
	if err != nil {
		t.Fatal(err)
	}
	got := e.Search("ornitologia", nil, false, 4)
	if len(got) != 2 || got[0].ID != a.ID || got[1].ID != b.ID {
		t.Fatal(got)
	}
}

func TestCodexCurrentHistory(t *testing.T) {
	for _, ext := range []string{".jsonl", ".jsonl.zst"} {
		t.Run(ext, func(t *testing.T) {
			e := engine(t)
			path := filepath.Join(t.TempDir(), "rollout"+ext)
			data := []byte(`{"timestamp":"2026-01-01T10:00:00Z","type":"event_msg","payload":{"type":"item_completed","item":{"type":"UserMessage","content":[{"type":"text","text":"pergunta"},{"type":"image","text":"ignorar"}]}}}
{"timestamp":"2026-01-01T10:00:01Z","type":"event_msg","payload":{"type":"item_completed","item":{"type":"AgentMessage","phase":"commentary","content":[{"type":"Text","text":"ignorar"}]}}}
{"timestamp":"2026-01-01T10:00:02Z","type":"event_msg","payload":{"type":"item_completed","item":{"type":"AgentMessage","phase":"final_answer","content":[{"type":"Text","text":"resposta"}]}}}
`)
			if ext == ".jsonl.zst" {
				if _, err := exec.LookPath("zstd"); err != nil {
					t.Skip("sem zstd")
				}
				cmd := exec.Command("zstd", "-cq")
				cmd.Stdin = strings.NewReader(string(data))
				var err error
				data, err = cmd.Output()
				if err != nil {
					t.Fatal(err)
				}
			}
			if err := os.WriteFile(path, data, 0600); err != nil {
				t.Fatal(err)
			}
			e.Sources[palace.Digest(path)] = "imported"
			for range 2 {
				if err := e.importHistory(path, Source{Before: time.Now().Unix() + 1}); err != nil {
					t.Fatal(err)
				}
			}
			if e.Count() != 2 || len(e.Search("ignorar", nil, false, 2)) > 0 {
				t.Fatal("histórico inesperado", e.Count())
			}
		})
	}
}

func TestHookIncludesHandoffOnlyOnce(t *testing.T) {
	e := engine(t)
	openSession(t, e, "one")
	v := do(t, e, Request{Op: "handoff", Text: "Auriverde usa Delphi"}).(palace.Record)
	got := do(t, e, Request{Op: "hook", Event: "prompt", Text: "Auriverde"}).(string)
	if strings.Count(got, v.ID) != 1 {
		t.Fatal(got)
	}
}
