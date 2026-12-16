package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"unicode/utf8"
)

type packMeta struct {
	Format                                                   int
	Locale, Name, Author, License, Version, Minimum, Maximum string
	Editions                                                 []string
	UAP, Hotfix                                              string
	Modules                                                  []string
	Encoding                                                 string
}
type packManifest struct {
	packMeta
	Files map[string]string
}
type packRelease struct {
	packMeta
	Repo, Asset, SHA256 string
}
type packCatalogue struct {
	Format, Revision int
	Packs            []packRelease
}

const packLimit = 64 << 20

var localePattern = regexp.MustCompile("^[a-z]{2,3}(-[a-z]{2,8})*$")
var digestPattern = regexp.MustCompile("^[a-f0-9]{64}$")
var repositoryPattern = regexp.MustCompile("^[A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9._-]+$")
var resourcePattern = regexp.MustCompile("^(interface\\.tsv|notices/[A-Za-z0-9_-]+\\.(txt|rtf)|(module|global)/([a-z0-9_][a-z0-9_ '.-]*/)+[a-z0-9_][a-z0-9_ '.-]*\\.(mes|dlg))$")
var reservedPart = regexp.MustCompile("(?i)^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\\.|$)")
var packFormat = regexp.MustCompile("%[-+ #0'123456789.*$hljztL]*[diuoxXfFeEgGaAcspn%]|@[sktpid][0-9]+@")

func validLocale(s string) bool {
	return len(s) <= 15 && localePattern.MatchString(s) && s != "off" && s != "auto" && !reservedPart.MatchString(s)
}

func validVersion(s string) bool { _, ok := version(s); return ok && !strings.HasPrefix(s, "v") }

func (m packMeta) validate() error {
	if m.Format != 1 || !validLocale(m.Locale) || m.Name == "" || m.Author == "" || m.License == "" || len(m.Name) > 100 || strings.ContainsAny(m.Name+m.Author+m.License, "\n\r\t\x00") ||
		!validVersion(m.Version) || !validVersion(m.Minimum) || !validVersion(m.Maximum) || newer(m.Maximum, m.Minimum) ||
		len(m.Editions) == 0 || len(m.Editions) > 2 || len(m.Modules) > 1 ||
		(m.Encoding != "windows-1252" && m.Encoding != "windows-1251" && m.Encoding != "utf-8") ||
		(m.UAP != "" && !validVersion(m.UAP)) || (m.Hotfix != "" && !validVersion(m.Hotfix)) {
		return fmt.Errorf("invalid language manifest")
	}
	for _, e := range m.Editions {
		if e != "fr" && e != "en" {
			return fmt.Errorf("unknown edition")
		}
	}
	if len(m.Modules) > 0 && m.Modules[0] != "Arcanum" {
		return fmt.Errorf("unsupported module")
	}
	return nil
}

// Reject ambiguous duplicate keys (including case aliases accepted by encoding/json).
func packJSON(b []byte, target any) error {
	if !utf8.Valid(b) {
		return fmt.Errorf("invalid UTF-8")
	}
	d := json.NewDecoder(bytes.NewReader(b))
	var walk func(int) error
	walk = func(depth int) error {
		if depth > 8 {
			return fmt.Errorf("manifest nesting")
		}
		t, e := d.Token()
		if e != nil {
			return e
		}
		if t != json.Delim('{') && t != json.Delim('[') {
			return nil
		}
		keys := map[string]bool{}
		for d.More() {
			if t == json.Delim('{') {
				k, e := d.Token()
				if e != nil {
					return e
				}
				name := strings.ToLower(k.(string))
				if keys[name] {
					return fmt.Errorf("duplicate JSON key %s", name)
				}
				keys[name] = true
			}
			if e := walk(depth + 1); e != nil {
				return e
			}
		}
		_, e = d.Token()
		return e
	}
	if e := walk(0); e != nil {
		return e
	}
	if _, e := d.Token(); e != io.EOF {
		return fmt.Errorf("trailing JSON")
	}
	d = json.NewDecoder(bytes.NewReader(b))
	d.DisallowUnknownFields()
	return d.Decode(target)
}

func readCatalogue(b []byte) (packCatalogue, error) {
	var c packCatalogue
	if e := packJSON(b, &c); e != nil {
		return c, e
	}
	if c.Format != 1 || c.Revision < 1 || len(c.Packs) == 0 {
		return c, fmt.Errorf("invalid catalogue")
	}
	seen := map[string]bool{}
	for _, p := range c.Packs {
		if p.validate() != nil || seen[p.Locale] || !repositoryPattern.MatchString(p.Repo) || strings.Contains(p.Repo, "..") || p.Asset != "arcanum-"+p.Locale+"-"+p.Version+".zip" || !digestPattern.MatchString(p.SHA256) {
			return c, fmt.Errorf("invalid catalogue entry %s", p.Locale)
		}
		seen[p.Locale] = true
	}
	return c, nil
}

