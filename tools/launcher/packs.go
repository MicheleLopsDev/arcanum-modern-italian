package main

import (
	"context"
	"crypto/sha256"
	_ "embed"
	"fmt"
	"net/http"
	"os"
	"path/filepath"
	"reflect"
	"slices"
	"strings"
	"time"
)

// Only the engine maintainers choose repositories and digests. A pack cannot
// nominate its own update server or grant itself a more recent version.
const catalogueURL = "https://raw.githubusercontent.com/" + repository + "/main/tools/launcher/language-packs.json"

//go:embed language-packs.json
var defaultCatalogue []byte

type packStore struct {
	root                              string
	dir, edition, uap, hotfix, engine string
	legacyDir                         string
	legacy                            bool
	catalogue                         packCatalogue
	client                            *http.Client
	checked                           map[string]packManifest
}

func packDir(root string, parts ...string) (string, error) {
	dir := root
	for _, part := range parts {
		dir = filepath.Join(dir, part)
		info, e := os.Lstat(dir)
		if os.IsNotExist(e) {
			continue
		}
		if e != nil || !info.IsDir() {
			return "", fmt.Errorf("unsafe pack directory")
		}
	}
	return dir, nil
}

func openPacks(root, engine string) (*packStore, error) {
	dir, e := packDir(root, "modern-ui", "language-packs")
	if e != nil {
		return nil, e
	}
	c, e := readCatalogue(defaultCatalogue)
	if e != nil {
		return nil, e
	}
	s := &packStore{root: root, dir: dir, engine: strings.TrimPrefix(engine, "v"), catalogue: c, client: updateClient()}
	if b, e := regularPackFile(filepath.Join(dir, "catalogue.json"), 1<<20); e == nil {
		if cached, e := readCatalogue(b); e == nil && cached.Revision > c.Revision {
			s.catalogue = cached
		}
	}
	for _, lang := range []string{"fr", "en"} {
		base := filepath.Join(root, "modern-ui", "uap-"+lang, "active")
		match := func(name, want string) bool {
			b, e := regularPackFile(filepath.Join(base, name), 64)
			return e == nil && string(b) == want+"\n"
		}
		if !match("ready", "2.0.2-"+lang+"-1") {
			continue
		}
		s.edition = lang
		s.uap = "2.0.2"
		if match("hotfix/ready", "1.2.0-"+lang+"-1") && exists(filepath.Join(base, "hotfix/Arcanum8.dat")) && exists(filepath.Join(base, "hotfix/Arcanum.PATCH8")) {
			s.hotfix = "1.2.0"
			if lang == "en" && match("hotfix/spanish/ready", "v3-1.2.0-es-1") {
				s.legacyDir = filepath.Join(base, "hotfix", "spanish")
				s.legacy = exists(filepath.Join(s.legacyDir, "global.dat")) && exists(filepath.Join(s.legacyDir, "module.dat"))
			}
		}
		break
	}
	for _, file := range directoryNames(root) {
		if strings.EqualFold(file, "arcanum5.dat") {
			s.uap = ""
			s.hotfix = ""
			s.legacyDir = ""
			s.legacy = false
		}
		if s.edition == "" && strings.EqualFold(file, "arcanum3.dat") {
			if stat, e := os.Stat(filepath.Join(root, file)); e == nil {
				switch stat.Size() {
				case 10170607:
					s.edition = "fr"
				case 9605011:
					s.edition = "en"
				}
			}
		}
	}
	return s, nil
}

func directoryNames(dir string) []string {
	files, _ := os.ReadDir(dir)
	var names []string
	for _, f := range files {
		names = append(names, f.Name())
	}
	return names
}

func (s *packStore) compatible(m packMeta) error {
	if !validVersion(s.engine) || newer(s.engine, m.Minimum) || newer(m.Maximum, s.engine) {
		return fmt.Errorf("requires Renaissance %s–%s", m.Minimum, m.Maximum)
	}
	if !slices.Contains(m.Editions, s.edition) && !(s.edition == "" && slices.Contains(m.Editions, "fr") && slices.Contains(m.Editions, "en")) || m.UAP != "" && m.UAP != s.uap || m.Hotfix != "" && m.Hotfix != s.hotfix {
		return fmt.Errorf("requires %s · UAP %s · Hotfixes %s", strings.Join(m.Editions, "/"), m.UAP, m.Hotfix)
	}
	return nil
}

func (s *packStore) write(name string, b []byte) error {
	if e := os.MkdirAll(s.dir, 0700); e != nil {
		return e
	}
	f, e := os.CreateTemp(s.dir, ".write-")
	if e != nil {
		return e
	}
	defer os.Remove(f.Name())
	_, e = f.Write(b)
	ce := f.Close()
	if e != nil {
		return e
	}
	if ce != nil {
		return ce
	}
	return os.Rename(f.Name(), filepath.Join(s.dir, name))
}

