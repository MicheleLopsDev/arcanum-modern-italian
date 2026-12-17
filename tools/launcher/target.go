package main

import "runtime"

func targetPackage(goos, goarch string) (target, archive string) {
	switch goos {
	case "windows":
		return "windows-x86_64", "ArcanumModern-windows-x64.zip"
	case "darwin":
		if goarch == "amd64" {
			return "macos-x86_64", "ArcanumModern-macos-x86_64-experimental.zip"
		}
		return "macos-arm64", "ArcanumModern-macos-arm64.zip"
	default:
		return "linux-x86_64", "ArcanumModern-linux-x64.zip"
	}
}

func targetName() string {
	target, _ := targetPackage(runtime.GOOS, runtime.GOARCH)
	return target
}

func archiveName() string {
	_, archive := targetPackage(runtime.GOOS, runtime.GOARCH)
	return archive
}
func gameRelative() string {
	switch runtime.GOOS {
	case "windows":
		return "arcanum-modern.exe"
	case "darwin":
		return "Arcanum Modern.app/Contents/MacOS/Arcanum Community Edition"
	default:
		return "arcanum-modern"
	}
}
func launcherRelative() string {
	if runtime.GOOS == "windows" {
		return "renaissance-launcher.exe"
	}
	return "renaissance-launcher"
}
func playRelative() string {
	switch runtime.GOOS {
	case "windows":
		return "Play Arcanum Renaissance.bat"
	case "darwin":
		return "Play Arcanum Renaissance.command"
	default:
		return "Play Arcanum Renaissance.sh"
	}
}
