#!/usr/bin/env python3
"""Patches a nx2android checkout for an aarch64 phone. Idempotent; each patch reports ok / already / FAILED (upstream text changed)."""
import ast
import sys
from pathlib import Path

repo = Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
failed = 0


def patch(name, rel, marker, edits):
    global failed
    f = repo / rel
    try: s = f.read_text()
    except OSError as e: print(f'{name}: FAILED (cannot read {rel}: {e})'); failed += 1; return
    if marker in s: print(f'{name}: already'); return
    for old, new in edits:
        if s.count(old) != 1: print(f'{name}: FAILED (upstream changed: {old[:50]!r})'); failed += 1; return
        s = s.replace(old, new)
    f.write_text(s); print(f'{name}: ok')


def optional_patch(name, rel, marker, edits):
    """Apply progress-only instrumentation when its upstream anchors still exist; never block a port over UI telemetry."""
    global failed
    f = repo / rel
    try: source = f.read_text()
    except OSError as e:
        print(f'{name}: skipped (cannot read optional progress target: {e})')
        return
    if marker in source:
        print(f'{name}: already')
        return
    if any(source.count(old) != 1 for old, _ in edits):
        print(f'{name}: skipped (upstream layout changed; optional progress instrumentation)')
        return
    patch(name, rel, marker, edits)


# 1. Android arm64 host compiler support. Handle current and pinned upstream layouts.
_build = repo / 'nxnative/dm/android/build.py'
_build_source = _build.read_text() if _build.is_file() else ''
if 'NX2A_ARM_HOST' in _build_source:
    # Repair trees patched by the previous app payload, which emitted an invalid
    # chained assignment in the C++ compiler conditional.
    _broken_cxx = "else CXX = str(bin_ /"
    if _broken_cxx in _build_source:
        _build_source = _build_source.replace(_broken_cxx, "else str(bin_ /", 1)
        _build.write_text(_build_source)
        print('arm host build: repaired previous C++ assignment')
    else:
        print('arm host build: already')
else:
    _new_import = "import argparse, concurrent.futures as cf, os, platform, re, subprocess, sys"
    _new_out = "out = Path(a.out) if a.out else DM / 'android/out' / (a.game + ('-release' if a.release else ''))"
    _new_glslc = "GLSLC = Path(a.ndk) / 'shader-tools' / host_dir('shader-tools', 'glslc') / ('glslc.exe' if os.name == 'nt' else 'glslc')"
    _new_strip = "subprocess.run([str(bin_ / ('llvm-strip.exe' if os.name == 'nt' else 'llvm-strip')), '--strip-unneeded', str(out / 'libdmhost.so')], check=True)"
    _new_cxx = "CXX = str(bin_ / ('clang++.exe' if os.name == 'nt' else 'clang++'))"
    _old_host = "host = 'windows-x86_64' if os.name == 'nt' else 'linux-x86_64' if sys.platform.startswith('linux') else 'darwin-x86_64'\nbin_ = Path(a.ndk) / 'toolchains/llvm/prebuilt' / host / 'bin'\nCC = str(bin_ / ('clang.exe' if os.name == 'nt' else 'clang'))\n"
    if all(_build_source.count(x) == 1 for x in (_new_import, _new_out, _new_glslc, _new_strip, _new_cxx)):
        _build_source = _build_source.replace(_new_import, _new_import + "\nimport shutil as _sh, stat as _st0", 1)
        _setup = _new_out + """
NX2A_ARM_HOST = sys.platform.startswith('linux') and platform.machine().lower() in ('aarch64', 'arm64')
if NX2A_ARM_HOST:
    _sysroot = next(Path(a.ndk).glob('toolchains/llvm/prebuilt/*/sysroot'), None)
    _ndkres = next(iter(sorted(Path(a.ndk).glob('toolchains/llvm/prebuilt/*/lib/clang/*'))), None)
    _sys_clang, _sys_clangxx = _sh.which('clang'), _sh.which('clang++')
    if not (_sysroot and _ndkres and _sys_clang and _sys_clangxx):
        sys.exit('aarch64 host: install clang and lld; the NDK sysroot is also required')
    _sysres = Path(subprocess.check_output([_sys_clang, '-print-resource-dir'], text=True).strip())
    _rd = out / 'resdir'; _rd.mkdir(parents=True, exist_ok=True)
    for _n, _t in (('include', _sysres / 'include'), ('lib', _ndkres / 'lib')):
        _l = _rd / _n
        if _l.is_symlink() or _l.exists():
            if _l.is_dir() and not _l.is_symlink():
                import shutil as _shutil
                _shutil.rmtree(_l)
            else:
                _l.unlink()
        _l.symlink_to(_t)
    _wrap = out / 'cc-arm'
    _wrap.write_text(f'#!/bin/sh\\nexec {_sys_clang} --sysroot={_sysroot} -resource-dir={_rd} -rtlib=compiler-rt "$@"\\n')
    _wrap.chmod(_wrap.stat().st_mode | _st0.S_IXUSR)
    _cxxwrap = out / 'cxx-arm'
    _cxxwrap.write_text(f'#!/bin/sh\\nexec {_sys_clangxx} --sysroot={_sysroot} -resource-dir={_rd} -rtlib=compiler-rt "$@"\\n')
    _cxxwrap.chmod(_cxxwrap.stat().st_mode | _st0.S_IXUSR)
    CC = str(_wrap)"""
        _build_source = _build_source.replace(_new_out, _setup, 1)
        _build_source = _build_source.replace(_new_glslc, _new_glslc + "\nif NX2A_ARM_HOST: GLSLC = Path(_sh.which('glslc') or sys.exit('aarch64 host: install glslc'))", 1)
        _build_source = _build_source.replace(_new_strip, "subprocess.run([str(_sh.which('llvm-strip') or _sh.which('llvm-strip-18') or 'strip') if NX2A_ARM_HOST else str(bin_ / ('llvm-strip.exe' if os.name == 'nt' else 'llvm-strip')), '--strip-unneeded', str(out / 'libdmhost.so')], check=False)  # NX2A_STRIPOPT", 1)
        _build_source = _build_source.replace(_new_cxx, "CXX = str(_cxxwrap) if NX2A_ARM_HOST else " + _new_cxx.split(" = ", 1)[1], 1)
        _build.write_text(_build_source)
        print('arm host build: ok')
        print('arm host c++: patched (adrenotools C++ compiler)')
    elif _build_source.count(_old_host) == 1:
        _old_glslc = "GLSLC = Path(a.ndk) / 'shader-tools' / host / ('glslc.exe' if os.name == 'nt' else 'glslc')\n"
        _old_strip = "subprocess.run([str(bin_ / ('llvm-strip.exe' if os.name == 'nt' else 'llvm-strip')), '--strip-unneeded', str(out / 'libdmhost.so')], check=True)"
        if _build_source.count(_old_glslc) == 1 and _build_source.count(_old_strip) == 1:
            _legacy = """import platform as _pf, shutil as _sh, stat as _st0
NX2A_ARM_HOST = sys.platform.startswith('linux') and _pf.machine().lower() in ('aarch64', 'arm64')
host = 'windows-x86_64' if os.name == 'nt' else 'linux-x86_64' if sys.platform.startswith('linux') else 'darwin-x86_64'
bin_ = Path(a.ndk) / 'toolchains/llvm/prebuilt' / host / 'bin'
CC = str(bin_ / ('clang.exe' if os.name == 'nt' else 'clang'))
if NX2A_ARM_HOST:
    _sysroot = next(Path(a.ndk).glob('toolchains/llvm/prebuilt/*/sysroot'), None)
    _ndkres = next(iter(sorted(Path(a.ndk).glob('toolchains/llvm/prebuilt/*/lib/clang/*'))), None)
    _sys_clang = _sh.which('clang')
    if not (_sysroot and _ndkres and _sys_clang): sys.exit('aarch64 host: need the NDK sysroot and system clang')
    _sysres = Path(subprocess.check_output([_sys_clang, '-print-resource-dir'], text=True).strip())
    _wd = Path(a.out if a.out else DM / 'android/out'); _wd.mkdir(parents=True, exist_ok=True)
    _rd = _wd / 'resdir'; _rd.mkdir(exist_ok=True)
    for _n, _t in (('include', _sysres / 'include'), ('lib', _ndkres / 'lib')):
        _l = _rd / _n
        if _l.is_symlink() or _l.exists(): _l.unlink()
        _l.symlink_to(_t)
    _wrap = _wd / 'cc-arm'
    _wrap.write_text(f'#!/bin/sh\\nexec {_sys_clang} --sysroot={_sysroot} -resource-dir={_rd} -rtlib=compiler-rt "$@"\\n')
    _wrap.chmod(_wrap.stat().st_mode | _st0.S_IXUSR)
    CC = str(_wrap)
"""
            _build_source = _build_source.replace(_old_host, _legacy, 1)
            _build_source = _build_source.replace(_old_glslc, _old_glslc + "if NX2A_ARM_HOST: GLSLC = Path(_sh.which('glslc') or sys.exit('aarch64 host: install glslc'))\n", 1)
            _build_source = _build_source.replace(_old_strip, "subprocess.run([str(_sh.which('llvm-strip') or _sh.which('llvm-strip-18') or 'strip') if NX2A_ARM_HOST else str(bin_ / ('llvm-strip.exe' if os.name == 'nt' else 'llvm-strip')), '--strip-unneeded', str(out / 'libdmhost.so')], check=False)  # NX2A_STRIPOPT", 1)
            _build.write_text(_build_source)
            print('arm host build: ok (legacy upstream)')
            print('arm host c++: not needed')
        else:
            print('arm host build: FAILED (legacy host-tool anchors changed)'); failed += 1
    else:
        print('arm host build: FAILED (unsupported upstream host-tool layout)'); failed += 1