func validInterface(b []byte) error {
	if !utf8.Valid(b) || bytes.HasPrefix(b, []byte{0xef, 0xbb, 0xbf}) || len(b) > 1<<20 {
		return fmt.Errorf("invalid UTF-8 interface")
	}
	seen := map[string]bool{}
	for i, l := range strings.Split(string(b), "\n") {
		l = strings.TrimSuffix(l, "\r")
		if l == "" || strings.HasPrefix(l, "#") {
			continue
		}
		k, v, _ := strings.Cut(l, "\t")
		args := packFormat.FindAllString(k, -1)
		if k == "" || v == "" || seen[k] || strings.ContainsAny(k+v, "\r\t\x00") || len(seen) >= 4096 ||
			strings.Count(k, "%") != strings.Count(v, "%") || !slices.Equal(args, packFormat.FindAllString(v, -1)) {
			return fmt.Errorf("invalid interface.tsv line %d", i+1)
		}
		for _, a := range args {
			if strings.HasSuffix(a, "n") {
				return fmt.Errorf("unsafe format")
			}
		}
		seen[k] = true
	}
	if len(seen) == 0 {
		return fmt.Errorf("empty catalogue")
	}
	return nil
}

func validResource(name string) bool {
	if len(name) > 170 || !resourcePattern.MatchString(name) || strings.Contains(name, "..") {
		return false
	}
	for _, part := range strings.Split(name, "/") {
		if reservedPart.MatchString(part) || strings.HasSuffix(part, ".") || strings.HasSuffix(part, " ") {
			return false
		}
	}
	return true
}

func regularPackFile(path string, limit int64) ([]byte, error) {
	info, e := os.Lstat(path)
	if e != nil {
		return nil, e
	}
	if !info.Mode().IsRegular() || info.Size() > limit {
		return nil, fmt.Errorf("invalid file: %s", filepath.Base(path))
	}
	return os.ReadFile(path)
}

func validatePack(dir string) (packManifest, error) {
	var m packManifest
	info, e := os.Lstat(dir)
	if e != nil {
		return m, e
	}
	if !info.IsDir() {
		return m, fmt.Errorf("missing pack")
	}
	b, e := regularPackFile(filepath.Join(dir, "pack.json"), 1<<20)
	if e != nil {
		return m, e
	}
	if e = packJSON(b, &m); e != nil {
		return m, e
	}
	if e = m.validate(); e != nil {
		return m, e
	}
	total, count := 0, 0
	content := false
	e = filepath.WalkDir(dir, func(p string, d os.DirEntry, e error) error {
		if e != nil {
			return e
		}
		if d.IsDir() {
			return nil
		}
		name, err := filepath.Rel(dir, p)
		if err != nil {
			return err
		}
		name = filepath.ToSlash(name)
		if name == "pack.json" {
			return nil
		}
		count++
		if !validResource(name) || count > 4096 || !digestPattern.MatchString(m.Files[name]) || strings.HasPrefix(name, "module/") && len(m.Modules) == 0 {
			return fmt.Errorf("invalid pack member %s", name)
		}
		b, e := regularPackFile(p, 8<<20)
		if e != nil {
			return e
		}
		total += len(b)
		if len(b) == 0 || total > packLimit || fmt.Sprintf("%x", sha256.Sum256(b)) != m.Files[name] {
			return fmt.Errorf("corrupt pack member %s", name)
		}
		if strings.HasPrefix(name, "notices/") {
			return nil
		}
		content = true
		if bytes.IndexByte(b, 0) >= 0 {
			return fmt.Errorf("binary resource")
		}
		if name == "interface.tsv" {
			return validInterface(b)
		}
		if m.Encoding == "utf-8" && !utf8.Valid(b) {
			return fmt.Errorf("invalid UTF-8 resource")
		}
		return nil
	})
	if e == nil && (!content || count != len(m.Files)) {
		e = fmt.Errorf("incomplete pack")
	}
	return m, e
}

func extractPack(data []byte, stage string) error {
	if len(data) > packLimit {
		return fmt.Errorf("archive too large")
	}
	z, e := zip.NewReader(bytes.NewReader(data), int64(len(data)))
	if e != nil {
		return e
	}
	if len(z.File) > 4097 {
		return fmt.Errorf("too many files")
	}
	seen := map[string]bool{}
	left := int64(packLimit)
	for _, f := range z.File {
		k := strings.ToLower(f.Name)
		if !f.Mode().IsRegular() || seen[k] || f.Name != "pack.json" && !validResource(f.Name) || f.UncompressedSize64 > 8<<20 || f.UncompressedSize64 > uint64(left) {
			return fmt.Errorf("unsafe pack member %q", f.Name)
		}
		seen[k] = true
		r, e := f.Open()
		if e != nil {
			return e
		}
		b, e := io.ReadAll(io.LimitReader(r, int64(f.UncompressedSize64)+1))
		r.Close()
		if e != nil || len(b) != int(f.UncompressedSize64) {
			return fmt.Errorf("damaged ZIP")
		}
		left -= int64(len(b))
		p := filepath.Join(stage, filepath.FromSlash(f.Name))
		if e = os.MkdirAll(filepath.Dir(p), 0700); e != nil {
			return e
		}
		if e = os.WriteFile(p, b, 0600); e != nil {
			return e
		}
	}
	return nil
}
