package main

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"sync"
	"time"
)

type view struct {
	Pack                  packPage
	Phase                 string
	Percent               int
	Tag, Notes, Installed string
	Ready, Fatal, Restart bool
	Offer                 int
	GameLanguage, Stage   string
}
type application struct {
	mu       sync.Mutex
	state    view
	root     string
	args     []string
	cancel   context.CancelFunc
	done     chan struct{}
	preview  bool
	history  []release
	stop     context.CancelFunc
	answer   chan bool
	language string
}

func (a *application) snapshot() view    { a.mu.Lock(); defer a.mu.Unlock(); return a.state }
func (a *application) set(f func(*view)) { a.mu.Lock(); defer a.mu.Unlock(); f(&a.state) }
func (a *application) phase(p string)    { a.set(func(v *view) { v.Phase = p }) }
func (a *application) record(err error)  { a.logf("%v", err) }
func (a *application) logf(format string, args ...any) {
	log := newProcessLog(a.root, "launcher.log")
	defer log.Close()
	fmt.Fprintf(log, "%s %s\n", time.Now().Format(time.RFC3339Nano), fmt.Sprintf(format, args...))
}
func (a *application) finish(phase string, fatal bool) {
	a.set(func(v *view) { v.Phase = phase; v.Fatal = fatal })
}
func (a *application) run(ctx, preparation context.Context) {
	defer close(a.done)
	a.update(ctx)
	if a.snapshot().Restart {
		return // Only the new launcher may prepare or start the game.
	}
	if !a.snapshot().Fatal && preparation.Err() == nil {
		a.prepareUAP(preparation)
	}
	if !a.snapshot().Fatal && preparation.Err() == nil {
		a.migrateSpanish(preparation)
		if store, err := openPacks(a.root, a.snapshot().Installed); err == nil {
			store.checked = make(map[string]packManifest)
			a.updateSelectedPack(ctx, store)
			lang := store.loadLabels()
			a.set(func(v *view) { v.Pack.Language = lang })
		}
	}
	a.set(func(v *view) { v.Ready = true })
	if a.snapshot().Pack.Open {
		a.packCommand("open")
	}
}
func (a *application) update(ctx context.Context) {
	if err := recoverInstall(a.root); err != nil {
		a.record(err)
		a.finish("recovery", true)
		return
	}
	resume := ""
	if len(a.args) >= 3 && a.args[0] == "--launcher-updated" && a.args[2] == "--" {
		resume, a.args = a.args[1], a.args[3:]
	}
	if m, e := readManifest(a.root); e == nil {
		if _, valid := version(m.Version); valid {
			a.set(func(v *view) { v.Installed = m.Version })
			if resume == m.Version {
				a.logf("restart resumed version=%s build=%s", resume, buildVersion)
				a.set(func(v *view) { v.Phase = "updated"; v.Percent = 100 })
				return
			}
		}
	}
	client := updateClient()
	r, err := latest(ctx, client, releaseAPI)
	if err != nil {
		a.record(err)
		if ctx.Err() != nil {
			a.finish("skipped", false)
		} else {
			a.finish("offline", false)
		}
		return
	}
	history, historyErr := releaseHistory(ctx, client, historyAPI)
	if historyErr != nil {
		a.record(fmt.Errorf("release history: %w", historyErr))
		history = a.history
	}
	a.history = recentReleases(append([]release{r}, history...))
	a.set(func(v *view) { v.Tag = r.Tag; v.Notes = historyText(a.history) })
	if raw, e := json.Marshal(a.history); e == nil {
		_ = os.WriteFile(filepath.Join(a.root, "ArcanumModern", "launcher-history.json"), raw, 0600)
	}
	// Cache only release text; it is displayed as text and never executed.
	if raw, e := json.Marshal(r); e == nil {
		_ = os.WriteFile(filepath.Join(a.root, "ArcanumModern", "launcher-release.json"), raw, 0600)
	}
	if !newer(a.snapshot().Installed, r.Tag) {
		a.finish("current", false)
		return
	}
	if gameRunning(a.root) {
		a.finish("running", true)
		return
	}
	work, err := downloadWorkspace(a.root)
	if err != nil {
		a.record(err)
		a.finish("failed", false)
		return
	}
	defer os.RemoveAll(work)
	a.phase("download")
	err = download(ctx, client, r, filepath.Join(work, "update.zip"), func(p int) { a.set(func(v *view) { v.Percent = p }) })
	if err == nil && ctx.Err() == nil {
		a.phase("verify")
		var m manifest
		payload := filepath.Join(work, "payload")
		m, err = unpack(filepath.Join(work, "update.zip"), payload, r.Tag)
		if err == nil && ctx.Err() == nil {
			if gameRunning(a.root) {
				a.finish("running", true)
				return
			}
			// UI cancels only before this phase; from here it waits for commit/rollback.
			a.phase("install")
			start := time.Now()
			err = install(a.root, payload, m, nil)
			if err == nil {
				a.logf("restart pending version=%s install_ms=%d", m.Version, time.Since(start).Milliseconds())
				a.set(func(v *view) {
					v.Installed, v.Percent, v.Phase, v.Restart = m.Version, 100, "updated", true
				})
				return
			}
		}
	}
	if ctx.Err() != nil {
		a.finish("skipped", false)
		return
	}
	a.record(err)
	if e := recoverInstall(a.root); e != nil {
		a.record(e)
		a.finish("recovery", true)
		return
	}
	a.finish("failed", false)
}

