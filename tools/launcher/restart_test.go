package main

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

// Serve a complete release locally, including the checksum and release notes.
func serveUpdate(t *testing.T, archive string) {
	t.Helper()
	data, err := os.ReadFile(archive)
	if err != nil {
		t.Fatal(err)
	}
	r := release{Tag: "v2.0.2", Published: "2026-11-05", Body: "Fixture notes"}
	base := releasesURL + "/download/" + r.Tag + "/"
	sums := fmt.Appendf(nil, "%x  %s\n", sha256.Sum256(data), zipName)
	r.Assets = []asset{{zipName, base + zipName, int64(len(data))}, {"SHA256SUMS.txt", base + "SHA256SUMS.txt", int64(len(sums))}}
	latest, _ := json.Marshal(r)
	history, _ := json.Marshal([]release{r})
	old := http.DefaultTransport
	t.Cleanup(func() { http.DefaultTransport = old })
	http.DefaultTransport = transportFunc(func(req *http.Request) (*http.Response, error) {
		var body []byte
		switch req.URL.String() {
		case releaseAPI:
			body = latest
		case historyAPI + "?per_page=30&page=1":
			body = history
		case base + zipName:
			body = data
		case base + "SHA256SUMS.txt":
			body = sums
		default:
			return nil, fmt.Errorf("unexpected request %s", req.URL)
		}
		return &http.Response{StatusCode: 200, Body: io.NopCloser(bytes.NewReader(body))}, nil
	})
}

func TestRestartOnlyAfterCommit(t *testing.T) {
	serveUpdate(t, zipFixture(t, t.TempDir(), map[string]string{"ArcanumModern/README.md": "new"}, nil))
	for _, mode := range []string{"installed", "current", "failed", "resumed"} {
		t.Run(mode, func(t *testing.T) {
			root := t.TempDir()
			ver := "2.0.1"
			if mode == "current" || mode == "resumed" {
				ver = "2.0.2"
			}
			fixture(t, root, ver)
			savePreferences(root, preferences{Language: "fr", AutoPlay: false})
			if mode == "failed" {
				put(t, root, "ArcanumModern/README.md", []byte("unmanaged"))
			}
			args := []string{"-window"}
			if mode == "resumed" {
				args = append([]string{"--launcher-updated", ver, "--"}, args...)
			}
			a := newApplication(root, args, false)
			defer a.stop()
			<-a.done
			v := a.snapshot()
			if v.Restart != (mode == "installed") || v.Ready == v.Restart || len(a.args) != 1 || a.args[0] != "-window" || loadPreferences(root).AutoPlay {
				t.Fatalf("unexpected state %+v args=%v", v, a.args)
			}
			if v.Restart && (v.autoStart() || v.Installed != "2.0.2" || exists(filepath.Join(root, ".renaissance-download"))) {
				t.Fatal("restart before cleanup or game enabled in the old process")
			}
		})
	}
}

func TestNativeUpdateRestart(t *testing.T) {
	// Run the old instance in a child so it can exit on Windows or exec on Unix.
	if archive := os.Getenv("RENAISSANCE_TEST_UPDATE_ZIP"); archive != "" {
		root, err := os.Getwd()
		if err != nil {
			t.Fatal(err)
		}
		if !exists(filepath.Join(root, "uap-fixture.json")) {
			t.Fatal("expected an isolated launcher fixture")
		}
		serveUpdate(t, archive)
		release, err := instance(root)
		if err != nil {
			t.Fatal(err)
		}
		defer release()
		a := newApplication(root, []string{"-window", "argument é with spaces"}, false)
		if err := a.runLauncher(loadPreferences(root)); err != nil {
			t.Fatal(err)
		}
		return
	}
	binary := os.Getenv("RENAISSANCE_LAUNCHER_BINARY")
	if binary == "" {
		t.Skip("set RENAISSANCE_LAUNCHER_BINARY to exercise a full update and restart")
	}
	launcher, err := os.ReadFile(binary)
	if err != nil {
		t.Fatal(err)
	}
	root := filepath.Join(t.TempDir(), "game é")
	fixture(t, root, "2.0.1")
	put(t, root, "arcanum1.dat", []byte("test"))
	uapFixture(t, root, 0, false)
	savePreferences(root, preferences{Language: "fr", AutoPlay: true})
	exe, err := os.Executable()
	if err != nil {
		t.Fatal(err)
	}
	game := "#!/bin/sh\nprintf '%s\\n' \"$@\" > game-started.json\n"
	if runtime.GOOS == "windows" {
		data, err := os.ReadFile(exe)
		if err != nil {
			t.Fatal(err)
		}
		game = string(data)
		t.Setenv("RENAISSANCE_TEST_GAME", "1")
		t.Setenv("LocalAppData", t.TempDir())
	} else {
		t.Setenv("XDG_CACHE_HOME", t.TempDir())
		renderer := "ArcanumModern/launcher/renaissance-launcher-ui"
		put(t, root, renderer, []byte("#!/bin/sh\nexec sleep 20\n"))
		if err := os.Chmod(filepath.Join(root, renderer), 0755); err != nil {
			t.Fatal(err)
		}
	}
	archive := zipFixture(t, t.TempDir(), map[string]string{launcherRelative(): string(launcher), gameRelative(): game}, nil)
	ctx, cancel := context.WithTimeout(context.Background(), 25*time.Second)
	defer cancel()
	cmd := exec.CommandContext(ctx, exe, "-test.run=^TestNativeUpdateRestart$")
	cmd.Dir = root
	cmd.Env = append(os.Environ(), "RENAISSANCE_TEST_UPDATE_ZIP="+archive, "HTTPS_PROXY=http://127.0.0.1:1", "NO_PROXY=")
	if output, err := cmd.CombinedOutput(); err != nil {
		t.Fatalf("update: %v %s", err, output)
	}
	started := filepath.Join(root, "game-started.json")
	for ctx.Err() == nil && (!exists(started) || gameRunning(root)) {
		time.Sleep(50 * time.Millisecond)
	}
	log, _ := os.ReadFile(filepath.Join(root, "ArcanumModern/launcher.log"))
	calls, _ := os.ReadFile(filepath.Join(root, "uap-calls"))
	args, _ := os.ReadFile(started)
	if bytes.Count(log, []byte("restart pending version=2.0.2 install_ms=")) != 1 ||
		bytes.Count(log, []byte("restart resumed version=2.0.2")) != 1 ||
		(preparationSupported() && string(calls) != "probe auto\n") ||
		!bytes.Contains(args, []byte("argument é with spaces")) || strings.Contains(string(args), "--launcher-updated") {
		t.Fatalf("restart log=%s helper=%s game=%s", log, calls, args)
	}
}
