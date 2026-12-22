# macOS Intel builds

On an Intel Mac, run `ARCANUM_MACOS_ARCH=x86_64 bash ./build-macos.sh`.
The build uses `build/macos-x86_64` and produces
`dist/ArcanumModern-macos-x86_64.zip`. Local builds default to
Apple Silicon. The release workflow builds both architectures on native runners.

Launchers from 2.5.2 onward look up `macos-x86_64` in `renaissance-update.json`
and verify the ZIP against `SHA256SUMS.txt`. Intel users still on 2.5.1 need to
install the current ZIP manually once. The matching source archive is
`ArcanumModern-dependency-sources-macos-x86_64.zip`.

The Intel job checks the package on a macOS 15 Intel VM, including Mach-O
architecture, signatures, launcher, movie decoder and archive extraction with
7-Zip 26.06. The build targets macOS 13. Gameplay on physical Macs and support
for specific macOS versions still need testing.
