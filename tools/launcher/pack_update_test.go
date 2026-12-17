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
	"path/filepath"
	"strings"
	"testing"
)

func TestPackStartupUpdate(t *testing.T) {
	for _, mode := range []string{
		"current", "updated", "cached", "expired", "same", "older", "incompatible",
		"disabled", "override", "unlisted", "missing", "offline", "skip", "cancel", "corrupt", "unavailable",
	} {
		t.Run(mode, func(t *testing.T) {
			root, s := packFixture(t, "en", false)
			old := *s.release("es")
			old.Version, old.Asset = "1.0.0", "arcanum-es-1.0.0.zip"
			if mode == "expired" {
				old.Maximum = s.engine
			}
			data := fixtureZip(t, old.packMeta, map[string]string{"interface.tsv": "Play\tAnterior"})
			old.SHA256 = fmt.Sprintf("%x", sha256.Sum256(data))
			s.catalogue = packCatalogue{1, 1, []packRelease{old}}
			if err := s.install(data, &old); err != nil {
				t.Fatal(err)
			}
			if err := s.selectPack("es"); err != nil {
				t.Fatal(err)
			}

			ctx, cancel := context.WithCancel(context.Background())
			defer cancel()
			a := &application{root: root, state: view{Phase: "current"}}
			next := old
			next.Version = "1.1.0"
			wantChecks, wantDownloads := 1, 1
			switch mode {
			case "updated":
				a.state.Phase = "updated"
			case "expired":
				s.engine, next.Maximum = "2.6.0", "2.99.99"
			case "same":
				next.Version, wantDownloads = old.Version, 0
			case "older":
				next.Version, wantDownloads = "0.9.9", 0
			case "incompatible":
				next.Minimum, next.Maximum, wantDownloads = "3.0.0", "3.99.99", 0
			case "disabled", "override", "unlisted", "missing", "offline", "skip":
				wantChecks, wantDownloads = 0, 0
				switch mode {
				case "disabled":
					if err := s.selectPack("off"); err != nil {
						t.Fatal(err)
					}
				case "override":
					t.Setenv("ARCANUM_UI_LANGUAGE", "es")
				case "unlisted":
					s.catalogue.Packs = nil
				case "missing":
					if err := os.Rename(filepath.Join(s.dir, "es"), filepath.Join(s.dir, "aside")); err != nil {
						t.Fatal(err)
					}
				case "offline":
					a.state.Phase = "offline"
				case "skip":
					cancel()
				}
			}
			next.Asset = "arcanum-es-" + next.Version + ".zip"
			archive := fixtureZip(t, next.packMeta, map[string]string{"interface.tsv": "Play\tNuevo"})
			next.SHA256 = fmt.Sprintf("%x", sha256.Sum256(archive))
			catalogue := packCatalogue{1, 2, []packRelease{next}}
			if mode == "cached" {
				s.catalogue = catalogue
			}
			checks, downloads := 0, 0
			s.client.Transport = packTransport(func(r *http.Request) (*http.Response, error) {
				var body []byte
				switch r.URL.String() {
				case catalogueURL:
					checks++
					if mode == "cached" {
						return nil, fmt.Errorf("catalogue offline")
					}
					body, _ = json.Marshal(catalogue)
				case "https://github.com/" + next.Repo + "/releases/download/v" + next.Version + "/" + next.Asset:
					downloads++
					body = archive
					switch mode {
					case "cancel":
						cancel()
					case "corrupt":
						body = data
					case "unavailable":
						return nil, fmt.Errorf("download offline")
					}
				default:
					t.Fatal(r.URL)
				}
				return &http.Response{StatusCode: 200, Request: r, Body: io.NopCloser(bytes.NewReader(body))}, nil
			})
			phase, choice := a.snapshot().Phase, s.choice()
			s.checked = make(map[string]packManifest)
			a.updateSelectedPack(ctx, s)
			if a.snapshot().Phase != phase || s.choice() != choice || checks != wantChecks || downloads != wantDownloads {
				t.Fatalf("phase=%s choice=%s checks=%d downloads=%d", a.snapshot().Phase, s.choice(), checks, downloads)
			}
			m, err := s.local("es")
			if mode == "missing" {
				if err == nil {
					t.Fatal("installed a missing pack")
				}
				return
			}
			want := old.Version
			if wantDownloads == 1 {
				message := "language update failed"
				if mode != "cancel" && mode != "corrupt" && mode != "unavailable" {
					want, message = next.Version, "language updated"
				}
				log, _ := os.ReadFile(filepath.Join(root, "ArcanumModern", "launcher.log"))
				if !strings.Contains(string(log), message+" locale=es") || !strings.Contains(string(log), "elapsed_ms=") {
					t.Fatalf("unexpected log: %s", log)
				}
			}
			if err != nil || m.Version != want {
				t.Fatalf("want %s, got %s: %v", want, m.Version, err)
			}
			if want != old.Version {
				before := launcherText.Load()
				defer launcherText.Store(before)
				if s.loadLabels() != "es" || localized("es", "Jouer", "Play") != "Nuevo" {
					t.Fatal("new translation not available before Play")
				}
			}
		})
	}
}
