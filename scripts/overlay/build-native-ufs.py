#!/usr/bin/env python3
"""Build the NativeUfs archive (drivers/NativeUfs/NativeUfs.cpp) from the staged tree.

Mirrors how the sheng board wires build/native-ufs/libNativeUfs.a: compile the
driver source with a recorded XNU C++ compile command (the tree's own compile
records carry the exact header/include layout) and archive the object. The
kernel link (build-xnu-4k-baseline.sh, XNU_NATIVE_UFS=1) force-loads it.

NativeUfsBlock derives from IOBlockStorageDevice, which the source kernel does
not carry (it normally lives in the IOStorageFamily kext). Compile the public
Darwin 23 implementation from apple-oss-distributions/IOStorageFamily into the
same archive so the kernel link resolves the vtable and base methods.
"""
import hashlib
import json
from pathlib import Path
import shutil
import struct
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

# SDM845/polaris bring-up adaptation (applied to a local copy, never to the
# pinned submodule): match qcom,sdm845-ufshc, use SDM845 GCC offsets from
# GccUfs.h, use the SDM845 UFS SMMU stream 0x100, and avoid mapping SM8550's
# GCC_UFS_MEM_PHY_GDSCR (0x9e000), which does not exist on SDM845.
sdm845 = ROOT / 'build/native-ufs/sdm845'
if not (sdm845 / 'GccUfs.h').is_file():
    sys.exit('SDM845 GccUfs.h missing under build/native-ufs/sdm845')
sdm845_patches = [
    ('match = text && contains (text, data->getLength (), "qcom,sm8550-ufshc");',
     'match = text && (contains (text, data->getLength (), "qcom,sm8550-ufshc") || contains (text, data->getLength (), "qcom,sdm845-ufshc"));'),
    ('match = text && contains (text, string->getLength (), "qcom,sm8550-ufshc");',
     'match = text && (contains (text, string->getLength (), "qcom,sm8550-ufshc") || contains (text, string->getLength (), "qcom,sdm845-ufshc"));'),
    ('  uintptr_t memPhy = mapPhys (GCC_BASE + 0x9e000, 0x1000, memPhyMap);',
     '  uintptr_t memPhy = 0;  // SDM845 has no GCC_UFS_MEM_PHY_GDSCR'),
    ('  if (!gcc || !memPhy) {', '  if (!gcc) {'),
    ('  uint32_t memGdsc = read32 (memPhy, 0);', '  uint32_t memGdsc = 0;  // SDM845: no second UFS PHY GDSC'),
    ('smmuBypassStream (0x60, gHost.smmuMap, report, gHost.phys, kDmaBytes);',
     'smmuBypassStream (0x100, gHost.smmuMap, report, gHost.phys, kDmaBytes);'),
    ('smmuBypassStream (0x60, smmuMap, smmuReport, phys, 16384);',
     'smmuBypassStream (0x100, smmuMap, smmuReport, phys, 16384);'),
    ('(((smr ^ 0x60U) & 0x7fffU) & ~mask) == 0',
     '(((smr ^ 0x100U) & 0x7fffU) & ~mask) == 0'),
    ('"sid0x60 match=%x smr=%08x s2cr=%08x"',
     '"sid0x100 match=%x smr=%08x s2cr=%08x"'),
]
for before, after in sdm845_patches:
    if before not in text:
        sys.exit(f'NativeUfs.cpp SDM845 patch anchor missing: {before}')
    text = text.replace(before, after)
ufs_src = src_dir / 'NativeUfs.cpp'
ufs_src.write_text(text)

base_src = ROOT / 'build/storage-abi/src/IOBlockStorageDevice.cpp'
if not base_src.is_file():
    sys.exit('IOBlockStorageDevice.cpp missing under build/storage-abi/src')

