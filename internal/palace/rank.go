package palace

import (
	"database/sql"
	"encoding/binary"
	"github.com/mattn/go-sqlite3"
	"math"
	"sort"
	"strings"
	"time"
)

func rank(candidates []Record, words, contexts []string, limit int) []Record {
	type hit struct {
		Record
		score float64
	}
	seen := map[string]bool{}
	var hits []hit
	for i, r := range candidates {
		if seen[r.ID] {
			continue
		}
		seen[r.ID] = true
		at, _ := time.Parse(time.RFC3339Nano, r.At)
		score := 1 / (1 + max(0, time.Since(at).Hours())/720)
		if len(words) > 0 {
			score += 2.5 / (1 + float64(i)/6)
		}
		if r.Kind != "episode" {
			score += 0.5
		}
		if r.Confidence == "confirmed" {
			score += 0.5
		}
		if r.Confidence == "hypothesis" {
			score -= 0.3
		}
		body := strings.ToLower(r.Text)
		for _, w := range words {
			if strings.Contains(body, w) {
				score += 2
			}
		}
		for i, c := range contexts {
			for _, tag := range r.Context {
				if strings.EqualFold(c, tag) {
					score += 3 / float64(i+1)
					break
				}
			}
		}
		hits = append(hits, hit{r, score})
	}
	sort.SliceStable(hits, func(i, j int) bool { return hits[i].score > hits[j].score })
	out := []Record{}
	for _, h := range hits[:min(limit, len(hits))] {
		out = append(out, h.Record)
	}
	return out
}

// FTS4 matchinfo("pcxnal") contains native-endian uint32s. Only column 1
// (body) scores; the identifier is not natural language.
func bm25(raw []byte) float64 {
	at := func(i int) float64 { return float64(binary.NativeEndian.Uint32(raw[i*4:])) }
	if len(raw) < 8 {
		return 0
	}
	phrases, cols := int(at(0)), int(at(1))
	if cols != 2 || phrases > 128 {
		return 0
	}
	n := 2 + 3*phrases*cols
	if len(raw) < 4*(n+1+2*cols) {
		return 0
	}
	total, avg, length := at(n), at(n+2), at(n+cols+2)
	k := 1.2 * (0.25 + 0.75*length/max(avg, 1))
	var score float64
	for i := 0; i < phrases; i++ {
		idx := 2 + 3*(i*cols+1)
		hits, df := at(idx), at(idx+2)
		score += math.Log(1+(total-df+0.5)/(df+0.5)) * hits * 2.2 / (hits + k)
	}
	return score
}
func init() {
	sql.Register("kit-fts", &sqlite3.SQLiteDriver{ConnectHook: func(c *sqlite3.SQLiteConn) error {
		return c.RegisterFunc("bm25", bm25, true)
	}})
}

// RelatedByContext expands a lexical query in the sparse vector space of
// entities, aliases and provenance. Do not assume embeddings from any provider.
func (s *Store) relatedByContext(seeds []Record, history bool) []Record {
	if len(seeds) == 0 {
		return nil
	}
	keys := []string{}
	args := []any{}
	for _, r := range seeds[:min(len(seeds), 5)] {
		keys = append(keys, "?")
		args = append(args, r.ID)
	}
	q := `WITH topic AS (SELECT target,count(*) AS weight FROM edges WHERE id IN (` + strings.Join(keys, ",") + `) GROUP BY target),
 hits AS (SELECT id,sum(topic.weight) AS dot FROM edges JOIN topic USING(target) GROUP BY id)
 SELECT d.record FROM hits h JOIN docs d ON h.id=d.id WHERE 1 `
	if !history {
		q += " AND " + Live
	}
	// Normalization drops the constant query norm, which cannot change the order.
	return s.Query(q+` ORDER BY h.dot*h.dot*1.0/(SELECT count(*) FROM edges WHERE id=h.id) DESC, d.at DESC LIMIT 20`, args...)
}