# 2. every port gets the package unknownnone.nx2android.<game name> unless --package is given
patch('package names', 'porter/pipeline.py', "'unknownnone.nx2android.'", [
('self.package = o.package or ap.package',
 "self.package = o.package or 'unknownnone.nx2android.' + (re.sub(r'^[^a-z]+|[^a-z0-9]', '', ap.name.lower()) or 'game')"),
])

# 2b. revert the broken nx_extract cache optimization (NX2A_NXCACHE used an undefined product_cache)
_pip = repo / 'porter/pipeline.py'
if _pip.is_file():
    _ps = _pip.read_text()
    if 'NX2A_NXCACHE' in _ps:
        _a = _ps.find('def build_nx_extract_cached(')
        _b = _ps.find('\n\nPY = sys.executable', _a) if _a >= 0 else -1
        _call = "nx = build_nx_extract_cached(self.tools['dotnet'], self.work, self.logs, self.env)  # NX2A_NXCACHE"
        if _a >= 0 and _b >= 0 and _call in _ps:
            _ps = _ps[:_a] + _ps[_b + 2:]
            _ps = _ps.replace(_call, "nx = nsp.build_nx_extract(NXNATIVE, self.work, self.logs, self.env)", 1)
            _pip.write_text(_ps)
            print('nx_extract cache: reverted')
        else:
            print('nx_extract cache: FAILED (patched block did not match)')
            failed += 1
    else:
        print('nx_extract cache: not present')

# 3. prebuilt .NET tools (CI-built, a runtime that starts under proot): used when the app has installed and tested them (NX2A_PREBUILT)
patch('prebuilt extractor', 'nxnative/scripts/build_ipa_from_nsp.py', 'NX2A_PREBUILT', [
("""    nx = work / 'tools/nx_extract' / exe
""", """    nx = work / 'tools/nx_extract' / exe
    if os.environ.get('NX2A_PREBUILT') and (Path(os.environ['NX2A_PREBUILT']) / 'nx_extract' / 'nx_extract').is_file():   # NX2A_PREBUILT: the app's prebuilt tools
        rmtree(nx.parent); shutil.copytree(Path(os.environ['NX2A_PREBUILT']) / 'nx_extract', nx.parent); return nx
"""),
])
# The translator builder is top-level in current upstream and nested in the known-good pin.
_pip = repo / 'porter/pipeline.py'
if _pip.is_file():
    _ps = _pip.read_text()
    _marker = 'NX2A_PREBUILT_TRANSLATOR'
    _anchors = ["    src = DM / 'gfx/tools/dmsh_xlate'; ryu = DM / 'third_party/ryujinx'",
                "        src = DM / 'gfx/tools/dmsh_xlate'; ryu = DM / 'third_party/ryujinx'"]
    _anchor = next((x for x in _anchors if _ps.count(x) == 1), None)
    if _marker in _ps:
        print('prebuilt translator: already')
    elif _anchor:
        _indent = _anchor[:len(_anchor) - len(_anchor.lstrip())]
        _insert = _anchor + f"""
{_indent}_prebuilt = os.environ.get('NX2A_PREBUILT')
{_indent}_prebuilt_exe = Path(_prebuilt) / 'dmsh_xlate' / 'dmsh_xlate' if _prebuilt else None
{_indent}_prebuilt_dll = Path(_prebuilt) / 'dmsh_xlate' / 'dmsh_xlate.dll' if _prebuilt else None
{_indent}if _prebuilt_exe and _prebuilt_exe.is_file() and _prebuilt_dll and _prebuilt_dll.is_file(): return _prebuilt_dll, 'prebuilt'  # NX2A_PREBUILT_TRANSLATOR
"""
        _ps = _ps.replace(_anchor, _insert, 1)
        _pip.write_text(_ps)
        print('prebuilt translator: ok')
    else:
        print('prebuilt translator: FAILED (translator builder layout changed)'); failed += 1
else:
    print('prebuilt translator: FAILED (porter/pipeline.py missing)'); failed += 1

patch('prebuilt dotnet check', 'porter/toolchain.py', 'NX2A_PREBUILT', [
("""    cfg = cfg if cfg is not None else config.load()
    if cfg.get('dotnet') and Path(cfg['dotnet']).is_file(): return Path(cfg['dotnet'])
""", """    cfg = cfg if cfg is not None else config.load()
    if os.environ.get('NX2A_PREBUILT_DOTNET') and Path(os.environ['NX2A_PREBUILT_DOTNET']).is_file(): return Path(os.environ['NX2A_PREBUILT_DOTNET'])   # NX2A_PREBUILT
    if cfg.get('dotnet') and Path(cfg['dotnet']).is_file(): return Path(cfg['dotnet'])
"""),
("""def dotnet_sdks(dotnet):   # {'10.0.402': '/usr/local/share/dotnet/sdk', ...}
""", """def dotnet_sdks(dotnet):   # {'10.0.402': '/usr/local/share/dotnet/sdk', ...}
    if os.environ.get('NX2A_PREBUILT_DOTNET') and str(dotnet) == os.environ['NX2A_PREBUILT_DOTNET']: return {'10.0.0': '/nx2a-prebuilt/sdk'}   # stands in for the SDK: the tools are prebuilt
"""),
])

# 5. Runtime GLSLC capture was implemented for an older pipeline layout. Newer upstream
# revisions use a different capture flow, so do not fail installation just because that
# legacy insertion point no longer exists. Unsupported games still receive upstream's
# explicit graphics/capture diagnostic instead of a partially installed porter.
_glslc_pipeline = (repo / 'porter/pipeline.py').read_text() if (repo / 'porter/pipeline.py').is_file() else ''
if "for k in ('glslc_capture', 'ue_legacy') +" in _glslc_pipeline:
    print('device glslc capture: legacy pipeline detected; custom device capture patch needs updating')
    failed += 1
else:
    print('device glslc capture: legacy patch not applicable to this upstream revision')


# 5b. the null graphics backend does not link as a program: gl_android.c (always compiled) calls two Vulkan present functions that only the Vulkan backend defines
patch('null graphics link', 'nxnative/dm/android/gfx_null.c', 'NX2A_NULLSTUB', [
("""int mtl_has_window(void) { return 0; }
""", """int mtl_has_window(void) { return 0; }
// NX2A_NULLSTUB: gl_android.c's EGL present path names these; a null-graphics program never presents
void *vk_image_from_ahb(void *ahb, uint32_t w, uint32_t h) { (void)ahb; (void)w; (void)h; return 0; }
uint64_t vk_present_vkimg(void *im, double period) { (void)im; (void)period; return 0; }
"""),
])

# 5c. a LINKDATA DATA1.bin with no bytes (Three Houses: one of the DLC / patch folders) made the split's mmap fail ("cannot mmap an empty file") and stopped the whole port: skip it, say which
patch('empty linkdata', 'nxnative/dm/gfx/tools/shader_split.py', 'NX2A_EMPTYDATA', [
("""    if os.path.basename(path) != 'DATA1.bin' or not os.path.exists(idx): return None
""", """    if os.path.basename(path) != 'DATA1.bin' or not os.path.exists(idx): return None
    if os.path.getsize(path) == 0:   # NX2A_EMPTYDATA
        print(f'shader split: {rel} is empty (a LINKDATA archive without data): skipped', file=sys.stderr); return None
"""),
])

