package main

import (
	"archive/zip"
	"crypto/sha256"
	"encoding/binary"
	"fmt"
	"os"
	"path/filepath"
	"testing"
)

func TestHotfixPrototypeCacheIdentity(t *testing.T) {
	name := "proto/010114 - food.pro"
	original := make([]byte, 464)
	binary.LittleEndian.PutUint32(original, 119)
	binary.LittleEndian.PutUint16(original[4:], 65535)
	binary.LittleEndian.PutUint16(original[28:], 1)
	cached := append([]byte(nil), original...)
	cached[31], cached[99] = 42, 67 // Padding and allocator ID only.
	if hotfixResourceHash(original, name) != hotfixResourceHash(cached, name) {
		t.Fatal("generated cache rejected")
	}
	cached[300] = 1 // A persisted object field must never be ignored.
	if hotfixResourceHash(original, name) == hotfixResourceHash(cached, name) {
		t.Fatal("changed object accepted")
	}
	cached = append(cached, 0)
	if hotfixResourceHash(original, name) == hotfixResourceHash(cached, name) {
		t.Fatal("unknown layout accepted")
	}
}

func TestHotfixLooseConflictsAndCaseVariants(t *testing.T) {
	root := t.TempDir()
	name := "proto/010114 - food.pro"
	raw := make([]byte, 464)
	binary.LittleEndian.PutUint32(raw, 119)
	binary.LittleEndian.PutUint16(raw[4:], 65535)
	binary.LittleEndian.PutUint16(raw[28:], 1)
	for _, dir := range []string{"Proto", "proto"} {
		if err := os.MkdirAll(filepath.Join(root, dir), 0700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(root, dir, "010114 - food.pro"), raw, 0600); err != nil {
			t.Fatal(err)
		}
	}
	b := &hotfixBase{layers: []hotfixLayer{{directory: root}}}
	c := hotfixCatalog{Inputs: map[string][]string{name: {hotfixResourceHash(raw, name)}}}
	if err := checkHotfixInputs(b, c); err != nil {
		t.Fatal(err)
	}
	raw[300] = 1
	if err := os.WriteFile(filepath.Join(root, name), raw, 0600); err != nil {
		t.Fatal(err)
	}
	if err := checkHotfixInputs(b, c); err == nil {
		t.Fatal("conflicting loose prototype accepted")
	}
}

func TestHotfixMetadataAndCorruptDownload(t *testing.T) {
	c, err := loadHotfixCatalog()
	if err != nil {
		t.Fatal(err)
	}
	if c.Version != hotfixVersion || len(c.Inputs) != 436 || len(c.Assets) != 2 {
		t.Fatal("incomplete pinned catalog")
	}
	download := t.TempDir()
	if err := os.WriteFile(filepath.Join(download, "Arcanum8.dat"), []byte("bad download"), 0600); err != nil {
		t.Fatal(err)
	}
	// Empty inputs isolate integrity checking from compatibility checking.
	c.Inputs = nil
	output := filepath.Join(t.TempDir(), "stage")
	if err := buildHotfix(t.TempDir(), &hotfixBase{language: "en"}, output, download, c); err == nil {
		t.Fatal("corrupt download accepted")
	}
	if _, err := os.Stat(filepath.Join(output, "ready")); !os.IsNotExist(err) {
		t.Fatal("failed preparation activated")
	}
}

func TestHotfixCEArchive(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, hotfixPackage)
	contents := map[string]string{"Arcanum8.dat": "global", "modules/Arcanum/Arcanum.PATCH8": "module"}
	c := hotfixCatalog{Assets: map[string]backupEntry{}}
	for name, data := range contents {
		c.Assets[filepath.Base(name)] = backupEntry{int64(len(data)), fmt.Sprintf("%x", sha256.Sum256([]byte(data)))}
	}
	write := func() {
		f, err := os.Create(path)
		if err != nil {
			t.Fatal(err)
		}
		z := zip.NewWriter(f)
		for name, data := range contents {
			w, err := z.Create(name)
			if err != nil {
				t.Fatal(err)
			}
			if _, err = w.Write([]byte(data)); err != nil {
				t.Fatal(err)
			}
		}
		if err = z.Close(); err != nil {
			t.Fatal(err)
		}
		if err = f.Close(); err != nil {
			t.Fatal(err)
		}
		sum, size, err := fileHash(path)
		if err != nil {
			t.Fatal(err)
		}
		c.Archive = backupEntry{size, sum}
	}
	write()
	output := t.TempDir()
	if err := prepareHotfixFiles(output, dir, c); err != nil {
		t.Fatal(err)
	}
	for name, want := range c.Assets {
		if err := verify(filepath.Join(output, name), want); err != nil {
			t.Fatal(err)
		}
	}
	c.Archive.SHA256 = "invalid"
	if err := prepareHotfixFiles(t.TempDir(), dir, c); err == nil {
		t.Fatal("corrupt ZIP accepted")
	}
	contents["Arcanum8.dat"] = "broken"
	write()
	if err := prepareHotfixFiles(t.TempDir(), dir, c); err == nil {
		t.Fatal("corrupt inner file accepted")
	}
	delete(contents, "Arcanum8.dat")
	contents["../Arcanum8.dat"] = "global"
	write()
	if err := prepareHotfixFiles(t.TempDir(), dir, c); err == nil {
		t.Fatal("unexpected path accepted")
	}
}

func TestHotfixFailedActivationRestoresPrevious(t *testing.T) {
	root := t.TempDir()
	active := filepath.Join(root, "active")
	if err := os.Mkdir(active, 0700); err != nil {
		t.Fatal(err)
	}
	marker := filepath.Join(active, "ready")
	if err := os.WriteFile(marker, []byte("1.1.0-fr-1\n"), 0600); err != nil {
		t.Fatal(err)
	}
	if err := replaceHotfix(active, filepath.Join(root, "missing"), filepath.Join(root, "previous")); err == nil {
		t.Fatal("activated a missing stage")
	}
	if raw, err := os.ReadFile(marker); err != nil || string(raw) != "1.1.0-fr-1\n" {
		t.Fatal("previous hotfix was not restored")
	}
}