func (s *packStore) refresh(ctx context.Context) error {
	ctx, cancel := context.WithTimeout(ctx, 10*time.Second)
	defer cancel()
	b, e := readRemote(ctx, s.client, catalogueURL, 1<<20)
	if e != nil {
		return e
	}
	c, e := readCatalogue(b)
	if e != nil {
		return e
	}
	if c.Revision < s.catalogue.Revision || c.Revision == s.catalogue.Revision && !reflect.DeepEqual(c, s.catalogue) {
		return fmt.Errorf("stale catalogue")
	}
	if c.Revision == s.catalogue.Revision {
		return nil
	}
	if e = s.write("catalogue.json", b); e != nil {
		return e
	}
	s.catalogue = c
	return nil
}

func (s *packStore) choice() string {
	if b, e := regularPackFile(filepath.Join(s.dir, "selected"), 32); e == nil {
		l := strings.TrimSpace(string(b))
		if validLocale(l) || l == "off" {
			return l
		}
	}
	return "auto"
}

func (s *packStore) local(locale string) (packManifest, error) {
	if !validLocale(locale) {
		return packManifest{}, fmt.Errorf("invalid locale")
	}
	if m, ok := s.checked[locale]; ok {
		return m, nil
	}
	path := filepath.Join(s.dir, locale)
	// A previous process may have stopped between the two directory renames.
	if _, e := os.Lstat(path); os.IsNotExist(e) {
		old := path + ".previous"
		if m, e := validatePack(old); e == nil && m.Locale == locale {
			if e = os.Rename(old, path); e != nil {
				return m, e
			}
		}
	}
	m, e := validatePack(path)
	if e == nil && m.Locale != locale {
		e = fmt.Errorf("locale mismatch")
	}
	if e == nil && s.checked != nil {
		s.checked[locale] = m
	}
	return m, e
}

func (s *packStore) selectPack(locale string) error {
	if locale != "auto" && locale != "off" {
		m, e := s.local(locale)
		if e != nil {
			return e
		}
		if e = s.compatible(m.packMeta); e != nil {
			return e
		}
	}
	return s.write("selected", []byte(locale+"\n"))
}

func (s *packStore) release(locale string) *packRelease {
	for _, p := range s.catalogue.Packs {
		if p.Locale == locale {
			return &p
		}
	}
	return nil
}

func (s *packStore) download(ctx context.Context, locale string) error {
	p := s.release(locale)
	if p == nil {
		return fmt.Errorf("not in catalogue")
	}
	if e := s.compatible(p.packMeta); e != nil {
		return e
	}
	ctx, cancel := context.WithTimeout(ctx, 60*time.Second)
	defer cancel()
	url := "https://github.com/" + p.Repo + "/releases/download/v" + p.Version + "/" + p.Asset
	b, e := readRemote(ctx, s.client, url, packLimit)
	if e != nil {
		return e
	}
	if err := ctx.Err(); err != nil {
		return err
	}
	if gameRunning(s.root) {
		return fmt.Errorf("game is running")
	}
	return s.install(b, p)
}

func (s *packStore) install(b []byte, p *packRelease) error {
	digest := fmt.Sprintf("%x", sha256.Sum256(b))
	if p != nil && p.SHA256 != digest {
		return fmt.Errorf("SHA-256 mismatch")
	}
	if e := os.MkdirAll(s.dir, 0700); e != nil {
		return e
	}
	stage, e := os.MkdirTemp(s.dir, ".stage-")
	if e != nil {
		return e
	}
	defer os.RemoveAll(stage)
	if e = extractPack(b, stage); e != nil {
		return e
	}
	m, e := validatePack(stage)
	if e != nil {
		return e
	}
	if e = s.compatible(m.packMeta); e != nil {
		return e
	}
	if p == nil {
		p = s.release(m.Locale)
	}
	if p != nil && (digest != p.SHA256 || !reflect.DeepEqual(m.packMeta, p.packMeta)) {
		return fmt.Errorf("catalogue mismatch")
	}
	path := filepath.Join(s.dir, m.Locale)
	old := path + ".previous"
	_, statErr := os.Lstat(path)
	if statErr != nil && !os.IsNotExist(statErr) {
		return statErr
	}
	if statErr == nil {
		current, e := s.local(m.Locale)
		if e != nil {
			return fmt.Errorf("unmanaged or damaged directory: %w", e)
		}
		if newer(m.Version, current.Version) {
			return fmt.Errorf("older pack")
		}
		if e = os.Rename(path, old); e != nil {
			return e
		}
	}
	if e = os.Rename(stage, path); e != nil {
		if statErr == nil {
			if rollback := os.Rename(old, path); rollback != nil {
				return fmt.Errorf("%w (rollback: %v)", e, rollback)
			}
		}
		return e
	}
	if statErr == nil {
		return os.RemoveAll(old)
	}
	return nil
}

func (s *packStore) remove(locale string) error {
	if _, e := s.local(locale); e != nil {
		return e
	}
	if s.choice() == locale || s.choice() == "auto" && s.legacy && locale == "es" {
		if e := s.selectPack("off"); e != nil {
			return e
		}
	}
	return os.RemoveAll(filepath.Join(s.dir, locale))
}

