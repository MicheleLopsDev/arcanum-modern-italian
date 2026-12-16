package main

import (
	"archive/zip"
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
	"time"
)

type packTransport func(*http.Request) (*http.Response, error)

func (f packTransport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func packFixture(t *testing.T, lang string, legacy bool) (string, *packStore) {
	t.Helper()
	root := t.TempDir()
	base := "modern-ui/uap-" + lang + "/active/"
	put(t, root, base+"ready", []byte("2.0.2-"+lang+"-1\n"))
	put(t, root, base+"hotfix/ready", []byte("1.2.0-"+lang+"-1\n"))
	for _, n := range []string{"Arcanum8.dat", "Arcanum.PATCH8"} {
		put(t, root, base+"hotfix/"+n, []byte("test"))
	}
	if legacy {
		for _, n := range []string{"global.dat", "module.dat", "ready"} {
			put(t, root, "modern-ui/uap-en/active/hotfix/spanish/"+n, []byte("v3-1.2.0-es-1\n"))
		}
	}
	s, e := openPacks(root, "2.5.0")
	if e != nil {
		t.Fatal(e)
	}
	return root, s
}

func fixtureZip(t *testing.T, m packMeta, files map[string]string) []byte {
	t.Helper()
	var buf bytes.Buffer
	w := zip.NewWriter(&buf)
	pm := packManifest{m, map[string]string{}}
	for n, data := range files {
		pm.Files[n] = fmt.Sprintf("%x", sha256.Sum256([]byte(data)))
		f, e := w.Create(n)
		if e != nil {
			t.Fatal(e)
		}
		if _, e = io.WriteString(f, data); e != nil {
			t.Fatal(e)
		}
	}
	f, e := w.Create("pack.json")
	if e != nil {
		t.Fatal(e)
	}
	if e = json.NewEncoder(f).Encode(pm); e != nil {
		t.Fatal(e)
	}
	if e = w.Close(); e != nil {
		t.Fatal(e)
	}
	return buf.Bytes()
}

func TestPackValidation(t *testing.T) {
	_, s := packFixture(t, "fr", true)
	if s.active() != "" || s.legacy || s.compatible(s.release("es").packMeta) == nil {
		t.Fatal("wrong edition")
	}
	m := s.release("es").packMeta
	m.Locale = "zz"
	m.Editions = []string{"fr"}
	for _, data := range []string{"a\tb\na\tc", "a\tb\tc", "a\t\xff", "%d\t%s", "%s\t%n", "abc\t%04d", "@i3@\t@i4@", "a\tb\x00", "#only"} {
		if validInterface([]byte(data)) == nil {
			t.Errorf("accepted %q", data)
		}
	}
	for _, n := range []string{"../save/Slot0001.gsi", "global/mes/con.mes", "module/dlg/../hidden.dlg", "global/mes/evil.exe", "global/mes/A.mes", "global/mes/a.mes:bad", "a\\b.mes", "/global/file.mes", "module/maps/bad.sec"} {
		if e := s.install(fixtureZip(t, m, map[string]string{n: "x"}), nil); e == nil {
			t.Errorf("accepted %s", n)
		}
	}
	if _, e := readCatalogue([]byte("{\"format\":1,\"FORMAT\":1}")); e == nil {
		t.Fatal("ambiguous JSON")
	}
	for _, files := range []map[string]string{{"interface.tsv": "A\tB"}, {"global/mes/demo.mes": "{1}{Hola}"}, {"module/dlg/demo.dlg": "{1}{Hallo}", "interface.tsv": "A\tB"}} {
		if e := s.install(fixtureZip(t, m, files), nil); e != nil {
			t.Fatal(e)
		}
		if e := s.selectPack(m.Locale); e != nil {
			t.Fatal(e)
		}
		if s.active() != m.Locale {
			t.Fatal("manual import")
		}
	}
	if e := s.selectPack("off"); e != nil || s.active() != "" {
		t.Fatal(e)
	}
	if e := s.remove(m.Locale); e != nil {
		t.Fatal(e)
	}
	if e := s.remove(".."); e == nil {
		t.Fatal("path traversal")
	}
	t.Setenv("ARCANUM_UI_LANGUAGE", "ru")
	if s.active() != "ru" {
		t.Fatal("missing environment override")
	}
}

func TestPackUpdates(t *testing.T) {
	root, s := packFixture(t, "en", true)
	put(t, root, "modules/Arcanum/Save/Slot0000.tfai", []byte("untouched"))
	if s.active() != "legacy" {
		t.Fatal("legacy fallback")
	}
	ctx := context.Background()
	var data []byte
	var catalogue []byte
	s.client.Transport = packTransport(func(r *http.Request) (*http.Response, error) {
		b := data
		if r.URL.String() == catalogueURL {
			b = catalogue
		} else if !strings.HasPrefix(r.URL.String(), "https://github.com/adraenor/arcanum-renaissance-spanish-pack/releases/download/") {
			t.Fatal(r.URL)
		}
		return &http.Response{StatusCode: 200, Body: io.NopCloser(bytes.NewReader(b)), Request: r}, nil
	})
	if s.download(ctx, "es") == nil || s.active() != "legacy" {
		t.Fatal("failed migration")
	}
	for _, v := range []string{"1.0.1", "1.0.2"} {
		p := *s.release("es")
		p.Version = v
		p.Asset = "arcanum-es-" + v + ".zip"
		data = fixtureZip(t, p.packMeta, map[string]string{"interface.tsv": "Level\tNivel", "module/mes/check.mes": "{0}{" + v + "}"})
		p.SHA256 = fmt.Sprintf("%x", sha256.Sum256(data))
		catalogue, _ = json.Marshal(packCatalogue{1, s.catalogue.Revision + 1, []packRelease{p}})
		if e := s.refresh(ctx); e != nil {
			t.Fatal(e)
		}
		if v == "1.0.2" {
			if err := s.selectPack("off"); err != nil {
				t.Fatal(err)
			}
			opts := s.options()
			if len(opts) != 4 || opts[2].command != "select" || opts[3].command != "download" {
				t.Fatal("cannot select installed version offline", opts)
			}
			if err := s.selectPack("es"); err != nil {
				t.Fatal(err)
			}
		}
		if e := s.download(ctx, "es"); e != nil {
			t.Fatal(e)
		}
		if s.active() != "es" {
			t.Fatal("migration")
		}
		if e := s.selectPack("es"); e != nil {
			t.Fatal(e)
		}
		data = data[:len(data)/2]
		if s.download(ctx, "es") == nil {
			t.Fatal("accepted truncated download")
		}
		data = append(data, []byte("corrupt")...)
		if s.download(ctx, "es") == nil {
			t.Fatal("accepted bad digest")
		}
		catalogue = []byte("broken")
		if s.refresh(ctx) == nil {
			t.Fatal("bad catalogue")
		}
		restart, e := openPacks(root, s.engine)
		if e != nil || restart.active() != "es" || restart.release("es").Version != v {
			t.Fatal("offline restart")
		}
		m, e := restart.local("es")
		if e != nil || m.Version != v {
			t.Fatal("lost working copy", e)
		}
	}
	path := filepath.Join(s.dir, "es")
	if e := os.Rename(path, path+".previous"); e != nil {
		t.Fatal(e)
	}
	if s.active() != "es" {
		t.Fatal("rollback")
	}
	if e := s.remove("es"); e != nil || s.active() != "" {
		t.Fatal("disable", e)
	}
	for _, name := range []string{"modules/Arcanum/Save/Slot0000.tfai", "modern-ui/uap-en/active/hotfix/spanish/ready"} {
		if !exists(filepath.Join(root, name)) {
			t.Fatal(name)
		}
	}
}

// Optional end-to-end gate for the actual GitHub release or a candidate ZIP.
// Only writes beneath a disposable test directory.
func TestPublishedPack(t *testing.T) {
	src := os.Getenv("RENAISSANCE_PACK_TEST")
	if src == "" {
		t.Skip("set RENAISSANCE_PACK_TEST to a ZIP or github")
	}
	root, s := packFixture(t, "en", false)
	var e error
	if src == "github" {
		e = s.download(context.Background(), "es")
	} else {
		var b []byte
		b, e = os.ReadFile(src)
		if e == nil {
			e = s.install(b, nil)
		}
	}
	if e != nil {
		t.Fatal(e)
	}
	if s.active() != "" {
		t.Fatal("enabled without consent")
	}
	if e = s.selectPack("es"); e != nil {
		t.Fatal(e)
	}
	put(t, root, manifestName, []byte("{\"version\":\"v"+s.engine+"\"}"))
	env := packEnvironment(root)
	if !slices.Contains(env, "ARCANUM_UI_LANGUAGE=es") || !slices.Contains(env, "ARCANUM_GAME_ENCODING=windows-1252") {
		t.Fatal("missing engine environment")
	}
	if got := s.language(); got != "es" {
		t.Fatal(got)
	}
	m, e := s.local("es")
	if e != nil {
		t.Fatal(e)
	}
	if len(m.Files) < 800 {
		t.Fatal("missing translation resources")
	}
	for _, n := range []string{"global/mes/stat.mes", "global/mes/spell.mes", "global/house/pack.mes", "module/dlg/48301_estate_agent.dlg", "global/tutorial/pack/journal.mes", "interface.tsv"} {
		if m.Files[n] == "" {
			t.Fatal(n)
		}
	}
	if src == "github" {
		old, _ := packFixture(t, "en", true)
		a := &application{root: old}
		a.state.Installed = s.engine
		a.migrateSpanish(context.Background())
		migrated, err := openPacks(old, s.engine)
		if err != nil || migrated.active() != "es" || !migrated.legacy {
			t.Fatal("legacy upgrade", err)
		}
	}
	t.Log("verified", m.Name, m.Version, len(m.Files), "files")
	if e = s.remove("es"); e != nil {
		t.Fatal(e)
	}
	if !slices.Contains(packEnvironment(root), "ARCANUM_UI_LANGUAGE=off") {
		t.Fatal("disabled overlay still active")
	}
	if !exists(filepath.Join(root, "modern-ui/uap-en/active/ready")) {
		t.Fatal("lost UAP")
	}
}

func TestPackCandidate(t *testing.T) {
	src := os.Getenv("RENAISSANCE_PACK_CANDIDATE")
	if src == "" {
		t.Skip("set RENAISSANCE_PACK_CANDIDATE to a ZIP")
	}
	data, e := regularPackFile(src, packLimit)
	if e != nil {
		t.Fatal(e)
	}
	stage := t.TempDir()
	if err := extractPack(data, stage); err != nil {
		t.Fatal(err)
	}
	m, e := validatePack(stage)
	if e != nil {
		t.Fatal(e)
	}
	t.Logf("%s (%s) %s, %d files, SHA-256 %x", m.Name, m.Locale, m.Version, len(m.Files), sha256.Sum256(data))
}

func TestPackMenu(t *testing.T) {
	for _, lang := range []string{"fr", "en"} {
		t.Run(lang, func(t *testing.T) {
			root, s := packFixture(t, lang, false)
			a := &application{root: root}
			a.state = view{Ready: true, Installed: "v" + s.engine}
			a.migrateSpanish(context.Background())
			if exists(s.dir) || s.language() != lang {
				t.Fatal("unexpected automatic install")
			}
			m := s.release("es").packMeta
			m.Locale = "zz"
			m.Name = "Test"
			m.Editions = []string{lang}
			put(t, root, "modern-ui/language-packs/local.zip", fixtureZip(t, m, map[string]string{"interface.tsv": "Play\tStart"}))
			run := func(command string) packPage {
				t.Helper()
				a.packCommand(command)
				deadline := time.Now().Add(10 * time.Second)
				for a.snapshot().Pack.Working {
					if time.Now().After(deadline) {
						t.Fatal(command, "timeout")
					}
					time.Sleep(time.Millisecond)
				}
				return a.snapshot().Pack
			}
			if !run("open").Open || a.snapshot().autoStart() {
				t.Fatal("launcher did not pause")
			}
			if run("previous").Command != "import" {
				t.Fatal("missing local archive")
			}
			run("apply")
			if p := run("previous"); p.ID != "zz" || p.Command != "select" {
				t.Fatal(p)
			}
			if p := run("apply"); p.Language != "zz" || s.active() != "zz" || a.snapshot().playLabel("zz") != "Start" {
				t.Fatal(p)
			}
			if !run("remove").Confirm || s.active() != "zz" {
				t.Fatal("confirmation")
			}
			if p := run("remove"); p.Language != lang || s.choice() != "off" || exists(filepath.Join(s.dir, "zz")) {
				t.Fatal(p)
			}
			if run("close").Open || !a.snapshot().autoStart() {
				t.Fatal("launcher did not resume")
			}
		})
	}
}

func TestPackDamage(t *testing.T) {
	root, s := packFixture(t, "en", true)
	m := s.release("es").packMeta
	m.Locale = "zz"
	bad := m
	bad.Hotfix = "8.0.0"
	if s.install(fixtureZip(t, bad, map[string]string{"interface.tsv": "A\tB"}), nil) == nil {
		t.Fatal("incompatible pack")
	}
	zip := fixtureZip(t, m, map[string]string{"interface.tsv": "A\tB"})
	if e := s.install(zip, nil); e != nil {
		t.Fatal(e)
	}
	if e := s.selectPack("zz"); e != nil {
		t.Fatal(e)
	}
	put(t, root, "modern-ui/language-packs/zz/interface.tsv", []byte("A\tchanged"))
	if s.active() != "legacy" || s.install(zip, nil) == nil || s.remove("zz") == nil {
		t.Fatal("damaged directory activated or overwritten")
	}
	if e := os.Remove(filepath.Join(s.dir, "zz", "interface.tsv")); e != nil {
		t.Fatal(e)
	}
	if s.selectPack("zz") == nil || s.active() != "legacy" {
		t.Fatal("missing file")
	}
}