# 5d. the survey's instruction census is a report-only step (it feeds survey.md, not the provisional profile) that disassembles every module with Python capstone: minutes to an hour on a phone for a big game
patch('survey census skipped', 'nxnative/scripts/build_ipa_from_nsp.py', 'NX2A_CENSUS', [
("""        run([py, repo / 'dm/tools/insn_census.py', m], logs / f'census_{m.name}.log', env=env)
""", """        (logs / f'census_{m.name}.log').write_text('skipped by the nx2android app: a slow, report-only step (NX2A_CENSUS)\\n')   # NX2A_CENSUS
"""),
])

# 5e. stripping the host library only makes it smaller: the Ubuntu strip could not read the library's architecture for Rune Factory (the build then stopped), so a failed strip is no longer an error
patch('strip optional', 'nxnative/dm/android/build.py', 'NX2A_STRIPOPT', [
("""if NX2A_ARM_HOST else str(bin_ / ('llvm-strip.exe' if os.name == 'nt' else 'llvm-strip')), '--strip-unneeded', str(out / 'libdmhost.so')], check=True)""",
 """if NX2A_ARM_HOST else str(bin_ / ('llvm-strip.exe' if os.name == 'nt' else 'llvm-strip')), '--strip-unneeded', str(out / 'libdmhost.so')], check=False)  # NX2A_STRIPOPT"""),
])

# 5f. this app's own Android keys for an experimental port (profiles/<title id>.android.tsv: env rows and the like), added once to the android.tsv the porter writes; a game upstream has an android.tsv for never gets them
patch('profile overlays', 'porter/pipeline.py', 'NX2A_OVERLAY', [
("""        self.use_profile_dir(pdir, first=True)
        g = game.load(tid)
        return g, android_profile.AndroidProfile(g)""", """        _nm = next((l.split('\\t', 1)[1].strip() for l in (d / 'game.tsv').read_text(encoding='utf-8').splitlines() if l.startswith('name\\t')), '') if (d / 'game.tsv').is_file() else ''
        for _ov in (Path('@@DIR@@') / f'{tid.upper()}.android.tsv', Path('@@DIR@@') / (''.join(c for c in _nm.lower() if c.isalnum()) + '.android.tsv')):   # NX2A_OVERLAY: by title id, or by game name (letters and digits only, lower case)
            if _ov.is_file() and '# nx2android overlay ' + _ov.name not in (d / 'android.tsv').read_text(encoding='utf-8'):
                with open(d / 'android.tsv', 'a', encoding='utf-8') as _f: _f.write('\\n# nx2android overlay ' + _ov.name + '\\n' + _ov.read_text(encoding='utf-8'))
        self.use_profile_dir(pdir, first=True)
        g = game.load(tid)
        return g, android_profile.AndroidProfile(g)""".replace('@@DIR@@', str(Path(__file__).resolve().parent / 'profiles'))),
])

# 6. when the on-device host fails, keep its whole output (the grep for two words left nothing to read for exit 139)
# Preserve the complete device-host log on both upstream command layouts.
_log_pipe = repo / 'porter/pipeline.py'
if _log_pipe.is_file():
    _lp = _log_pipe.read_text()
    _log_marker = "tail -n 30 job.log'"
    _log_old = "f'grep -a -e DM_OODLE_JOB -e RED job.log | tail -5'"
    _log_new = "f'> job.log 2>&1; echo \"exit $?\"; grep -a -e DM_OODLE_JOB -e RED -e FATAL -e CRASH job.log | tail -8'"
    _log_newer = "f'> job.log 2>&1; echo \"exit $?\"; tail -n 30 job.log'"
    if _log_marker in _lp:
        print('device host log: already')
    elif _lp.count(_log_new) == 1:
        _lp = _lp.replace(_log_new, _log_newer, 1); _log_pipe.write_text(_lp)
        print('device host log: ok')
    elif _lp.count(_log_old) == 1:
        _lp = _lp.replace(_log_old, "f'tail -n 30 job.log'", 1); _log_pipe.write_text(_lp)
        print('device host log: ok')
    else:
        print('device host log: skipped (upstream logging layout changed)')
else:
    print('device host log: skipped (pipeline.py missing)')


# 5g. the host cuts a big memory pool into fixed 256 MB chunks and a buffer that crosses a chunk's end gets no GPU buffer (Three Houses' field model of the lead): the chunk size can be set per game (DM_VK_ZC_CHUNK_MB, a multiple of 64; 256 = upstream's)
patch('zero-copy chunk size', 'nxnative/dm/android/gfx_vk_core.c', 'NX2A_ZCCHUNK', [
("""#define ZC_CHUNK 0x10000000ull
""", """static uint64_t zc_chunk_sz(void) {   // NX2A_ZCCHUNK
    static uint64_t c; if (c) return c;
    const char *e = getenv("DM_VK_ZC_CHUNK_MB"); long m = e ? atol(e) : 0;
    c = m >= 64 && m <= 512 && !(m & 63) ? (uint64_t)m << 20 : 0x10000000ull; return c;
}
#define ZC_CHUNK zc_chunk_sz()
"""),
])

# 5h. a buffer-to-buffer copy whose destination (or source) crosses the end of a zero-copy chunk found no buffer and was dropped ("buffer copy outside the memory pools"): in Three Houses
# that copy is the lead's field model's vertex data, so the model drew garbage. Any chunk size has the same problem (the game packs its buffers back to back), so the copy is split at the chunk ends
patch('copy across chunks', 'nxnative/dm/android/gfx_vk_core.c', 'NX2A_COPYSPLIT', [
("""void mtl_sub_copy(uint64_t src, uint64_t dst, uint64_t n) {
""", """static void mtl_sub_copy_one(uint64_t src, uint64_t dst, uint64_t n) {
"""),
("""void mtl_sub_fill(uint64_t dst, uint64_t n, uint32_t value) {
""", """void mtl_sub_copy(uint64_t src, uint64_t dst, uint64_t n) {   // NX2A_COPYSPLIT: in pieces that each lie in one chunk of the source's pool and of the destination's
    for (uint64_t done = 0; done < n;) {
        uint64_t s = src + done, d = dst + done, m = n - done;
        vkpool_t *ps = vk_pool_of(s, 1), *pd = vk_pool_of(d, 1);
        if (ps && s + m > ps->hi) m = ps->hi - s;
        if (pd && d + m > pd->hi) m = pd->hi - d;
        mtl_sub_copy_one(s, d, m); done += m;
    }
}
void mtl_sub_fill(uint64_t dst, uint64_t n, uint32_t value) {
"""),
])

