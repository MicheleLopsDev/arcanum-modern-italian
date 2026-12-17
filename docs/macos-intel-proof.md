# Native Intel build proof (MRV-821)

Experimental native Intel build. Default build and release stay Apple Silicon.
On native Intel macOS, set ARCANUM_MACOS_ARCH=x86_64 on build-macos.sh to select
a separate build tree and local ZIP. Do not copy an ARM build directory into
that tree. The release workflow and artifact list do not publish Intel ZIPs.

The prototype was checked in a standard macOS 15 Intel VM. It assembles the
existing no-game-data layout, checks Mach-O slices and signatures, and runs an
offline package/launcher test, a decoder presence probe and a synthetic archive
test. It does not run the game or query active release assets. The macOS 13
deployment target is the Go toolchain floor, not an assurance of compatibility;
CI logs the actual Mach-O minimums. Passing this VM check does not validate older
OS versions, physical Macs, game timing, rendering or performance.

Only the Intel payload uses the official 7-Zip 26.06 mac-x64 archive and
matching 26.06 source. The Intel packager rejects missing or too-new Mach-O
minimums; a static check does not establish support for that macOS version.
