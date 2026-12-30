#!/usr/bin/env python3
"""Build the NativeUfs archive (drivers/NativeUfs/NativeUfs.cpp) from the staged tree.

Mirrors how the sheng board wires build/native-ufs/libNativeUfs.a: compile the
driver source with a recorded XNU C++ compile command (the tree's own compile
records carry the exact header/include layout) and archive the object. The
kernel link (build-xnu-4k-baseline.sh, XNU_NATIVE_UFS=1) force-loads it.
"""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/native-ufs'
OUT.mkdir(parents=True, exist_ok=True)

# IOStorageFamily public headers (IOKit/storage/*.h) are staged by the device
# overlay into build/storage-abi/include; TargetConditionals.h comes from the SDK.
storage_include = ROOT / 'build/storage-abi/include'
if not (storage_include / 'IOKit/storage/IOBlockStorageDevice.h').is_file():
    sys.exit('storage headers missing under build/storage-abi/include')
if not (storage_include / 'TargetConditionals.h').is_file():
    sdk = subprocess.check_output(['xcrun', '--show-sdk-path'], text=True).strip()
    shutil.copyfile(Path(sdk) / 'usr/include/TargetConditionals.h', storage_include / 'TargetConditionals.h')

source = ROOT / 'drivers/NativeUfs/NativeUfs.cpp'
if not source.is_file():
    sys.exit('NativeUfs source missing: drivers/NativeUfs submodule not staged')
# Bring-up build without NATIVE_VERIFIED_BLOCK: the pinned driver defines the
# diagnostic timer helpers only under that macro while read() uses them
# unconditionally. Compile a local copy with those helpers moved out of the #if.
src_dir = OUT / 'src'
src_dir.mkdir(parents=True, exist_ok=True)
text = source.read_text()
_timer = 'static inline uint64_t timerTicks (void) {uint64_t v; __asm__ volatile ("isb\\n\\tmrs %0, cntpct_el0" : "=r" (v)); return v;}\n'
old = ("#if defined(NATIVE_VERIFIED_BLOCK) && NATIVE_VERIFIED_BLOCK\n"
       "volatile uint64_t native_ufs_verified_blocks = 0;\n"
       "// Time spent hashing/verifying and reading from the UFS transport, in generic-timer ticks (diagnostic only).\n"
       "volatile uint64_t native_ufs_verify_ticks = 0, native_ufs_read_ticks = 0;\n"
       + _timer +
       "volatile uint32_t native_ufs_integrity_failures = 0;\n")
new = ("volatile uint64_t native_ufs_read_ticks = 0;\n"
       + _timer +
       "#if defined(NATIVE_VERIFIED_BLOCK) && NATIVE_VERIFIED_BLOCK\n"
       "volatile uint64_t native_ufs_verified_blocks = 0;\n"
       "volatile uint64_t native_ufs_verify_ticks = 0;\n"
       "volatile uint32_t native_ufs_integrity_failures = 0;\n")
if old in text:
    text = text.replace(old, new, 1)
elif new not in text:
    sys.exit('NativeUfs.cpp timer helper block changed upstream')
source = src_dir / 'NativeUfs.cpp'
source.write_text(text)

record = json.loads((ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json').read_text().strip().rstrip(','))
obj = OUT / 'NativeUfs.o'
cmd, i, args = [], 0, record['arguments']
while i < len(args):
    v = args[i]
    if v == record['file']:
        cmd.append(str(source))
    elif v == '-o':
        cmd += ['-o', str(obj)]
        i += 1
    elif v == '-Xclang' and args[i + 1].startswith('-W'):
        i += 1
    elif not v.startswith('-W') and v not in ('-MD', '-MP'):
        cmd.append(v)
    i += 1
    if v in ('-MF', '-MJ'):
        i += 1
for include in ('osfmk', 'bsd', 'iokit', 'libkern', 'pexpert', 'security'):
    cmd += ['-I', str(ROOT / '.cache/xnu-work' / include)]
cmd += ['-I', str(storage_include), '-I', str(ROOT / 'drivers/NativeUfs'),
        '-Wno-error=unknown-warning-option', '-Wno-unused-parameter']
result = subprocess.run(cmd, cwd=record['directory'], capture_output=True, text=True)
output = (result.stdout or '') + (result.stderr or '')
(OUT / 'compile.log').write_text(output)
if result.returncode:
    errors = [line for line in output.splitlines() if 'error' in line.lower()]
    print('\n'.join(errors[:30]))
    raise SystemExit(f'NativeUfs compile failed rc={result.returncode}; see build/native-ufs/compile.log')

archive = OUT / 'libNativeUfs.a'
archive.unlink(missing_ok=True)
subprocess.run(['xcrun', 'ar', 'rcs', str(archive), str(obj)], check=True)
(OUT / 'build-report.json').write_text(json.dumps({
    'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
    'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
    'hardware_tested': False,
}, indent=2) + '\n')
print(f'PASS: NativeUfs archive {archive} ({archive.stat().st_size} bytes)')
