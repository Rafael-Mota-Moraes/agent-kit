package runtime

import (
	"agent-kit/internal/palace"
	"crypto/sha256"
	"fmt"
	"io"
	"os"
	"slices"
	"strings"
	"sync"
)

// /proc/self/exe continua apontando para o binário carregado após uma atualização.
var serviceVersion = sync.OnceValue(func() string {
	f, err := os.Open("/proc/self/exe")
	if err != nil {
		return ""
	}
	defer f.Close()
	h := sha256.New()
	if _, err = io.Copy(h, f); err != nil {
		return ""
	}
	return fmt.Sprintf("%x", h.Sum(nil))[:12]
})

type conversationData struct {
	Version string          `json:"version"`
	Records []palace.Record `json:"records"`
}

// Usa somente registros vigentes. Não transfere fontes, caminhos, links,
// aprovações nem o conteúdo bruto de conversas anteriores para o resumo.
func (e *Engine) conversation(s *Session, r Request, ctx []string) conversationData {
	result := conversationData{serviceVersion(), []palace.Record{}}
	if e.blocked(ctx) || palace.Sensitive(r.Text) {
		return result
	}
	topics := strings.Fields(r.Source)
	seen := map[string]bool{}
	add := func(v palace.Record) bool {
		if v.ID == s.Last || v.Text == r.Text || seen[v.Text] || e.blocked(v.Context) || palace.Sensitive(v.Text) ||
			strings.HasPrefix(v.Text, "Histórico de chat-") || strings.HasPrefix(v.Source, "inventory/") {
			return false
		}
		seen[v.Text] = true
		result.Records = append(result.Records, palace.Record{ID: v.ID, Kind: v.Kind, Confidence: v.Confidence, At: v.At, Text: clip(v.Text, 260)})
		return true
	}
	kinds := []string{"identity", "preference", "profile"}
	if slices.Contains(topics, "memória") {
		kinds = append(kinds, "experience", "decision", "procedure", "fact", "hypothesis", "conflict", "goal", "handoff", "observation", "pref", "intention", "journal")
	}
	for _, kind := range kinds {
		n := 0
		for _, v := range e.Query("SELECT record FROM docs d WHERE kind=? AND "+palace.Live+" ORDER BY at DESC LIMIT 40", kind) {
			if kind != "identity" && len(v.Context) > 0 && !slices.Contains(v.Context, "pessoal") && !slices.Contains(v.Context, "agent-kit") {
				continue
			}
			if add(v) {
				n++
			}
			if n == 2 || (n == 1 && kind != "experience" && kind != "preference") {
				break
			}
		}
	}
	// Busca temática preserva o acesso entre contextos já permitido pelo hook.
	// Episódios só voltam na conversa comum, nunca como evidência operacional.
	if len(topics) > 0 && !slices.Contains(topics, "memória") {
		return result
	}
	for _, v := range e.search(r.Text, ctx, false, 8) {
		if len(topics) > 0 && (v.Kind == "episode" || v.Kind == "external" ||
			len(v.Context) > 0 && !slices.Contains(v.Context, "pessoal") && !slices.Contains(v.Context, "agent-kit")) {
			continue
		}
		if v.Kind == "proposal" || v.Kind == "research" || v.Kind == "project" {
			continue
		}
		add(v)
	}
	return result
}