# 5i. upstream's new shader export (#212) turned every shader whose translator run wrote its SPIR-V but no reflection file into a failure and left it out of the bundle: on Three Houses 323 of 1,380
# (the lead's field model among the draws that then vanish). Until #212 such a shader was kept with an empty reflection, as every earlier port of the game did, and the game ran. Kept that way again,
# and the translator's first error lines go to the log (what throws, for a fifth of the game's shaders, is not known yet)
if (repo / 'nxnative/dm/android/tools/shader_products.py').is_file(): patch('shader without reflection', 'nxnative/dm/android/tools/shader_products.py', 'NX2A_NOREFL', [
("""    if not reflection.is_file(): raise ValueError(f'{key}: translator omitted reflection')
""", """    if not reflection.is_file(): return data, {'_missing': True, 'key': key, 'cbufs': [], 'sbufs': [], 'textures': [], 'images': []}   # NX2A_NOREFL: the SPIR-V is kept, with an empty reflection
"""),
("""def validate_bindings(bindings, resource):
""", """def validate_bindings(bindings, resource):
    if resource.get('_missing'): return   # NX2A_NOREFL
"""),
])
# why a shader gets no reflection (the translator wrote its SPIR-V and then threw): its exception types and messages, and which stages are hit, go to the port log (both porter versions)
_newer = (repo / 'nxnative/dm/android/tools/shader_products.py').is_file()   # upstream's export with products (#212) reports the translator's errors differently
if not _newer: patch('shader translator errors in the log', 'nxnative/dm/android/tools/shader_vk.py', 'NX2A_XLERR', [
("""    entries, fails = [], collections.Counter()
""", """    entries, fails = [], collections.Counter(); nores = []   # NX2A_XLERR
"""),
("""        spv = open(spv_p, 'rb').read(); res = json.load(open(res_p)) if os.path.exists(res_p) else {}
""", """        spv = open(spv_p, 'rb').read(); res = json.load(open(res_p)) if os.path.exists(res_p) else {}
        if not os.path.exists(res_p): nores.append(k)
"""),
("""    for e, n in errs.most_common(8): print(f'  translator: {n:5d}  {e}')
""", """    for e, n in errs.most_common(8): print(f'  translator: {n:5d}  {e}')
    reasons = collections.Counter()
    for e, n in errs.items(): reasons[re.sub(r'^\\[RED\\] [0-9a-fA-F]+: ', '', e)] += n
    for e, n in reasons.most_common(6): print(f'[RED] translator: {n} x {e}', flush=True)
    if nores: print(f'[RED] translator: {len(nores)} shaders without reflection, by stage {dict(collections.Counter(stages[k] for k in nores))}, e.g. {" ".join(nores[:3])}', flush=True)
"""),
])
if _newer: patch('shader translator errors in the log (newer)', 'porter/pipeline.py', 'NX2A_XLERR3', [
("""            elif s.startswith('[RED] '): say(s)
""", """            elif s.startswith('  translator:'): say(s.strip()[:300])   # NX2A_XLERR3
            elif s.startswith('[RED] '): say(s)
"""),
])
if not _newer: patch('shader translator lines in the log', 'porter/pipeline.py', 'NX2A_XLERR2', [
("""        def line(s):
            if m := re.match(r'translating (\\d+) shaders', s): PROG.set(step=f'translating {int(m.group(1)):,} shaders')
""", """        def line(s):
            if m := re.match(r'translating (\\d+) shaders', s): PROG.set(step=f'translating {int(m.group(1)):,} shaders')
            elif s.startswith('[RED] translator:'): say(s)   # NX2A_XLERR2
"""),
])

# 5j. clang / lld crash now and then inside the phone's Ubuntu (ld.lld "Segmentation fault" in realloc while linking the adrenotools libraries, Three Houses): the same command is run again, up to three times
# Retry only transient native compiler/linker crashes; both upstream import layouts.
_retry_build = repo / 'nxnative/dm/android/build.py'
if _retry_build.is_file():
    _rs = _retry_build.read_text()
    if 'NX2A_RETRY' in _rs:
        print('retry crashed tools: already')
    else:
        _imports = ["import argparse, concurrent.futures as cf, os, platform, re, subprocess, sys",
                    "import argparse, concurrent.futures as cf, os, re, subprocess, sys"]
        _line = next((x for x in _imports if _rs.count(x) == 1), None)
        if _line:
            _retry = """
_real_run = subprocess.run   # NX2A_RETRY
def _retry_run(*a, **k):
    for _ in range(3):
        r = _real_run(*a, **k)
        err = getattr(r, 'stderr', None) or ''
        if r.returncode and (r.returncode < 0 or 'Segmentation fault' in err or 'PLEASE submit a bug report' in err):
            print('a build tool crashed: running it again', file=sys.stderr)
            continue
        break
    return r
subprocess.run = _retry_run
"""
            _rs = _rs.replace(_line, _line + _retry, 1)
            _retry_build.write_text(_rs)
            print('retry crashed tools: ok')
        else:
            print('retry crashed tools: FAILED (build.py import layout changed)'); failed += 1
else:
    print('retry crashed tools: FAILED (build.py missing)'); failed += 1

# 2c. Android shared-storage cleanup
# Android's shared-storage FUSE layer can report ENOTEMPTY while rmtree is
# removing a populated RomFS tree. Retry the partially completed removal; each
# pass removes more entries and avoids aborting after the APK has already built.
patch('shared-storage data cleanup', 'porter/datapack.py', 'NX2A_RMTREE', [
("if dst.exists(): shutil.rmtree(dst)", """if dst.exists():   # NX2A_RMTREE
        import errno as _nx2a_errno, time as _nx2a_time
        for _nx2a_try in range(12):
            try:
                shutil.rmtree(dst)
                break
            except OSError as _nx2a_err:
                if _nx2a_err.errno not in (_nx2a_errno.ENOTEMPTY, _nx2a_errno.EBUSY, _nx2a_errno.EACCES):
                    raise
                if _nx2a_try == 11:
                    raise
                _nx2a_time.sleep(0.25 * (_nx2a_try + 1))"""),
])


# 5k. stream real file-scan progress during shader splitting (the upstream scanner normally prints only after every file has finished)
optional_patch('shader scan progress', 'nxnative/dm/gfx/tools/shader_split.py', 'NX2A_PROGRESS_SCAN', [
("""import collections, concurrent.futures as cf, hashlib, json, os, re, struct, subprocess, sys
""", """import collections, concurrent.futures as cf, hashlib, json, os, re, struct, subprocess, sys, time
"""),
("""    with cf.ProcessPoolExecutor(J, initializer=_pool_init, initargs=(common, {}, zdicts)) as ex:
        results += list(ex.map(scan_file, big)) + list(ex.map(scan_file, files, chunksize=16))
""", """    with cf.ProcessPoolExecutor(J, initializer=_pool_init, initargs=(common, {}, zdicts)) as ex:
        # Keep completion order separate from result order: duplicate shader keys must retain the same first-source choice as upstream.
        jobs = big + files
        total, done, last = len(jobs), 0, time.monotonic()
        completed = {}
        pending = {ex.submit(scan_file, job): i for i, job in enumerate(jobs)}
        print(f'NX2A_PROGRESS 0 {total}', flush=True)
        while pending:
            ready, _ = cf.wait(pending, timeout=1.0, return_when=cf.FIRST_COMPLETED)
            for future in ready:
                index = pending.pop(future)
                completed[index] = future.result()
                done += 1
            now = time.monotonic()
            if ready or now - last >= 1.0:
                print(f'NX2A_PROGRESS {done} {total}', flush=True)
                last = now
        results += [completed[i] for i in range(total)]
"""),
])

# 5l. turn shader scanner progress lines into live build progress events in the app
optional_patch('shader scan progress events', 'nxnative/scripts/build_ipa_from_nsp.py', 'NX2A_PROGRESS_PIPELINE', [
("""    run([py, repo / 'dm/gfx/tools/shader_split.py', ','.join(map(str, roms)), ','.join(map(str, mains)), tmp / 'pkg'] + [tmp / 'tables' / n for n in names], logs / 'shader_split.log', env=env)
""", """    def _shader_scan_line(line):
        if line.startswith('NX2A_PROGRESS '):
            try:
                done, total = (int(x) for x in line.split()[1:3])
                PROG.set(done=done, total=total, unit='files')
            except (ValueError, TypeError):
                pass
    run([py, repo / 'dm/gfx/tools/shader_split.py', ','.join(map(str, roms)), ','.join(map(str, mains)), tmp / 'pkg'] + [tmp / 'tables' / n for n in names], logs / 'shader_split.log', env=env, on_line=_shader_scan_line)
"""),
])


