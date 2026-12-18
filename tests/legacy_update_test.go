package main

import (
	"os"
	"path/filepath"
	"testing"
)

// Compiled beside the published Go updater sources, with GOOS selected per case.
func TestLegacyUpdate(t *testing.T) {
	dist, tag := os.Getenv("DIST"), os.Getenv("RELEASE_TAG")
	sums, err := os.ReadFile(filepath.Join(dist, "SHA256SUMS.txt"))
	if err != nil {
		t.Fatal(err)
	}
	for _, platform := range []string{"windows", "linux", "darwin"} {
		t.Run(platform, func(t *testing.T) {
			t.Setenv("TEST_PLATFORM", platform)
			zipName = archiveName()
			archive := filepath.Join(dist, zipName)
			info, err := os.Stat(archive)
			if err != nil {
				t.Fatal(err)
			}
			url := "https://github.com/adraenor/arcanum-modern/releases/download/" + tag + "/" + zipName
			r := release{Tag: tag, Assets: []asset{{Name: zipName, URL: url, Size: info.Size()}}}
			if _, err := r.downloadAsset(zipName); err != nil {
				t.Fatal(err)
			}
			digest, err := archiveChecksum(sums)
			if err != nil {
				t.Fatal(err)
			}
			if actual, err := fileHash(archive); err != nil || actual != digest {
				t.Fatalf("%s checksum: %v", zipName, err)
			}
			root, payload := t.TempDir(), t.TempDir()
			next, err := unpack(archive, payload, tag)
			if err != nil {
				t.Fatal(err)
			}
			put := func(name string) {
				path := filepath.Join(root, name)
				if err := os.MkdirAll(filepath.Dir(path), 0700); err != nil {
					t.Fatal(err)
				}
				if err := os.WriteFile(path, []byte("fixture"), 0600); err != nil {
					t.Fatal(err)
				}
			}
			personal := []string{"modern-ui/launcher.json", "modules/Arcanum/Save/SlotAuto.tfaf", "ArcanumModern/licenses/COPYING"}
			for _, name := range personal {
				put(name)
			}
			put(launcherRelative())
			old := manifest{Version: os.Getenv("OLD_VERSION"), Target: targetName(), Format: 1, Hashes: map[string]string{launcherRelative(): "old"}}
			if err := writeJSON(filepath.Join(root, manifestName), old); err != nil {
				t.Fatal(err)
			}
			if err := install(root, payload, next, nil); err != nil {
				t.Fatal(err)
			}
			if installed, err := readManifest(root); err != nil || installed.Version != next.Version {
				t.Fatalf("installed version: %v", err)
			}
			for _, name := range personal {
				if data, err := os.ReadFile(filepath.Join(root, name)); err != nil || string(data) != "fixture" {
					t.Fatalf("changed %s", name)
				}
			}
			for name, digest := range next.Hashes {
				if actual, err := fileHash(filepath.Join(root, name)); err != nil || actual != digest {
					t.Fatalf("installed %s: %v", name, err)
				}
			}
		})
	}
}
