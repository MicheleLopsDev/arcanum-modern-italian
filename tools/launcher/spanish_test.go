package main

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestSpanishLocales(t *testing.T) {
	for tag, want := range map[string]string{"es-ES": "es", "es-MX": "es", "es_AR.UTF-8": "es", "es-419": "es", "es-US": "es", "ES": "es", "es_CO:en": "es", "en_ES": "en", "et": "en", "fr_CA": "fr", "C": "en"} {
		if got := uiLanguage(tag); got != want {
			t.Errorf("%s: %s", tag, got)
		}
	}
	root := t.TempDir()
	put(t, root, "modern-ui/launcher.json", []byte("{\"language\":\"es\"}"))
	if loadPreferences(root).Language != "es" {
		t.Fatal("lost explicit Spanish preference")
	}
}

func TestSpanishConsent(t *testing.T) {
	for _, test := range []struct {
		probe          int
		manual, accept bool
		want           string
	}{
		{24, false, true, "probe es\ninstall es\n"},
		{25, false, false, "probe es\ndecline es\n"},
		{21, true, true, "probe auto\ninstall es\n"},
	} {
		root := t.TempDir()
		uapFixture(t, root, test.probe, false)
		a := &application{root: root, answer: make(chan bool, 1)}
		if !test.manual {
			a.selectLanguage("es")
		}
		ctx, cancel := context.WithCancel(context.Background())
		defer cancel()
		done := make(chan struct{})
		go func() { a.prepareUAP(ctx); close(done) }()
		awaitOffer(t, a)
		if test.manual {
			a.selectLanguage(nextLanguage("en"))
		}
		v := a.snapshot()
		if v.GameLanguage != "es" || !strings.Contains(v.notes("es"), "Clan DLAN") || v.autoStart() || v.secondaryLabel("es") != "Instalar en español" {
			t.Fatal(v)
		}
		a.respond(test.accept)
		<-done
		calls, _ := os.ReadFile(filepath.Join(root, "uap-calls"))
		if string(calls) != test.want || a.snapshot().Phase == "uap-failed" {
			t.Fatal(string(calls))
		}
	}
}
