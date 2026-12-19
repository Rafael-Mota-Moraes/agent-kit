// Package palace owns the portable record format. SQLite only indexes files.
package palace

import (
	"bufio"
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"
	"unicode"

	"gopkg.in/yaml.v3"
)

type Record struct {
	ID         string   `json:"id" yaml:"id"`
	Kind       string   `json:"kind" yaml:"kind"`
	At         string   `json:"at" yaml:"at"`
	Text       string   `json:"text" yaml:"-"`
	Source     string   `json:"source,omitempty" yaml:"source,omitempty"`
	Context    []string `json:"context,omitempty" yaml:"context,omitempty"`
	Links      []string `json:"links,omitempty" yaml:"links,omitempty"`
	Confidence string   `json:"confidence,omitempty" yaml:"confidence,omitempty"`
	Replaces   string   `json:"replaces,omitempty" yaml:"replaces,omitempty"`
	Due        string   `json:"due,omitempty" yaml:"due,omitempty"`
}
type Store struct {
	Root, Vault string
	Invalid     int
	db          *sql.DB
}

func ID() string                { return hex.EncodeToString(random(12)) }
func random(n int) []byte       { b := make([]byte, n); rand.Read(b); return b }
func Digest(text string) string { return fmt.Sprintf("%x", sha256.Sum256([]byte(text))) }
func Now() string               { return time.Now().UTC().Format(time.RFC3339Nano) }

var secret = regexp.MustCompile("(?i)(-----BEGIN [^\\n]*PRIVATE KEY|(?:password|senha|api[_-]?key|token|authorization|secret|bearer)\\s*[\\x22']?[:= ]+\\s*\\S+|(?:gh[pousr]_|github_pat_|sk-|AKIA|xox[baprs]-)[a-zA-Z0-9_-]{12,}|://[^/\\s]+:[^/\\s]+@)")

func Sensitive(s string) bool { return secret.MatchString(s) }
func Hidden(path string) bool {
	name := strings.ToLower(filepath.Base(path))
	return strings.HasPrefix(name, ".") || strings.Contains(" node_modules vendor dist target build __pycache__ cache logs tmp secrets credentials auth.json ", " "+name+" ") || strings.Contains(name, "password") || strings.Contains(name, "credential") || strings.Contains(name, "secret") || strings.HasSuffix(name, ".pem") || strings.HasSuffix(name, ".key")
}
func SafeDir(p string) error {
	if !filepath.IsAbs(p) || filepath.Clean(p) != p || p == "/" {
		return errors.New("caminho absoluto inválido")
	}
	if err := os.MkdirAll(p, 0700); err != nil {
		return err
	}
	real, e := filepath.EvalSymlinks(p)
	if e != nil || real != p {
		return errors.New("diretório com link simbólico")
	}
	info, e := os.Stat(p)
	if e != nil || info.Mode().Perm()&0077 != 0 {
		return fmt.Errorf("diretório deve ser privado (0700): %s", p)
	}
	return nil
}
func Write(path string, b []byte) error {
	dir := filepath.Dir(path)
	if err := SafeDir(dir); err != nil {
		return err
	}
	f, e := os.CreateTemp(dir, ".write-")
	if e != nil {
		return e
	}
	defer os.Remove(f.Name())
	_, e = f.Write(b)
	if e == nil {
		e = f.Sync()
	}
	ce := f.Close()
	if e != nil {
		return e
	}
	if ce != nil {
		return ce
	}
	return os.Rename(f.Name(), path)
}
func Save(path string, v any) error {
	b, e := json.MarshalIndent(v, "", "  ")
	if e != nil {
		return e
	}
	return Write(path, b)
}
func Load(path string, v any) error {
	b, e := os.ReadFile(path)
	if e != nil {
		return e
	}
	return json.Unmarshal(b, v)
}

func Open(root string) (*Store, error) {
	if err := SafeDir(root); err != nil {
		return nil, err
	}
	s := &Store{Root: root, Vault: filepath.Join(root, "palace")}
	for _, d := range []string{s.Vault, filepath.Join(s.Vault, "notes"), filepath.Join(s.Vault, "episodes"), filepath.Join(s.Vault, "attachments")} {
		if err := SafeDir(d); err != nil {
			return nil, err
		}
	}
	// In-memory derivative avoids stale plaintext indexes after removal and restart.
	db, e := sql.Open("kit-fts", ":memory:")
	if e != nil {
		return nil, e
	}
	db.SetMaxOpenConns(1)
	s.db = db
	_, e = db.Exec(`CREATE TABLE files(path TEXT PRIMARY KEY, stamp INTEGER, size INTEGER);
 CREATE TABLE docs(id TEXT PRIMARY KEY, path TEXT, record BLOB, kind TEXT, at TEXT, replaces TEXT);
 CREATE INDEX byfile ON docs(path);
 CREATE INDEX byold ON docs(replaces);
 CREATE VIRTUAL TABLE terms USING fts4(id,body,tokenize=unicode61);
 CREATE TABLE edges(id TEXT, target TEXT, PRIMARY KEY(id,target));
 CREATE INDEX incoming ON edges(target);`)
	if e == nil {
		e = s.Refresh()
	}
	if e != nil {
		db.Close()
		return nil, e
	}
	return s, nil
}
func (s *Store) Close()     { s.db.Close() }
func (s *Store) Count() int { var n int; s.db.QueryRow("SELECT count(*) FROM docs").Scan(&n); return n }

