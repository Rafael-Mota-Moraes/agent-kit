package runtime

import (
	"agent-kit/internal/palace"
	"fmt"
	"strings"
	"testing"
)

func TestPersonalSelection(t *testing.T) {
	e := engine(t)
	const session = "chat-synthetic"
	openSession(t, e, session)
	old := do(t, e, Request{Session: session, Op: "remember", Kind: "preference", Text: "Antiga"}).(palace.Record)
	do(t, e, Request{Session: session, Op: "remember", Kind: "preference", Text: "Atual", Replaces: old.ID})
	for _, kind := range []string{"decision", "experience", "conflict", "hypothesis", "procedure"} {
		do(t, e, Request{Session: session, Op: "remember", Kind: kind, Text: "Exemplo " + kind, Context: []string{"pessoal"}})
	}
	for i := 0; i < 8; i++ {
		do(t, e, Request{Session: session, Op: "handoff", Text: fmt.Sprintf("Alheio %d", i), Context: []string{"outro"}})
	}
	req := Request{Session: session, Op: "hook", Event: "context", Kind: "chat", Source: "memória", Text: "O que aprendeu?"}
	n := e.Count()
	result := do(t, e, req).(conversationData)
	text := fmt.Sprint(result.Records)
	if result.Version == "" || len(result.Records) != 6 || strings.Contains(text, "Antiga") || strings.Contains(text, "Alheio") || !strings.Contains(text, "Atual") || e.Count() != n {
		t.Fatal(text)
	}
	for _, mode := range []string{"private", "isolated"} {
		do(t, e, Request{Session: session, Op: "mode", Text: mode})
		if _, ok := do(t, e, req).(conversationData); ok {
			t.Fatal(mode)
		}
	}
}
