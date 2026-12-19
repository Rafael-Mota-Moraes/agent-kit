package palace

import (
	"archive/tar"
	"compress/gzip"
	"errors"
	"filippo.io/age"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"strings"
)

// Snapshot includes only portable data. Executables, session locks, configuration,
// keys and Git history are deliberately outside the archive.
func (s *Store) Snapshot(dest string) (string, error) {
	if err := SafeDir(dest); err != nil {
		return "", err
	}
	if dest == s.Root || strings.HasPrefix(dest, s.Root+"/") {
		return "", errors.New("destino deve ficar fora dos dados do serviço")
	}
	keyPath := filepath.Join(s.Root, "backup.agekey")
	if _, err := os.Lstat(keyPath); os.IsNotExist(err) {
		id, err := age.GenerateX25519Identity()
		if err != nil {
			return "", err
		}
		if err = Write(keyPath, []byte(id.String()+"\n")); err != nil {
			return "", err
		}
	}
	key, err := readKey(keyPath)
	if err != nil {
		return "", err
	}
	tmp, err := os.CreateTemp(dest, ".backup-")
	if err != nil {
		return "", err
	}
	defer os.Remove(tmp.Name())
	defer tmp.Close()
	encrypted, err := age.Encrypt(tmp, key.Recipient())
	if err != nil {
		return "", err
	}
	gz := gzip.NewWriter(encrypted)
	tw := tar.NewWriter(gz)
	err = filepath.WalkDir(s.Vault, func(p string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if p == s.Vault {
			return nil
		}
		if strings.HasPrefix(d.Name(), ".") {
			if d.IsDir() {
				return fs.SkipDir
			}
			return nil
		}
		if !d.Type().IsRegular() || Hidden(p) {
			return nil
		}
		fi, err := d.Info()
		if err != nil {
			return err
		}
		name, _ := filepath.Rel(s.Vault, p)
		if err = tw.WriteHeader(&tar.Header{Name: name, Size: fi.Size(), Mode: 0600, ModTime: fi.ModTime()}); err != nil {
			return err
		}
		f, err := os.Open(p)
		if err != nil {
			return err
		}
		defer f.Close()
		_, err = io.Copy(tw, f)
		return err
	})
	if err != nil {
		return "", err
	}
	for _, w := range []io.Closer{tw, gz, encrypted} {
		if err = w.Close(); err != nil {
			return "", err
		}
	}
	if err = tmp.Sync(); err != nil {
		return "", err
	}
	if err = Restore(tmp.Name(), keyPath, ""); err != nil {
		return "", err
	}
	name := filepath.Join(dest, "palace-"+strings.ReplaceAll(Now(), ":", "-")+".tar.gz.age")
	return name, os.Rename(tmp.Name(), name)
}
func readKey(path string) (*age.X25519Identity, error) {
	st, err := os.Lstat(path)
	if err != nil || !st.Mode().IsRegular() || st.Mode().Perm()&0077 != 0 {
		return nil, errors.New("chave de backup ausente ou desprotegida")
	}
	b, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	return age.ParseX25519Identity(strings.TrimSpace(string(b)))
}
func Restore(src, keyPath, target string) error {
	key, err := readKey(keyPath)
	if err != nil {
		return err
	}
	f, err := os.Open(src)
	if err != nil {
		return err
	}
	defer f.Close()
	r, err := age.Decrypt(f, key)
	if err != nil {
		return err
	}
	gz, err := gzip.NewReader(r)
	if err != nil {
		return err
	}
	defer gz.Close()
	dir := filepath.Dir(keyPath)
	if target != "" {
		if err = SafeDir(target); err != nil {
			return err
		}
		dir = target
	}
	tmp, err := os.MkdirTemp(dir, ".validate-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(tmp)
	vault := filepath.Join(tmp, "palace")
	tr := tar.NewReader(gz)
	for {
		h, err := tr.Next()
		if err == io.EOF {
			break
		}
		if err != nil {
			return err
		}
		if h.Typeflag != tar.TypeReg || !filepath.IsLocal(h.Name) || filepath.Clean(h.Name) != h.Name {
			return errors.New("arquivo inseguro no backup")
		}
		p := filepath.Join(vault, h.Name)
		if err = SafeDir(filepath.Dir(p)); err != nil {
			return err
		}
		out, err := os.OpenFile(p, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
		if err != nil {
			return err
		}
		_, err = io.Copy(out, tr)
		ce := out.Close()
		if err != nil {
			return err
		}
		if ce != nil {
			return ce
		}
	}
	if _, err = io.Copy(io.Discard, gz); err != nil {
		return err
	}
	if _, err = io.Copy(io.Discard, r); err != nil {
		return err
	}
	check, err := Open(tmp)
	if err != nil {
		return err
	}
	check.Close()
	if check.Invalid > 0 {
		return errors.New("backup contém registros inválidos")
	}
	if target != "" {
		if err = SafeDir(target); err != nil {
			return err
		}
		to := filepath.Join(target, "palace")
		if _, err = os.Lstat(to); !os.IsNotExist(err) {
			return errors.New("palácio existente preservado")
		}
		return os.Rename(vault, to)
	}
	return nil
}

// Records have individual files. Refuse to delete manually combined journals.
func (s *Store) Erase(ids map[string]bool) error {
	var paths []string
	for id := range ids {
		var path string
		var count int
		if err := s.db.QueryRow("SELECT path,(SELECT count(*) FROM docs b WHERE b.path=d.path) FROM docs d WHERE id=?", id).Scan(&path, &count); err != nil {
			return err
		}
		if count != 1 {
			return errors.New("registro divide arquivo, separe-o antes")
		}
		paths = append(paths, path)
	}
	for _, p := range paths {
		if err := os.Remove(filepath.Join(s.Vault, p)); err != nil {
			return err
		}
	}
	return s.Refresh()
}