var ValidID = regexp.MustCompile(`^[a-zA-Z0-9_-]{1,96}$`)
var wiki = regexp.MustCompile(`\[\[([^\]|#]+)[^\]]*\]\]`)
var kinds = strings.Fields("episode pref preference fact observation hypothesis decision procedure goal intention experience interest entity project library journal profile conflict research skill proposal identity reminder handoff")

func Known(k string) bool {
	for _, v := range kinds {
		if k == v {
			return true
		}
	}
	return false
}
func (s *Store) Put(r Record) (Record, error) {
	if r.ID == "" {
		r.ID = ID()
	}
	if r.At == "" {
		r.At = Now()
	}
	if !Known(r.Kind) || !ValidID.MatchString(r.ID) || len(r.Text) > 1<<20 || strings.TrimSpace(r.Text) == "" {
		return r, errors.New("tipo, tamanho ou conteúdo inválido")
	}
	if r.Due != "" {
		if _, e := time.Parse(time.RFC3339, r.Due); e != nil {
			return r, e
		}
	}
	if r.Replaces != "" {
		if _, ok := s.Get(r.Replaces); !ok || r.ID == r.Replaces {
			return r, errors.New("referência inválida")
		}
	}
	b, e := json.Marshal(r)
	if e != nil || Sensitive(string(b)) {
		return r, errors.New("possível segredo, registro descartado")
	}
	if _, ok := s.Get(r.ID); ok {
		return r, errors.New("ID já registrado")
	}
	path := filepath.Join("notes", r.Kind, r.ID+".md")
	if r.Kind == "episode" {
		path = filepath.Join("episodes", time.Now().Format("2006/01/02"), r.ID+".jsonl")
		b = append(b, '\n')
	} else {
		meta, e := yaml.Marshal(r)
		if e != nil {
			return r, e
		}
		b = []byte("---\n" + string(meta) + "---\n" + r.Text + "\n")
	}
	abs := filepath.Join(s.Vault, path)
	if _, e = os.Lstat(abs); !errors.Is(e, os.ErrNotExist) {
		return r, errors.New("arquivo já existe")
	}
	if e = Write(abs, b); e != nil {
		return r, e
	}
	fi, e := os.Stat(abs)
	if e != nil {
		return r, e
	}
	return r, s.index(path, fi, []Record{r})
}
func parse(path string, info fs.FileInfo, b []byte) ([]Record, error) {
	if filepath.Ext(path) == ".jsonl" {
		var docs []Record
		sc := bufio.NewScanner(strings.NewReader(string(b)))
		sc.Buffer(nil, 4<<20)
		for sc.Scan() {
			var r Record
			if e := json.Unmarshal(sc.Bytes(), &r); e != nil {
				return nil, e
			}
			docs = append(docs, r)
		}
		return docs, sc.Err()
	}
	t := strings.ReplaceAll(string(b), "\r\n", "\n")
	var r Record
	if strings.HasPrefix(t, "---\n") {
		head, body, ok := strings.Cut(t[4:], "\n---\n")
		if !ok {
			return nil, errors.New("frontmatter incompleto")
		}
		if e := yaml.Unmarshal([]byte(head), &r); e != nil {
			return nil, e
		}
		t = body
	}
	if r.ID == "" {
		r.ID = Digest(path)[:24]
	}
	if r.Kind == "" {
		r.Kind = "fact"
	}
	if r.At == "" {
		r.At = info.ModTime().UTC().Format(time.RFC3339Nano)
	}
	r.Text = strings.TrimSuffix(t, "\n")
	for _, m := range wiki.FindAllStringSubmatch(t, -1) {
		r.Links = append(r.Links, m[1])
	}
	return []Record{r}, nil
}
func (s *Store) index(path string, info fs.FileInfo, docs []Record) error {
	tx, e := s.db.Begin()
	if e != nil {
		return e
	}
	defer tx.Rollback()
	for _, q := range []string{"DELETE FROM terms WHERE rowid IN (SELECT rowid FROM docs WHERE path=?)", "DELETE FROM edges WHERE id IN (SELECT id FROM docs WHERE path=?)", "DELETE FROM docs WHERE path=?", "DELETE FROM files WHERE path=?"} {
		if _, e = tx.Exec(q, path); e != nil {
			return e
		}
	}
	if info != nil {
		if _, e = tx.Exec("INSERT INTO files VALUES (?,?,?)", path, info.ModTime().UnixNano(), info.Size()); e != nil {
			return e
		}
	}
	for _, r := range docs {
		if !ValidID.MatchString(r.ID) {
			return errors.New("id inválido")
		}
		b, _ := json.Marshal(r)
		if Sensitive(string(b)) {
			continue
		}
		out, e := tx.Exec("INSERT INTO docs VALUES(?,?,?,?,?,?)", r.ID, path, b, r.Kind, r.At, r.Replaces)
		if e != nil {
			return e
		}
		n, _ := out.LastInsertId()
		if _, e = tx.Exec("INSERT INTO terms(rowid,id,body) VALUES(?,?,?)", n, r.ID, strings.Join([]string{path, r.Text, r.Source, strings.Join(r.Context, " "), strings.Join(r.Links, " ")}, " ")); e != nil {
			return e
		}
		for _, link := range append(append([]string{}, r.Context...), r.Links...) {
			if _, e = tx.Exec("INSERT OR IGNORE INTO edges VALUES(?,?)", r.ID, strings.ToLower(link)); e != nil {
				return e
			}
		}
	}
	return tx.Commit()
}
func (s *Store) Refresh() error {
	known := map[string][2]int64{}
	rows, e := s.db.Query("SELECT * FROM files")
	if e != nil {
		return e
	}
	for rows.Next() {
		var path string
		var a, b int64
		if e = rows.Scan(&path, &a, &b); e != nil {
			rows.Close()
			return e
		}
		known[path] = [2]int64{a, b}
	}
	rows.Close()
	var invalid int
	e = filepath.WalkDir(s.Vault, func(p string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if d.IsDir() {
			if p != s.Vault && strings.HasPrefix(d.Name(), ".") {
				return fs.SkipDir
			}
			return nil
		}
		if !d.Type().IsRegular() || Hidden(p) || (filepath.Ext(p) != ".md" && filepath.Ext(p) != ".jsonl") {
			return nil
		}
		info, err := d.Info()
		if err != nil {
			return err
		}
		if info.Size() > 8<<20 {
			return nil
		}
		path, _ := filepath.Rel(s.Vault, p)
		if known[path] == [2]int64{info.ModTime().UnixNano(), info.Size()} {
			delete(known, path)
			return nil
		}
		b, err := os.ReadFile(p)
		if err != nil {
			return err
		}
		docs, err := parse(path, info, b)
		if err != nil || s.index(path, info, docs) != nil {
			invalid++
			return nil
		}
		delete(known, path)
		return nil
	})
	if e != nil {
		return e
	}
	for path := range known {
		if e = s.index(path, nil, nil); e != nil {
			return e
		}
	}
	s.Invalid = invalid
	return nil
}
func (s *Store) Get(id string) (Record, bool) {
	var b []byte
	var r Record
	e := s.db.QueryRow("SELECT record FROM docs WHERE id=?", id).Scan(&b)
	ok := e == nil && json.Unmarshal(b, &r) == nil
	return r, ok
}
func Words(s string) []string {
	var words []string
	for _, w := range strings.FieldsFunc(strings.ToLower(s), func(c rune) bool { return !unicode.IsLetter(c) && !unicode.IsDigit(c) }) {
		if len(w) > 2 && !strings.Contains(" como quando para que sobre por com uma dos das nas nos meu minha você isso esse essa este está pelo projeto quero quais onde mais foi fazer ", " "+w+" ") {
			words = append(words, w)
		}
		if len(words) >= 24 {
			break
		}
	}
	return words
}
func (s *Store) Query(q string, args ...any) []Record {
	rows, e := s.db.Query(q, args...)
	if e != nil {
		return nil
	}
	defer rows.Close()
	out := []Record{}
	for rows.Next() {
		var b []byte
		var r Record
		if rows.Scan(&b) == nil && json.Unmarshal(b, &r) == nil {
			out = append(out, r)
		}
	}
	return out
}

