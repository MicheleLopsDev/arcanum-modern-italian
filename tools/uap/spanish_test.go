package main

import (
	"bytes"
	"compress/gzip"
	"encoding/json"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

type v3Transport func(*http.Request) (*http.Response, error)

func (f v3Transport) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

func TestSpanishDownload(t *testing.T) {
	path := filepath.Join(t.TempDir(), "v3.rar")
	original := http.DefaultTransport
	defer func() { http.DefaultTransport = original }()
	pages, downloads := 0, 0
	http.DefaultTransport = v3Transport(func(req *http.Request) (*http.Response, error) {
		body := "truncated"
		if req.URL.String() == v3Page {
			pages++
			body = "https://download123.mediafire.com/token/Traduccion_ArcanumV3_UAPv91225.rar"
		} else {
			downloads++
		}
		return &http.Response{StatusCode: 200, Body: io.NopCloser(strings.NewReader(body)), Request: req}, nil
	})
	if fetchV3(path) == nil || pages != 2 || downloads != 2 {
		t.Fatalf("bad recovery %d %d", pages, downloads)
	}
	if _, err := os.Stat(path); !os.IsNotExist(err) {
		t.Fatal("partial download remains")
	}
	for _, host := range []string{"http://download10.mediafire.com", "https://download10.mediafire.com.evil.example"} {
		if v3Link.MatchString(host + "/foo/Traduccion_ArcanumV3_UAPv91225.rar") {
			t.Fatal(host)
		}
	}
}

func TestSpanishPlan(t *testing.T) {
	raw, err := assets.ReadFile("data/spanish-plan.json.gz")
	if err != nil {
		t.Fatal(err)
	}
	z, err := gzip.NewReader(bytes.NewReader(raw))
	if err != nil {
		t.Fatal(err)
	}
	defer z.Close()
	var plan translationPlan
	if err = json.NewDecoder(z).Decode(&plan); err != nil {
		t.Fatal(err)
	}
	actions, translated := 0, 0
	moved := map[string]map[int]int{"dlg/01061edward_teach.dlg": {129: 126, 218: 215}, "dlg/01082qintarra_guards.dlg": {23: 22, 31: 34, 35: 40}}
	for _, file := range plan.Files {
		for _, a := range file.Actions {
			actions++
			if id, ok := moved[file.Path][a.ID]; ok && a.Column == 1 {
				if a.SourceID != id {
					t.Fatal(file.Path, a.ID, a.SourceID)
				}
				delete(moved[file.Path], a.ID)
			}
			if a.Column < 1 || a.Column > 2 || a.Column >= file.Columns {
				t.Fatal(file.Path, a.ID)
			}
			if a.Text != nil {
				translated++
				if _, err = encodeGame(*a.Text); err != nil {
					t.Fatal(err)
				}
			} else if a.Source != file.Path || a.SourceColumn < 1 || a.SourceColumn > 2 {
				t.Fatal(file.Path, a.ID)
			}
		}
	}
	for name, remaining := range moved {
		if len(remaining) != 0 {
			t.Fatal(name, remaining)
		}
	}
	if len(plan.Files) != 802 || actions != 93683 || translated != 758 {
		t.Fatalf("unexpected coverage %d/%d/%d", len(plan.Files), actions, translated)
	}
}