# 5m. report real file-count progress while the data pack is assembled. The old callback only changed the step label,
# so the final data-pack stage had no measurable fraction and the UI could only spin.
optional_patch('data pack file progress', 'porter/datapack.py', 'NX2A_PACK_PROGRESS', [
("""from porter.upstream import settings_registry
""", """from porter.upstream import settings_registry, PROG
"""),
("""def link_tree(src, dst):   # (files, bytes)
""", """def link_tree(src, dst, on_file=None):   # (files, bytes); NX2A_PACK_PROGRESS
"""),
("""            link_or_copy(s, dst / s.relative_to(src)); n += 1; b += s.stat().st_size
""", """            link_or_copy(s, dst / s.relative_to(src)); n += 1; b += s.stat().st_size
            if on_file: on_file()
"""),
("""    n = b = 0
    for what, src, sub in (('the rewritten modules', patched, 'mods'), ('the RomFS', romfs, 'RomFS'), ('the DLC', aoc, 'aoc'), ('the system data', sysdata, 'sysdata'),
                           *((f'mod {i + 1}\\'s RomFS files', m, f'{ROMFS_MODS}/{i}') for i, m in enumerate(romfs_mods))):
""", """    n = b = 0
    parts = (('the rewritten modules', patched, 'mods'), ('the RomFS', romfs, 'RomFS'), ('the DLC', aoc, 'aoc'), ('the system data', sysdata, 'sysdata'),
             *((f'mod {i + 1}\\'s RomFS files', m, f'{ROMFS_MODS}/{i}') for i, m in enumerate(romfs_mods)))
    sets = {**profile.settings, **(settings or {})}
    total = sum(1 for _, src, _ in parts if src for p in src.rglob('*') if p.is_file())
    total += int(bool(shaders)) + len(files or {}) + 1 + int(bool(sets)) + 1
    done = 0
    def _nx2a_tick(what):
        nonlocal done
        done += 1
        if progress: progress(what)
        PROG.set(done=done, total=total, unit='files')
    for what, src, sub in parts:
"""),
("""        if progress: progress(what)
        dn, db = link_tree(src, tmp / sub); n += dn; b += db
""", """        if progress: progress(what)
        dn, db = link_tree(src, tmp / sub, lambda: _nx2a_tick(what)); n += dn; b += db
"""),
("""    if shaders: link_or_copy(shaders, tmp / 'shaders.dmsv'); n += 1; b += shaders.stat().st_size   # none for an OpenGL ES game
    for name, src in (files or {}).items(): shutil.copyfile(src, tmp / name); n += 1; b += Path(src).stat().st_size
""", """    if shaders:
        link_or_copy(shaders, tmp / 'shaders.dmsv'); n += 1; b += shaders.stat().st_size
        _nx2a_tick('Vulkan shaders')
    for name, src in (files or {}).items():
        shutil.copyfile(src, tmp / name); n += 1; b += Path(src).stat().st_size
        _nx2a_tick('extra files')
"""),
("""    (tmp / 'env.txt').write_text('\\n'.join(rows) + '\\n', encoding='utf-8', newline='\\n')
    if sets := {**profile.settings, **(settings or {})}: (tmp / 'settings.txt').write_text(''.join(f'{k}={v}\\n' for k, v in sets.items()), encoding='utf-8', newline='\\n')
""", """    (tmp / 'env.txt').write_text('\\n'.join(rows) + '\\n', encoding='utf-8', newline='\\n')
    _nx2a_tick('environment settings')
    if sets:
        (tmp / 'settings.txt').write_text(''.join(f'{k}={v}\\n' for k, v in sets.items()), encoding='utf-8', newline='\\n')
        _nx2a_tick('settings')
"""),
("""    (tmp / MANIFEST).write_text(json.dumps(man, indent=2), encoding='utf-8')
""", """    (tmp / MANIFEST).write_text(json.dumps(man, indent=2), encoding='utf-8')
    _nx2a_tick('data-pack manifest')
"""),
])


# The pinned porter has an older, smaller data-pack layout. Keep the same telemetry
# without changing its one-argument progress callback or its data-pack contents.
optional_patch('data pack file progress (pinned)', 'porter/datapack.py', 'NX2A_PACK_PROGRESS', [
("""def link_tree(src, dst):   # (files, bytes)
""", """def link_tree(src, dst, on_file=None):   # (files, bytes); NX2A_PACK_PROGRESS
"""),
("""            link_or_copy(s, dst / s.relative_to(src)); n += 1; b += s.stat().st_size
""", """            link_or_copy(s, dst / s.relative_to(src)); n += 1; b += s.stat().st_size
            if on_file: on_file()
"""),
("""    n = b = 0
    for what, src, sub in (('the rewritten modules', patched, 'mods'), ('the RomFS', romfs, 'RomFS'), ('the DLC', aoc, 'aoc')):
        if not src: continue
        if progress: progress(what)
        dn, db = link_tree(src, tmp / sub); n += dn; b += db
    link_or_copy(shaders, tmp / 'shaders.dmsv'); n += 1; b += shaders.stat().st_size
    for name, src in (files or {}).items(): shutil.copyfile(src, tmp / name); n += 1; b += Path(src).stat().st_size
""", """    n = b = 0
    parts = (('the rewritten modules', patched, 'mods'), ('the RomFS', romfs, 'RomFS'), ('the DLC', aoc, 'aoc'))
    sets = {**profile.settings, **(settings or {})}
    total = sum(1 for _, src, _ in parts if src for p in src.rglob('*') if p.is_file())
    total += 1 + len(files or {}) + 1 + int(bool(sets)) + 1
    done = 0
    def _nx2a_tick(what):
        nonlocal done
        done += 1
        if progress: progress(what)
        from porter.upstream import PROG
        PROG.set(done=done, total=total, unit='files')
    for what, src, sub in parts:
        if not src: continue
        if progress: progress(what)
        dn, db = link_tree(src, tmp / sub, lambda: _nx2a_tick(what)); n += dn; b += db
    link_or_copy(shaders, tmp / 'shaders.dmsv'); n += 1; b += shaders.stat().st_size
    _nx2a_tick('Vulkan shaders')
    for name, src in (files or {}).items():
        shutil.copyfile(src, tmp / name); n += 1; b += Path(src).stat().st_size
        _nx2a_tick('extra files')
"""),
("""    (tmp / 'env.txt').write_text('\\n'.join(rows) + '\\n', encoding='utf-8', newline='\\n')
    if sets := {**profile.settings, **(settings or {})}: (tmp / 'settings.txt').write_text(''.join(f'{k}={v}\\n' for k, v in sets.items()), encoding='utf-8', newline='\\n')
""", """    (tmp / 'env.txt').write_text('\\n'.join(rows) + '\\n', encoding='utf-8', newline='\\n')
    _nx2a_tick('environment settings')
    if sets:
        (tmp / 'settings.txt').write_text(''.join(f'{k}={v}\\n' for k, v in sets.items()), encoding='utf-8', newline='\\n')
        _nx2a_tick('settings')
"""),
("""    (tmp / MANIFEST).write_text(json.dumps(man, indent=2), encoding='utf-8')
""", """    (tmp / MANIFEST).write_text(json.dumps(man, indent=2), encoding='utf-8')
    _nx2a_tick('data-pack manifest')
"""),
])


# 5p. Avoid repeating Directory.CreateDirectory for every extracted file. RomFS trees
# contain many files per directory; creating each parent repeatedly adds avoidable
# Android filesystem/FUSE calls. Keep this local to Copy and preserve file ordering.
_copy = repo / 'nxnative/dm/tools/nx_extract/Program.cs'
if _copy.is_file():
    _cs = _copy.read_text()
    _start = _cs.find('static void Copy(IFileSystem fs, string dst, string cmpDir)')
    _end = _cs.find('    static void Write(', _start) if _start >= 0 else -1
    if _start < 0 or _end < 0:
        print('extract directory cache: skipped (Copy method layout changed)')
    else:
        _body = _cs[_start:_end]
        if 'NX2A_EXTRACT_DIRCACHE' in _body:
            print('extract directory cache: already')
        elif _body.count('Directory.CreateDirectory(op);') == 1 and _body.count('Directory.CreateDirectory(Path.GetDirectoryName(op));') == 1:
            _body = _body.replace(
                'long n = 0, cloned = 0, bytes = 0, written = 0; byte[] buf = new byte[4 << 20], cb = new byte[4 << 20];',
                'long n = 0, cloned = 0, bytes = 0, written = 0; byte[] buf = new byte[4 << 20], cb = new byte[4 << 20];\n        var madeDirs = new HashSet<string>(StringComparer.Ordinal);   // NX2A_EXTRACT_DIRCACHE'
            )
            _body = _body.replace('Directory.CreateDirectory(op); continue;', 'if (madeDirs.Add(op)) Directory.CreateDirectory(op); continue;')
            _body = _body.replace('Directory.CreateDirectory(Path.GetDirectoryName(op)); n++; bytes += e.Size;',
                'string parent = Path.GetDirectoryName(op);\n            if (madeDirs.Add(parent)) Directory.CreateDirectory(parent);\n            n++; bytes += e.Size;')
            _cs = _cs[:_start] + _body + _cs[_end:]
            _copy.write_text(_cs)
            print('extract directory cache: ok')
        else:
            print('extract directory cache: skipped (Copy method anchors changed)')
else:
    print('extract directory cache: skipped (nx_extract source missing)')