const Live = " NOT EXISTS (SELECT 1 FROM docs newer WHERE newer.replaces=d.id) "

func (s *Store) Search(text string, contexts []string, history bool, limit int) []Record {
	words := Words(text)
	var params []any
	query := "SELECT d.record FROM docs d "
	if len(words) > 0 {
		query += " JOIN terms t ON t.rowid=d.rowid WHERE terms MATCH ? "
		params = append(params, strings.Join(words, " OR "))
	} else {
		query += " WHERE 1 "
	}
	if !history {
		query += " AND " + Live
	}
	// Lexical recall followed by entity expansion, overlap and age ranking.
	if len(words) > 0 {
		query += " ORDER BY bm25(matchinfo(terms,'pcxnal')) DESC, d.at DESC LIMIT 80"
	} else {
		query += " ORDER BY d.at DESC LIMIT 24"
	}
	candidates := s.Query(query, params...)
	if len(words) > 0 {
		related := s.relatedByContext(candidates, history)
		candidates = append(candidates, related...)
	}
	for _, c := range contexts {
		candidates = append(candidates, s.Related(c, history)...)
	}
	return rank(candidates, words, contexts, limit)
}
func (s *Store) Related(key string, history bool) []Record {
	q := "SELECT d.record FROM docs d WHERE (d.id IN (SELECT id FROM edges WHERE target=?) OR d.id IN (SELECT target FROM edges WHERE id=?))"
	if !history {
		q += " AND " + Live
	}
	return s.Query(q+" ORDER BY d.at DESC LIMIT 100", strings.ToLower(key), key)
}
