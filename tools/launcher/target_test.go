package main

import (
	"runtime"
	"strings"
	"testing"
)

func TestTargetPackageNames(t *testing.T) {
	for _, test := range []struct{ os, arch, manifest, archive string }{
		{"darwin", "amd64", "macos-x86_64", "ArcanumModern-macos-x86_64-experimental.zip"},
		{"darwin", "arm64", "macos-arm64", "ArcanumModern-macos-arm64.zip"},
		{"windows", "amd64", "windows-x86_64", "ArcanumModern-windows-x64.zip"},
		{"linux", "amd64", "linux-x86_64", "ArcanumModern-linux-x64.zip"},
	} {
		manifest, archive := targetPackage(test.os, test.arch)
		if manifest != test.manifest || archive != test.archive {
			t.Errorf("%s/%s got %s and %s", test.os, test.arch, manifest, archive)
		}
	}
}

func TestIntelMacRejectsArm64UpdateChecksum(t *testing.T) {
	if runtime.GOOS != "darwin" || runtime.GOARCH != "amd64" {
		t.Skip("requires native Intel macOS test binary")
	}
	digest := strings.Repeat("a", 64)
	if _, err := archiveChecksum([]byte(digest + "  ArcanumModern-macos-arm64.zip\n")); err == nil {
		t.Fatal("accepted the Apple Silicon checksum")
	}
	if _, err := archiveChecksum([]byte(digest + "  ArcanumModern-macos-x86_64.zip\n")); err == nil {
		t.Fatal("accepted the unsuffixed Intel checksum")
	}
	if got, err := archiveChecksum([]byte(digest + "  ArcanumModern-macos-x86_64-experimental.zip\n")); err != nil || got != digest {
		t.Fatalf("Intel checksum rejected: %q, %v", got, err)
	}
}