# Upgrade the first parallel-link implementation in already-installed porter trees.
# Those trees carry the old marker and no longer match the original sequential anchor.
_dp = repo / 'porter/datapack.py'
if _dp.is_file():
    _ds = _dp.read_text()
    if 'NX2A_PARALLEL_LINK' in _ds and 'NX2A_PARALLEL_LINK_V2' not in _ds:
        _a = _ds.find('def link_tree(src, dst, on_file=None):')
        _b = _ds.find('    return n, b', _a) if _a >= 0 else -1
        if _a >= 0 and _b >= 0:
            _b = _ds.find('\n', _b)
            _fn = '''def link_tree(src, dst, on_file=None):   # (files, bytes); NX2A_PACK_PROGRESS, NX2A_PARALLEL_LINK_V2
    from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
    workers = max(2, min(12, os.cpu_count() or 4))
    limit = workers * 2
    def _one(s):
        size = s.stat().st_size
        link_or_copy(s, dst / s.relative_to(src))
        return size
    n = b = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = set()
        for root, _, names in os.walk(src):
            for name in names:
                pending.add(pool.submit(_one, Path(root) / name))
                if len(pending) >= limit:
                    ready, pending = wait(pending, return_when=FIRST_COMPLETED)
                    for future in ready:
                        b += future.result(); n += 1
                        if on_file: on_file()
        while pending:
            ready, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in ready:
                b += future.result(); n += 1
                if on_file: on_file()
    return n, b
'''
            _ds = _ds[:_a] + _fn + _ds[_b + 1:]
            _dp.write_text(_ds)
            print('data pack parallel link: upgraded to v2')
        else:
            print('data pack parallel link: FAILED (old linker block not found)')
            failed += 1

# 5o. Parallel RomFS linking. Shared-storage copies are I/O-bound, so run them concurrently.
optional_patch('data pack parallel link', 'porter/datapack.py', 'NX2A_PARALLEL_LINK_V2', [
('''def link_tree(src, dst, on_file=None):   # (files, bytes); NX2A_PACK_PROGRESS
    n = b = 0
    for root, _, files in os.walk(src):
        for f in files:
            s = Path(root) / f
            link_or_copy(s, dst / s.relative_to(src)); n += 1; b += s.stat().st_size
            if on_file: on_file()
    return n, b
''', '''def link_tree(src, dst, on_file=None):   # (files, bytes); NX2A_PACK_PROGRESS, NX2A_PARALLEL_LINK_V2
    from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
    workers = max(2, min(12, os.cpu_count() or 4))
    limit = workers * 2
    def _one(s):
        size = s.stat().st_size
        link_or_copy(s, dst / s.relative_to(src))
        return size
    n = b = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = set()
        for root, _, names in os.walk(src):
            for name in names:
                pending.add(pool.submit(_one, Path(root) / name))
                if len(pending) >= limit:
                    ready, pending = wait(pending, return_when=FIRST_COMPLETED)
                    for future in ready:
                        b += future.result(); n += 1
                        if on_file: on_file()
        while pending:
            ready, pending = wait(pending, return_when=FIRST_COMPLETED)
            for future in ready:
                b += future.result(); n += 1
                if on_file: on_file()
    return n, b
'''),
('''    total = sum(1 for _, src, _ in parts if src for p in src.rglob('*') if p.is_file())
''', '''    total = sum(len(names) for _, src, _ in parts if src for _, _, names in os.walk(src))
'''),
])

# 5n. Give the in-game pause/settings panel a restrained iOS-style light surface:
# system blue selection, readable dark type, quiet separators, and clear inactive controls.
_pause_edits = [
("""static const uint8_t C_WHITE[4] = {255, 255, 255, 255}, C_ACCENT[4] = {255, 60, 142, 255};""",
 """static const uint8_t C_WHITE[4] = {255, 255, 255, 255}, C_TEXT[4] = {29, 29, 31, 255}, C_ACCENT[4] = {0, 122, 255, 255};  // NX2A_APPLE_PAUSE_UI"""),
("""static const uint8_t bg[4] = {14, 14, 20, 236}, field[4] = {255, 255, 255, 30}, key[4] = {255, 255, 255, 26}, dim[4] = {200, 200, 210, 255};""",
 """static const uint8_t bg[4] = {248, 248, 250, 250}, field[4] = {255, 255, 255, 255}, key[4] = {242, 242, 247, 255}, dim[4] = {110, 110, 115, 255};"""),
("""cv_text(cv, (W - cv_text_w(title, ts)) / 2, H * 0.07f, title, ts, C_WHITE);""",
 """cv_text(cv, (W - cv_text_w(title, ts)) / 2, H * 0.07f, title, ts, C_TEXT);"""),
("""cv_text(cv, 2 * pad, H * 0.205f, s, xs, C_WHITE);""",
 """cv_text(cv, 2 * pad, H * 0.205f, s, xs, C_TEXT);"""),
("""i == OVK_OK && i != sel ? C_ACCENT : C_WHITE""",
 """i == sel ? C_WHITE : C_TEXT"""),
("""static const uint8_t C_BG[4] = {14, 14, 20, 236}, C_LINE[4] = {255, 255, 255, 40}, C_HI[4] = {255, 255, 255, 34}, C_DIM[4] = {200, 200, 210, 255}, C_OFF[4] = {80, 80, 92, 255},
                     C_KNOB_OFF[4] = {215, 215, 222, 255};""",
 """static const uint8_t C_BG[4] = {248, 248, 250, 250}, C_LINE[4] = {60, 60, 67, 30}, C_HI[4] = {0, 122, 255, 24}, C_DIM[4] = {110, 110, 115, 255}, C_OFF[4] = {232, 232, 237, 255},
                     C_KNOB_OFF[4] = {255, 255, 255, 255};"""),
("""static const uint8_t face[4] = {255, 255, 255, 30}, rim[4] = {255, 255, 255, 90};""",
 """static const uint8_t face[4] = {242, 242, 247, 255}, rim[4] = {210, 210, 215, 255};"""),
("""cv_text(cv, b[0] + (b[2] - cv_text_w(l, s)) / 2, b[1] + b[3] / 2, l, s, C_WHITE);""",
 """cv_text(cv, b[0] + (b[2] - cv_text_w(l, s)) / 2, b[1] + b[3] / 2, l, s, fill || held ? C_WHITE : C_TEXT);"""),
("""cv_text(cv, r[0] + rh * 0.15f, cy, OVM_LABELS[it], is, row == sel ? C_WHITE : C_DIM);""",
 """cv_text(cv, r[0] + rh * 0.15f, cy, OVM_LABELS[it], is, row == sel ? C_TEXT : C_DIM);"""),
("""cv_text(cv, x1 - cv_text_w(v, is), cy, v, is, C_WHITE);""",
 """cv_text(cv, x1 - cv_text_w(v, is), cy, v, is, C_TEXT);"""),
("""x == OVX_FAILED ? C_ACCENT : C_WHITE""",
 """x == OVX_FAILED ? C_ACCENT : C_TEXT"""),
("""cv_text(cv, pr[0] + (pr[2] - cv_text_w(q, qs)) / 2, pr[1] + pr[3] * 0.27f, q, qs, C_WHITE);""",
 """cv_text(cv, pr[0] + (pr[2] - cv_text_w(q, qs)) / 2, pr[1] + pr[3] * 0.27f, q, qs, C_TEXT);"""),
]# The pause-menu palette is optional across upstream UI refactors. Adapt the
# three labels whose identifiers changed in the current upstream layout.
_pause_file = repo / 'nxnative/dm/android/gfx_vk_present.c'
if _pause_file.is_file():
    _gfx = _pause_file.read_text()
    if 'NX2A_APPLE_PAUSE_UI' in _gfx:
        print('in-game pause menu appearance: already')
    else:
        if _gfx.count("static const uint8_t C_WHITE[4] = {255, 255, 255, 255}, C_ACCENT[4] = {255, 60, 142, 255}, C_HOT[4] = {255, 64, 48, 255};") == 1:
            _pause_edits[0] = (
                "static const uint8_t C_WHITE[4] = {255, 255, 255, 255}, C_ACCENT[4] = {255, 60, 142, 255}, C_HOT[4] = {255, 64, 48, 255};",
                "static const uint8_t C_WHITE[4] = {255, 255, 255, 255}, C_TEXT[4] = {29, 29, 31, 255}, C_ACCENT[4] = {0, 122, 255, 255}, C_HOT[4] = {255, 64, 48, 255};  // NX2A_APPLE_PAUSE_UI")
            _pause_edits[8] = (
                "cv_text(target, r[0] + rh * 0.15f, cy, lbl, is, row == sel ? C_WHITE : C_DIM);",
                "cv_text(target, r[0] + rh * 0.15f, cy, lbl, is, row == sel ? C_TEXT : C_DIM);")
            _pause_edits[9] = (
                "cv_text(target, x1 - cv_text_w(v, vs), cy, v, vs, C_WHITE);",
                "cv_text(target, x1 - cv_text_w(v, vs), cy, v, vs, C_TEXT);")
        _bad = next((old for old, new in _pause_edits if _gfx.count(old) != 1), None)
        if _bad is None:
            for _old, _new in _pause_edits: _gfx = _gfx.replace(_old, _new, 1)
            _pause_file.write_text(_gfx)
            print('in-game pause menu appearance: ok')
        else:
            print(f'in-game pause menu appearance: skipped (upstream UI changed: {_bad[:50]!r})')