func (s *packStore) migrateSpanish(ctx context.Context, root string) error {
	if _, override := os.LookupEnv("ARCANUM_UI_LANGUAGE"); override || s.legacyDir == "" || ctx.Err() != nil {
		return nil
	}
	choice := s.choice()
	automatic := choice == "auto" && s.legacy
	if (!automatic && choice != "es") || gameRunning(root) {
		return nil
	}
	// Earlier launchers could already have installed the pack in automatic mode.
	path := filepath.Join(s.dir, "es")
	if automatic && !exists(path) && !exists(path+".previous") {
		if err := s.download(ctx, "es"); err != nil {
			return err
		}
	}

	// Reopen from disk without cached checks, as on the next launch.
	fresh, err := openPacks(root, s.engine)
	if err != nil {
		return err
	}
	if fresh.legacyDir == "" || (automatic && !fresh.legacy) || ctx.Err() != nil {
		return nil
	}
	fresh.checked = make(map[string]packManifest)
	m, err := fresh.local("es")
	if err != nil {
		return err
	}
	if err = fresh.compatible(m.packMeta); err != nil {
		return err
	}
	if !m.replacesLegacySpanish(fresh.release("es")) {
		return fmt.Errorf("unrecognised Spanish replacement pack")
	}
	if ctx.Err() != nil || gameRunning(root) || fresh.choice() != choice {
		return nil
	}
	// Automatic mode derives Spanish from the very files we are about to retire.
	if automatic {
		if err := fresh.selectPack("es"); err != nil {
			return err
		}
	}
	if fresh.choice() != "es" || fresh.active() != "es" {
		return fmt.Errorf("Spanish selection was not saved")
	}
	return removeLegacySpanish(root)
}

func (m packManifest) replacesLegacySpanish(release *packRelease) bool {
	// A compatible installed version remains usable offline after a catalogue update.
	if release == nil || m.Files["interface.tsv"] == "" {
		return false
	}
	expected := release.packMeta
	expected.Version = m.Version
	if !reflect.DeepEqual(m.packMeta, expected) {
		return false
	}
	// Interface-only packs cannot replace the two legacy game archives.
	var global, module bool
	for name := range m.Files {
		global = global || strings.HasPrefix(name, "global/")
		module = module || strings.HasPrefix(name, "module/")
	}
	return global && module
}

func removeLegacySpanish(root string) error {
	dir, err := packDir(root, "modern-ui", "uap-en", "active", "hotfix", "spanish")
	if err != nil {
		return err
	}
	files := []string{"global.dat", "module.dat", "ready"}
	for _, name := range files {
		info, err := os.Lstat(filepath.Join(dir, name))
		if os.IsNotExist(err) && name != "ready" {
			continue
		}
		if err != nil || !info.Mode().IsRegular() {
			return fmt.Errorf("unsafe legacy Spanish file: %s", name)
		}
	}
	// Remove the marker last so a locked archive can be retried on the next launch.
	for _, name := range files {
		if err := os.Remove(filepath.Join(dir, name)); err != nil && !os.IsNotExist(err) {
			return err
		}
	}
	entries, err := os.ReadDir(dir)
	if err != nil || len(entries) != 0 {
		return err
	}
	return os.Remove(dir)
}

// A missing or damaged selection falls back to the existing game. An empty
// override explicitly suppresses the legacy overlay without deleting it.
func (s *packStore) active() string {
	if l, ok := os.LookupEnv("ARCANUM_UI_LANGUAGE"); ok {
		return l
	}
	l := s.choice()
	if l == "auto" && s.legacy {
		l = "es"
	}
	if validLocale(l) {
		if m, e := s.local(l); e == nil && s.compatible(m.packMeta) == nil {
			return l
		}
	}
	if l != "off" && s.legacy {
		return "legacy"
	}
	return ""
}

func packEnvironment(root string) []string {
	env := os.Environ()
	if _, ok := os.LookupEnv("ARCANUM_UI_LANGUAGE"); ok {
		return env
	}
	engine := buildVersion
	if m, e := readManifest(root); e == nil {
		engine = m.Version
	}
	if s, e := openPacks(root, engine); e == nil {
		s.checked = make(map[string]packManifest)
		l := s.active()
		if l != "legacy" {
			if l == "" {
				l = "off"
			}
			env = append(env, "ARCANUM_UI_LANGUAGE="+l)
			if _, explicit := os.LookupEnv("ARCANUM_GAME_ENCODING"); !explicit && validLocale(l) {
				if m, e := s.local(l); e == nil {
					for name := range m.Files {
						if strings.HasPrefix(name, "global/") || strings.HasPrefix(name, "module/") {
							env = append(env, "ARCANUM_GAME_ENCODING="+m.Encoding)
							break
						}
					}
				}
			}
		}
	}
	return env
}
