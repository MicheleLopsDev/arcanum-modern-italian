#!/usr/bin/env python3
"""Portable checks for rejecting incompatible/non-standalone macOS releases."""
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    'package_macos', Path(__file__).resolve().parents[1]/'tools/package-macos.py')
package = importlib.util.module_from_spec(spec)
spec.loader.exec_module(package)


class MacPackageTests(unittest.TestCase):
    def test_release_archive_names(self):
        self.assertEqual(package.default_archive('arm64').name, 'ArcanumModern-macos-arm64.zip')
        self.assertEqual(package.default_archive('x86_64').name, 'ArcanumModern-macos-x86_64.zip')

    def test_install_notice_matches_packaged_architecture(self):
        arm_reference = package.ROOT/'tools/macos/INSTALL.txt'
        intel_reference = package.ROOT/'tools/macos/INSTALL-INTEL.txt'
        with tempfile.TemporaryDirectory() as work:
            output = Path(work)/'INSTALL.txt'
            package.copy_install_notice(output, 'arm64')
            self.assertEqual(output.read_bytes(), arm_reference.read_bytes())
            package.copy_install_notice(output, 'x86_64')
            self.assertEqual(output.read_bytes(), intel_reference.read_bytes())
            text = output.read_text(encoding='utf-8')
            self.assertIn('macOS Intel (x86_64)', text)
            self.assertNotIn('experimental', text.lower())
            self.assertIn(package.default_archive('x86_64').name, text)
            self.assertIn('SHA256SUMS.txt', text)
            self.assertIn('stop and report the exact', text)
            self.assertIn('Do not disable or work around macOS protections', text)
            self.assertNotIn('Open Anyway', text)
            self.assertNotRegex(text, r'Requires macOS [0-9]')
            with self.assertRaises(KeyError):
                package.copy_install_notice(output, 'universal')

    def test_native_arm64_executable(self):
        package.validate_macho(struct.pack('<8I', 0xfeedfacf, 0x100000c, 0, 2, 0, 0, 0, 0))

    def test_native_intel_thin_executable_and_dylib(self):
        for kind in (2, 6):
            intel = struct.pack('<8I', 0xfeedfacf, 0x1000007, 3, kind, 0, 0, 0, 0)
            package.validate_macho(intel, dylib=kind == 6, arch='x86_64')
            with self.assertRaises(ValueError):
                package.validate_macho(intel, dylib=kind == 6, arch='arm64')

    def test_intel_rejects_arm_haswell_and_fat_headers(self):
        for magic, cpu, subtype in ((0xfeedfacf, 0x100000c, 0), (0xfeedfacf, 0x1000007, 8),
                                    (0xbebafeca, 0x1000007, 3)):
            with self.assertRaises(ValueError):
                package.validate_macho(struct.pack('<8I', magic, cpu, subtype, 2, 0, 0, 0, 0), arch='x86_64')

    def test_intel_deployment_minimum(self):
        def binary(*commands, kind=2):
            return struct.pack('<8I', 0xfeedfacf, 0x1000007, 3, kind,
                               len(commands), sum(map(len, commands)), 0, 0)+b''.join(commands)
        def modern(major, minor=0, platform=1):
            return struct.pack('<6I', 0x32, 24, platform, (major << 16) | (minor << 8), 0, 0)
        legacy = struct.pack('<4I', 0x24, 16, (10 << 16) | (15 << 8), 0)
        self.assertEqual(package.validate_intel_deployment(binary(legacy)), (10, 15, 0))
        self.assertEqual(package.validate_intel_deployment(binary(modern(13), kind=6), dylib=True), (13, 0, 0))
        with self.assertRaisesRegex(ValueError, 'requires macOS'):
            package.validate_intel_deployment(binary(modern(26)))
        for broken in (binary(), binary(modern(13, platform=2)), binary(legacy, modern(13)),
                       binary(modern(13))[:-1], binary(struct.pack('<2I', 0x32, 8))):
            with self.subTest(broken=broken), self.assertRaises(ValueError):
                package.validate_intel_deployment(broken)

    def test_reject_incompatible_binaries(self):
        for data in (b'', b'\x7fELF'+bytes(64), b'MZ'+bytes(64),
                     struct.pack('<8I', 0xfeedfacf, 0x1000007, 3, 2, 0, 0, 0, 0),
                     struct.pack('<8I', 0xfeedfacf, 0x100000c, 0, 6, 0, 0, 0, 0)):
            with self.subTest(data=data[:16]), self.assertRaises(ValueError):
                package.validate_macho(data)

    def test_vendor_arch_check_passes_binary_before_architecture_list(self):
        binary = Path('scratch runtime')/'7zz'
        with patch.object(package.subprocess, 'run') as lipo:
            package.verify_vendor_slice(binary, 'x86_64')
        lipo.assert_called_once_with(['lipo', str(binary), '-verify_arch', 'x86_64'], check=True)

    def test_system_libraries(self):
        output = ('app:\n'
                  '\t/usr/lib/libSystem.B.dylib (compatibility version 1.0.0, current version 1.0.0)\n'
                  '\t/System/Library/Frameworks/Metal.framework/Versions/A/Metal (compatibility version 1.0.0)\n')
        self.assertEqual(len(package.validate_dependencies(output)), 2)

    def test_reject_development_libraries(self):
        for name in ('/opt/homebrew/lib/libSDL3.dylib', '@rpath/libSDL3.dylib',
                     '@executable_path/libSDL3.dylib', '/usr/local/lib/libSDL3.dylib'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                package.validate_dependencies('app:\n\t'+name+' (compatibility version 1.0.0)\n')

    def test_bundled_movie_decoder(self):
        self.assertEqual(package.validate_dependencies('app:\n\t@rpath/libavcodec.62.dylib (compatibility version 62.0.0)\n'),
                         ['@rpath/libavcodec.62.dylib'])
        package.validate_macho(struct.pack('<8I', 0xfeedfacf, 0x100000c, 0, 6, 0, 0, 0, 0), dylib=True)


if __name__ == '__main__':
    unittest.main()
