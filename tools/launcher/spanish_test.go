package main

import (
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
