package main

import (
	kit "agent-kit/internal/runtime"
	"context"
	"crypto/rand"
	"encoding/json"
	"sync"
	"time"
)

// SEP-2663. Apenas consultas podem continuar após a resposta inicial.
// research confirma o enfileiramento e nunca espera a janela de execução do robô.
const tasksExtension = "io.modelcontextprotocol/tasks"
const taskTTL = 2 * time.Minute

type task struct {
	id, session, message, status string
	created, updated             time.Time
	cancel                       context.CancelFunc
	result                       object
}

type taskStore struct {
	sync.Mutex
	entries map[string]*task
}

func toolResult(r kit.Response) object {
	b, _ := json.Marshal(r)
	return object{"content": []object{{"type": "text", "text": string(b)}}, "isError": r.Error != ""}
}

func (t *task) snapshot(kind string) object {
	out := object{"resultType": kind, "taskId": t.id, "status": t.status,
		"createdAt":     t.created.UTC().Format(time.RFC3339Nano),
		"lastUpdatedAt": t.updated.UTC().Format(time.RFC3339Nano),
		"ttlMs":         taskTTL.Milliseconds()}
	switch t.status {
	case "working":
		out["statusMessage"] = t.message
		out["pollIntervalMs"] = 300
	case "completed":
		out["result"] = t.result
	}
	return out
}

func (s *taskStore) query(r kit.Request) object {
	s.Lock()
	if len(s.entries) >= 32 {
		s.Unlock()
		// Não acumule mais resultados em memória. O caminho síncrono continua disponível.
		return toolResult(send(r))
	}
	s.Unlock()
	ctx, cancel := context.WithCancel(context.Background())
	now := time.Now()
	done := make(chan kit.Response, 1)
	go func() { done <- sendContext(ctx, r) }()
	select {
	case response := <-done:
		cancel()
		return toolResult(response)
	case <-time.After(250 * time.Millisecond):
	}
	t := &task{id: rand.Text(), session: r.Session, created: now, updated: now, status: "working",
		message: "Consultando as memórias do Agent Kit…", cancel: cancel}
	if r.Op == "related" {
		t.message = "Consultando as relações entre memórias…"
	}
	s.Lock()
	s.entries[t.id] = t
	initial := t.snapshot("task")
	s.Unlock()
	time.AfterFunc(time.Until(now.Add(taskTTL)), func() {
		s.Lock()
		delete(s.entries, t.id)
		s.Unlock()
		cancel()
	})
	go func() {
		response := <-done
		cancel()
		s.Lock()
		defer s.Unlock()
		if t.status == "working" {
			t.updated, t.status, t.result = time.Now(), "completed", toolResult(response)
		}
	}()
	return initial
}

func (s *taskStore) poll(id string, cancel bool) (object, bool) {
	s.Lock()
	t := s.entries[id]
	if t == nil || time.Since(t.created) >= taskTTL {
		s.Unlock()
		return nil, false
	}
	if cancel {
		if t.status == "working" {
			t.status, t.updated = "cancelled", time.Now()
			t.cancel()
		}
		s.Unlock()
		return object{}, true
	}
	result := t.snapshot("complete")
	s.Unlock()
	if result["status"] == "completed" {
		// A sessão pode ter entrado em modo isolado enquanto a consulta estava em curso.
		state := send(kit.Request{Op: "session", Session: t.session})
		v, _ := state.Result.(object)
		if state.Error != "" || (v["Mode"] != "normal" && v["Mode"] != "private") {
			result["result"] = toolResult(kit.Response{Error: "Memória indisponível nesta sessão."})
		}
	}
	return result, true
}
