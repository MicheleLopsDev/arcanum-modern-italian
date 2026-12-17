# Experimental macOS Intel builds

On an Intel Mac, run `ARCANUM_MACOS_ARCH=x86_64 bash ./build-macos.sh`.
The build uses `build/macos-x86_64` and produces
`dist/ArcanumModern-macos-x86_64-experimental.zip`. Local builds default to
Apple Silicon. The release workflow builds both architectures on native runners.

The launcher uses the manifest target `macos-x86_64` and checks the experimental
ZIP against `SHA256SUMS.txt`. The matching source archive is
`ArcanumModern-dependency-sources-macos-x86_64.zip`.

The Intel job checks the package on a macOS 15 Intel VM, including Mach-O
architecture, signatures, launcher, movie decoder and archive extraction with
7-Zip 26.06. The build targets macOS 13. Gameplay on physical Macs and support
for specific macOS versions still need testing.