else:
    print('in-game pause menu appearance: skipped (gfx_vk_present.c missing)')

# Fast environment doctor: memoize discovery and overlap independent probes.
# Fast environment doctor: cache repeated discovery and overlap independent probes.
_toolchain = repo / 'porter/toolchain.py'
if _toolchain.is_file():
    _ts = _toolchain.read_text()
    if 'NX2A_FAST_DOCTOR' in _ts:
        print('fast environment doctor: already')
    else:
        _edits = [
            ("from dataclasses import dataclass, field\n", "from dataclasses import dataclass, field\n\nimport concurrent.futures as _cf, functools  # NX2A_FAST_DOCTOR\n"),
            ("def dotnet_sdks(dotnet):   # {'10.0.402': '/usr/local/share/dotnet/sdk', ...}\n", "@functools.lru_cache(maxsize=16)\ndef dotnet_sdks(dotnet):   # {'10.0.402': '/usr/local/share/dotnet/sdk', ...}\n"),
            ("timeout=60)", "timeout=6)"),
            ("def _importable(m):\n", "@functools.lru_cache(maxsize=32)\ndef _importable(m):\n"),
            ("    ndk, rev = find_ndk(cfg)\n", "    with _cf.ThreadPoolExecutor(max_workers=3) as _pool:\n        _ndkf = _pool.submit(find_ndk, cfg)\n        _dnf = _pool.submit(find_dotnet, cfg)\n        _adbf = _pool.submit(find_adb, cfg)\n        ndk, rev = _ndkf.result()\n        dn = _dnf.result()\n        adb = _adbf.result()\n"),
            ("    dn = find_dotnet(cfg)\n", ""),
            ("    adb = find_adb(cfg)\n", ""),
        ]
        _bad = next((old for old, new in _edits if _ts.count(old) != 1), None)
        if _bad is None:
            for _old, _new in _edits: _ts = _ts.replace(_old, _new, 1)
            _toolchain.write_text(_ts)
            print('fast environment doctor: ok')
        else:
            print(f'fast environment doctor: FAILED (upstream doctor layout changed: {_bad[:50]!r})')
            failed += 1
else:
    print('fast environment doctor: FAILED (porter/toolchain.py missing)')
    failed += 1

# Verify the compact RomFS baseline map before using it for update reconstruction.
optional_patch('RomFS baseline reconstruction fixture', 'tests/nx_extract_integrity_fixture.cs', 'NX2A_ROMFS_BASELINE_FIXTURE', [
    ("using System;\n", "using System;\nusing System.Collections.Generic;\n"),
    ("    static int Main(string[] args) {\n", """    static int BaselineCase(string output) {   // NX2A_ROMFS_BASELINE_FIXTURE
        var builder = new RomFsBuilder();
        byte[] first = Payload(), second = new byte[1537];
        for (int i = 0; i < second.Length; i++) second[i] = (byte)(i * 29 + 11);
        builder.AddFile("/sample.bin", new StorageFile(new MemoryStorage(first), OpenMode.Read));
        builder.AddFile("/nested/second.bin", new StorageFile(new MemoryStorage(second), OpenMode.Read));
        builder.AddFile("/nested/empty.bin", new StorageFile(new MemoryStorage(Array.Empty<byte>()), OpenMode.Read));
        using var image = builder.Build();
        image.GetSize(out long imageSize).ThrowIfFailure();
        if (imageSize > int.MaxValue) return 94;
        byte[] original = new byte[(int)imageSize];
        image.Read(0, original.AsSpan()).ThrowIfFailure();
        using var fs = new RomFsFileSystem(new MemoryStorage(original));
        var extents = new List<(long Start, long Length, string Path)>();
        foreach (DirectoryEntryEx e in fs.EnumerateEntries("*", SearchOptions.RecurseSubdirectories)) {
            if (e.Type != DirectoryEntryType.File) continue;
            if (!fs.FileTable.TryOpenFile(e.FullPath, out RomFileInfo info) || info.Length != e.Size) return 95;
            long start = fs.Header.DataOffset + info.Offset;
            if (info.Offset < 0 || info.Length < 0 || start < fs.Header.DataOffset || start > imageSize - info.Length) return 96;
            extents.Add((start, info.Length, e.FullPath));
        }
        extents.Sort((a, b) => a.Start.CompareTo(b.Start));
        byte[] sidecar = (byte[])original.Clone();
        long previousEnd = 0;
        foreach (var extent in extents) {
            if (extent.Start < previousEnd) return 97;
            if (extent.Length > 0) Array.Clear(sidecar, (int)extent.Start, (int)extent.Length);
            previousEnd = extent.Start + extent.Length;
        }
        byte[] rebuilt = (byte[])sidecar.Clone();
        foreach (var extent in extents) {
            byte[] bytes = new byte[(int)extent.Length];
            if (bytes.Length > 0) {
                using var f = new UniqueRef<IFile>();
                fs.OpenFile(ref f.Ref, extent.Path.ToU8Span(), OpenMode.Read).ThrowIfFailure();
                f.Get.Read(out long got, 0, bytes, ReadOption.None).ThrowIfFailure();
                if (got != bytes.Length) return 98;
                bytes.CopyTo(rebuilt, (int)extent.Start);
            }
        }
        if (!original.AsSpan().SequenceEqual(rebuilt)) return 99;
        File.WriteAllBytes(output, rebuilt);
        return 0;
    }

    static int Main(string[] args) {
"""),
    ("            if (mode == \"usage\") return (int)Call(\"Main\", (object)Array.Empty<string>());\n",
     "            if (mode == \"baseline\") return BaselineCase(args[1]);\n            if (mode == \"usage\") return (int)Call(\"Main\", (object)Array.Empty<string>());\n"),
]);
optional_patch('RomFS baseline reconstruction test', 'tests/test_extract_integrity.py', 'test_romfs_baseline_reconstruction_is_byte_exact', [
    ("    def test_fatal_metadata_integrity_is_reported_even_with_allow_damaged(self):\n",
     "    def test_romfs_baseline_reconstruction_is_byte_exact(self):\n        r, out = self.run_case('baseline')\n        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)\n        self.assertTrue(out.is_file())\n\n    def test_fatal_metadata_integrity_is_reported_even_with_allow_damaged(self):\n")
]);