record = json.loads((ROOT / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json').read_text().strip().rstrip(','))


def compile_cpp(src, obj):
    cmd, i, args = [], 0, record['arguments']
    while i < len(args):
        v = args[i]
        if v == record['file']:
            cmd.append(str(src))
        elif v == '-o':
            cmd += ['-o', str(obj)]
            i += 1
        elif v in ('-MF', '-MJ', '-MT', '-MQ') or v in ('-MD', '-MP'):
            pass
        elif v == '-Xclang' and args[i + 1].startswith('-W'):
            i += 1
        elif not v.startswith('-W'):
            cmd.append(v)
        i += 1
    for include in ('osfmk', 'bsd', 'iokit', 'libkern', 'pexpert', 'security'):
        cmd += ['-I', str(ROOT / '.cache/xnu-work' / include)]
    cmd += ['-I', str(sdm845), '-I', str(storage_include), '-I', str(ROOT / 'drivers/NativeUfs'),
            '-Wno-error=unknown-warning-option', '-Wno-unused-parameter',
            '-Wno-deprecated-declarations', '-Wno-c99-designator',
            '-Wno-reorder-init-list', '-Wno-deprecated-enum-enum-conversion']
    result = subprocess.run(cmd, cwd=record['directory'], capture_output=True, text=True)
    output = (result.stdout or '') + (result.stderr or '')
    if result.returncode:
        errors = [line for line in output.splitlines() if 'error' in line.lower()]
        return result.returncode, output, '\n'.join(errors[:30])
    return 0, output, ''


def strip_mod_init(obj, symbol_name):
    """Same effect as llvm-objcopy --remove-section=__DATA,__mod_init_func
    --globalize-symbol=<symbol_name>, done directly on the MH_OBJECT so it
    works with LLVM 18's llvm-objcopy on Intel macOS."""
    b = bytearray(obj.read_bytes())
    ncmds = struct.unpack_from('<I', b, 16)[0]
    off = 32
    removed = False
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<II', b, off)
        if cmd == 0x19:  # LC_SEGMENT_64
            nsects = struct.unpack_from('<I', b, off + 64)[0]
            for i in range(nsects):
                s = off + 72 + i * 80
                sect = bytes(b[s:s + 16]).rstrip(b'\0')
                seg = bytes(b[s + 16:s + 32]).rstrip(b'\0')
                if sect == b'__mod_init_func' and seg == b'__DATA':
                    struct.pack_into('<Q', b, s + 40, 0)   # size
                    struct.pack_into('<I', b, s + 48, 0)   # offset
                    struct.pack_into('<I', b, s + 56, 0)   # reloff
                    struct.pack_into('<I', b, s + 60, 0)   # nreloc
                    removed = True
        elif cmd == 0x2:  # LC_SYMTAB
            symoff, nsyms, stroff, _ = struct.unpack_from('<4I', b, off + 8)
            for k in range(nsyms):
                e = symoff + k * 16
                n_strx, n_type = struct.unpack_from('<IB', b, e)
                end = b.index(0, stroff + n_strx)
                if bytes(b[stroff + n_strx:end]) == symbol_name.encode():
                    b[e + 4] = n_type | 0x01  # N_EXT
        off += cmdsize
    if not removed:
        sys.exit(f'__DATA,__mod_init_func not found in {obj.name}')
    late = obj.with_name(obj.stem + '.late.o')
    late.write_bytes(bytes(b))
    return late


logs = []
objects = []
for src, name in ((ufs_src, 'NativeUfs.cpp'), (base_src, 'IOBlockStorageDevice.cpp')):
    obj = OUT / (Path(name).stem + '.o')
    rc, output, errors = compile_cpp(src, obj)
    logs.append(f'=== {name} ===\n{output}')
    if rc:
        (OUT / 'compile.log').write_text('\n'.join(logs))
        print(errors or output[-3000:])
        raise SystemExit(f'{name} compile failed rc={rc}; see build/native-ufs/compile.log')
    late = strip_mod_init(obj, '__GLOBAL__sub_I_' + name)
    objects.append(late)
(OUT / 'compile.log').write_text('\n'.join(logs))

archive = OUT / 'libNativeUfs.a'
archive.unlink(missing_ok=True)
subprocess.run(['xcrun', 'ar', 'rcs', str(archive), *map(str, objects)], check=True)
(OUT / 'build-report.json').write_text(json.dumps({
    'source_sha256': hashlib.sha256(ufs_src.read_bytes()).hexdigest(),
    'base_source_sha256': hashlib.sha256(base_src.read_bytes()).hexdigest(),
    'objects': [p.name for p in objects],
    'archive_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(),
    'hardware_tested': False,
}, indent=2) + '\n')
print(f'PASS: NativeUfs archive {archive} ({archive.stat().st_size} bytes)')