// Close the old UI and finish staging cleanup before handing off to the
// installed launcher. Every verified package includes its own launcher.
func (a *application) runLauncher(p preferences) error {
	err := showLauncher(a, p)
	a.stop()
	<-a.done
	v := a.snapshot()
	if !v.Restart {
		return err
	}
	if err != nil {
		a.record(err)
	}
	args := append([]string{"--launcher-updated", v.Installed, "--"}, a.args...)
	if err = restartLauncher(a.root, args); err != nil {
		a.logf("restart failed version=%s: %v", v.Installed, err)
	}
	return err
}

func newApplication(root string, args []string, preview bool) *application {
	a := &application{root: root, language: loadPreferences(root).Language, args: args, done: make(chan struct{}), answer: make(chan bool, 1), preview: preview, state: view{Phase: "check", Installed: buildVersion}}
	if m, e := readManifest(root); e == nil {
		if _, valid := version(m.Version); valid {
			a.state.Installed = m.Version
		}
	}
	if b, e := os.ReadFile(filepath.Join(root, "ArcanumModern", "launcher-release.json")); e == nil {
		var r release
		if json.Unmarshal(b, &r) == nil {
			a.state.Tag = r.Tag
			a.state.Notes = releaseText(r.Body)
			a.history = recentReleases([]release{r})
		}
	}
	if b, e := os.ReadFile(filepath.Join(root, "ArcanumModern", "launcher-history.json")); e == nil {
		var history []release
		if json.Unmarshal(b, &history) == nil && len(recentReleases(history)) > 0 {
			a.history = recentReleases(history)
			a.state.Tag = a.history[0].Tag
			a.state.Notes = historyText(a.history)
		}
	}
	ctx, cancel := context.WithCancel(context.Background())
	a.cancel = cancel
	preparation, stop := context.WithCancel(context.Background())
	a.stop = func() { cancel(); stop() }
	if preview {
		a.state = view{Phase: "download", Percent: 64, Installed: buildVersion, Tag: "v2.0.2", Notes: releaseText("## Arcanum Renaissance\n\n### Character creation\n- Import a custom portrait, crop it and convert it in game.\n- Create backgrounds with native effects and advanced editing.\n\n### Improvements\n- Various bug fixes not covered by UAP.\n\nRelease notes are displayed in their published language.\n\n### Compatibility\nYour saves, settings and custom content are preserved.\n\n### Installation\nBoth the setup and the ZIP include the Renaissance launcher.\n\n### Credits\nBased on Arcanum Community Edition.")}
		a.state.Notes = historyText([]release{{Tag: "v2.2.1", Published: "preview", Body: "Feedbacks et historique des cinq dernières versions."}, {Tag: "v2.2.0", Published: "preview", Body: a.state.Notes}})
		a.state.Tag = "v2.2.1"
		close(a.done)
	} else {
		go a.run(ctx, preparation)
	}
	return a
}

var markdownLink = regexp.MustCompile(`\[([^\]]+)\]\(([^)]+)\)`)

func releaseText(raw string) string {
	raw = strings.ReplaceAll(raw, "\r", "")
	raw = markdownLink.ReplaceAllString(raw, "$1 ($2)")
	lines := strings.Split(raw, "\n")
	for i, line := range lines {
		line = strings.TrimLeft(line, "#")
		line = strings.TrimSpace(line)
		line = strings.ReplaceAll(line, "**", "")
		line = strings.ReplaceAll(line, "`", "")
		if strings.HasPrefix(line, "- ") {
			line = "• " + line[2:]
		}
		lines[i] = line
	}
	return strings.Join(lines, "\r\n")
}
func (a *application) launch() error {
	if a.preview {
		return nil
	}
	if gameRunning(a.root) {
		return fmt.Errorf("Arcanum Renaissance is already running")
	}
	args := a.args
	if len(args) == 0 {
		args = []string{"-geometry=1280x720"}
	}
	args = append([]string{"--renaissance-launcher"}, args...)
	return runGame(a.root, args)
}

type preferences struct {
	Language string `json:"language"`
	AutoPlay bool   `json:"auto_play"`
}

func loadPreferences(root string) preferences {
	p := preferences{Language: systemLanguage(), AutoPlay: true}
	if b, e := os.ReadFile(filepath.Join(root, "modern-ui", "launcher.json")); e == nil {
		_ = json.Unmarshal(b, &p)
	}
	if p.Language != "fr" && p.Language != "es" {
		p.Language = "en"
	}
	return p
}
func savePreferences(root string, p preferences) {
	b, e := json.Marshal(p)
	if e == nil {
		_ = os.WriteFile(filepath.Join(root, "modern-ui", "launcher.json"), b, 0600)
	}
}