# 7. Cross-platform extraction deduplication: use hard links when APFS clonefile is unavailable.
patch('RomFS hard-link deduplication', 'nxnative/dm/tools/nx_extract/Program.cs', 'NX2A_HARDLINK', [
("""    [DllImport("libc", SetLastError = true)] static extern int clonefile(string src, string dst, uint flags);
""", """    [DllImport("libc", SetLastError = true)] static extern int clonefile(string src, string dst, uint flags);
    [DllImport("libc", SetLastError = true, EntryPoint = "link")] static extern int hardlink(string src, string dst);  // NX2A_HARDLINK
"""),
("""        long n = 0, cloned = 0, bytes = 0, written = 0; byte[] buf = new byte[4 << 20], cb = new byte[4 << 20];
""", """        long n = 0, cloned = 0, linked = 0, bytes = 0, written = 0; byte[] buf = new byte[4 << 20], cb = new byte[4 << 20];
"""),
("""                if (File.Exists(op)) File.Delete(op);
                if (clonefile(cp, op, 0) != 0) throw new IOException($"clonefile {cp} → {op} failed: errno {Marshal.GetLastWin32Error()}");
                cloned++; continue;
""", """                if (File.Exists(op)) File.Delete(op);
                try {
                    if (clonefile(cp, op, 0) == 0) { cloned++; continue; }
                } catch (EntryPointNotFoundException) { } catch (DllNotFoundException) { }
                if (OperatingSystem.IsLinux() || OperatingSystem.IsAndroid() || OperatingSystem.IsMacOS()) {
                    try { if (hardlink(cp, op) == 0) { linked++; continue; } }
                    catch (EntryPointNotFoundException) { } catch (DllNotFoundException) { }
                }
                // Unsupported filesystem or cross-device path: safely write an independent copy.
"""),
("""        Console.WriteLine($"{dst}: {n} files {bytes / 1048576.0:F1} MB, {cloned} identical to the compare dir (cloned), {written / 1048576.0:F1} MB newly written");
""", """        Console.WriteLine($"{dst}: {n} files {bytes / 1048576.0:F1} MB, {cloned} cloned, {linked} hard-linked to the compare dir, {written / 1048576.0:F1} MB newly written");
"""),
]);
# Cross-platform deduplication probe. Upstream has changed this function's
# explanatory comment/body more than once, so identify it structurally instead
# of pinning the patch to an obsolete exact source snippet.
_probe_file = repo / 'nxnative/scripts/build_ipa_from_nsp.py'
if _probe_file.is_file():
    _probe_source = _probe_file.read_text()
    if 'NX2A_HARDLINK_PROBE' in _probe_source:
        print('cross-platform deduplication probe: already')
    else:
        try:
            _tree = ast.parse(_probe_source)
            _fn = next((n for n in _tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == 'can_clone'), None)
            if _fn is None:
                raise ValueError('can_clone() function not found')
            _lines = _probe_source.splitlines(keepends=True)
            _new_fn = """def can_clone(d):   # whether this volume supports clones or same-volume hard links; otherwise nx_extract copies files
    a, b = d / '.clone_test', d / '.clone_test2'
    try:
        a.write_bytes(b'x')
        rmtree(b)
        try:
            if ctypes.CDLL(None, use_errno=True).clonefile(str(a).encode(), str(b).encode(), 0) == 0:
                return True
        except (AttributeError, OSError):
            pass
        try:
            os.link(a, b)
            return True
        except OSError:
            return False
    finally:
        rmtree(a)
        rmtree(b)


"""
            _lines[_fn.lineno - 1:_fn.end_lineno] = [_new_fn]
            _updated = ''.join(_lines)
            ast.parse(_updated)
            _probe_file.write_text(_updated)
            print('cross-platform deduplication probe: ok')
        except Exception as _e:
            print(f'cross-platform deduplication probe: FAILED ({_e})')
            failed += 1
else:
    print('cross-platform deduplication probe: FAILED (porter script missing)'); failed += 1



patch('Android pipeline RomFS deduplication', 'porter/pipeline.py', 'NX2A_ANDROID_DEDUP', [
("""        self.dirs = {ver: nsp.extract(nx, o.keys, ex, ver, *picks[ver], None, self.logs, g) for ver in self.versions}
""", """        self.dirs = {}
        _compare_romfs = None
        for _ver in self.versions:
            _base, _update = picks[_ver]
            self.dirs[_ver] = nsp.extract(nx, o.keys, ex, _ver, _base, _update, _compare_romfs, self.logs, g)
            if _update is None and _compare_romfs is None and nsp.can_clone(ex):
                _compare_romfs = self.dirs[_ver] / 'RomFS'  # NX2A_ANDROID_DEDUP
""")
]);

try:
    from apply_baseline import apply as _apply_baseline
    _apply_baseline(repo, Path(__file__).resolve().parent)
except Exception as _baseline_error:
    print(f'original-dump-free update baseline: FAILED ({_baseline_error})')
    failed += 1


# AMD FidelityFX FSR 1 EASU replaces the legacy SGSR fragment shader.
# Keep AMD's MIT-licensed algorithm and portability headers in the payload so
# porter setup works offline after the app assets have been installed.
_fsr_src = Path(__file__).resolve().parent / 'vendor/fsr1'
_fsr_dst = repo / 'nxnative/dm/android/shaders'
try:
    for _name in ('ffx_a.h', 'ffx_fsr1.h', 'sr.frag'):
        _source = _fsr_src / _name
        if not _source.is_file():
            raise FileNotFoundError(str(_source))
        (_fsr_dst / _name).write_text(_source.read_text(encoding='utf-8'), encoding='utf-8', newline='\n')
    print('AMD FSR1 EASU shader and licensed headers: ok')
except Exception as _fsr_error:
    print(f'AMD FSR1 EASU shader assets: FAILED ({_fsr_error})')
    failed += 1

patch('FSR1 EASU push constants', 'nxnative/dm/android/gfx_vk_present.c', 'NX2A_FSR1_EASU', [
("""typedef struct { float vp[4], dst[4], uv[4], flip, sharp; } sr_push;   // sr.vert, sr.frag: the image's texel size and size, the picture rectangle in clip space, its rectangle in the image (fractions), the image's row order
""", """typedef struct { float vp[4], dst[4], uv[4], flip, sharp; uint32_t pad[2], con[16]; } sr_push;   // NX2A_FSR1_EASU: EASU constants follow the shared vertex/pixel push fields
static uint32_t sr_fsr1_bits(float value) { union { float f; uint32_t u; } bits; bits.f = value; return bits.u; }
static void sr_fsr1_constants(sr_push *p, float viewport_w, float viewport_h, float image_w, float image_h,
                              float output_w, float output_h, float offset_x, float offset_y) {
    float sx = viewport_w / output_w, sy = viewport_h / output_h;
    p->con[0] = sr_fsr1_bits(sx); p->con[1] = sr_fsr1_bits(sy);
    p->con[2] = sr_fsr1_bits(0.5f * sx - 0.5f + offset_x);
    p->con[3] = sr_fsr1_bits(0.5f * sy - 0.5f + offset_y);
    p->con[4] = sr_fsr1_bits(1.0f / image_w); p->con[5] = sr_fsr1_bits(1.0f / image_h);
    p->con[6] = sr_fsr1_bits(1.0f / image_w); p->con[7] = sr_fsr1_bits(-1.0f / image_h);
    p->con[8] = sr_fsr1_bits(-1.0f / image_w); p->con[9] = sr_fsr1_bits(2.0f / image_h);
    p->con[10] = sr_fsr1_bits(1.0f / image_w); p->con[11] = sr_fsr1_bits(2.0f / image_h);
    p->con[12] = 0; p->con[13] = sr_fsr1_bits(4.0f / image_h); p->con[14] = p->con[15] = 0;
}
"""),
("""sr_push pc = {{1.0f / im->w, 1.0f / im->h, (float)im->w, (float)im->h},
                      {(float)dx * 2 / g_sext.width - 1, (float)dy * 2 / g_sext.height - 1, (float)(dx + dw) * 2 / g_sext.width - 1, (float)(dy + dh) * 2 / g_sext.height - 1},
                      {(float)cx / im->w, (float)cy / im->h, (float)(cx + cw) / im->w, (float)(cy + ch) / im->h},
                      vk_window_bottom_up() ? 1.0f : 0.0f, (float)sh / 100.0f};
""", """sr_push pc = {{(float)dx, (float)dy, (float)dw, (float)dh},
                      {(float)dx * 2 / g_sext.width - 1, (float)dy * 2 / g_sext.height - 1, (float)(dx + dw) * 2 / g_sext.width - 1, (float)(dy + dh) * 2 / g_sext.height - 1},
                      {(float)cx / im->w, (float)cy / im->h, (float)(cx + cw) / im->w, (float)(cy + ch) / im->h},
                      vk_window_bottom_up() ? 1.0f : 0.0f, (float)sh / 100.0f, {0, 0}, {0}};
        sr_fsr1_constants(&pc, (float)cw, (float)ch, (float)im->w, (float)im->h,
                          (float)dw, (float)dh, (float)cx, (float)cy);
"""),
])

patch('FSR1 GLSL include search path', 'nxnative/dm/android/build.py', 'NX2A_FSR1_INCLUDE', [
("""subprocess.run([str(GLSLC), '--target-env=vulkan1.1', '-O', str(sh), '-o', str(spv)], check=True)""",
 """subprocess.run([str(GLSLC), '--target-env=vulkan1.1', '-O', '-I', str(sh.parent), str(sh), '-o', str(spv)], check=True)  # NX2A_FSR1_INCLUDE"""),
])

sys.exit(1 if failed else 0)
