#!/usr/bin/env python3
"""Keeps /root/nx2android complete, at the pinned commit and patched. Safe to call often: it only downloads when files are missing or the pinned commit changed.
The old tree is renamed aside before the new one goes in, so a failed step can never leave a half-deleted porter behind."""
import json, os, shutil, subprocess, sys, tarfile, time, urllib.request
from pathlib import Path

REPO = Path(os.environ.get('NX2A_REPO', Path.home() / 'nx2android'))
HERE = Path(__file__).resolve().parent
STATUS = Path(os.environ.get('NX2A_STATUS', '/root/patch_status.txt'))
REQUIRED = ['porter/cli.py', 'porter/pipeline.py', 'porter/upstream.py', 'nxnative/dm/android/tools/android_profile.py', 'nxnative/dm/android/build.py',
            'nxnative/dm/android/gfx_vk_core.c', 'nxnative/dm/games/game.py', 'nxnative/dm/tools/nacp.py']


def missing(root=None):
    root = Path(root or REPO)
    return [f for f in REQUIRED if not (root / f).is_file()]


def complete():
    # A failed in-place patch may have changed some files before finding an
    # upstream anchor mismatch. Never run that tree again: force a clean
    # download and patch attempt on a disposable extraction.
    return not missing() and not (REPO / '.nx2a_patch_failed').exists()


def state():
    m = missing()
    return 'ok' if not m else 'incomplete: missing ' + ', '.join(m[:3]) + (' ...' if len(m) > 3 else '')


MODE = Path(os.environ.get('NX2A_PORTER_MODE', Path.home() / '.config/nx2android/porter_mode'))


def mode():
    """'good' when the person chose the porter version known to work (payload.json porter_good) instead of upstream's newest; otherwise 'newest'."""
    try: return 'good' if MODE.read_text().strip() == 'good' else 'newest'
    except OSError: return 'newest'


def set_mode(m):
    MODE.parent.mkdir(parents=True, exist_ok=True)
    if m == 'good': MODE.write_text('good\n')
    else:
        try: MODE.unlink()
        except OSError: pass


def _payload():
    return json.loads((HERE / 'payload.json').read_text())


def _want():
    return _payload().get('porter_sha')


def commit():
    try: return (REPO / '.nx2a_sha').read_text().strip()[:9]
    except OSError: return ''


def upstream_head():
    """Newest commit of upstream's main branch (the GitHub 'sha' media type returns just the id)."""
    if os.environ.get('NX2A_UPSTREAM_SHA'): return os.environ['NX2A_UPSTREAM_SHA']
    req = urllib.request.Request('https://api.github.com/repos/shirai91/nx2android/commits/main', headers={'Accept': 'application/vnd.github.sha', 'User-Agent': 'nx2android-app'})
    sha = urllib.request.urlopen(req, timeout=15).read().decode().strip()
    if len(sha) != 40: raise ValueError('unexpected answer: ' + sha[:60])
    return sha


def _download(url, destination):
    """Stream the porter archive to disk instead of holding the entire tarball in RAM."""
    destination = Path(destination)
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as response, destination.open('wb') as out:
                shutil.copyfileobj(response, out, 1 << 20)
            return destination.stat().st_size
        except Exception as e:
            last = e
            try: destination.unlink()
            except OSError: pass
            if attempt < 2: time.sleep(2)
    raise last


def patch():
    payload_version = str(_payload().get('version', ''))
    patch_marker = REPO / '.nx2a_patch_version'
    try: installed_sha = (REPO / '.nx2a_sha').read_text().strip()
    except OSError: installed_sha = ''
    expected_marker = f'{payload_version}:{installed_sha}'
    # The patcher validates many upstream anchors and profile files. Once this
    # exact payload/porter pair passed, avoid repeating that full walk on every
    # later build or app-service restart. A payload or porter revision change
    # automatically invalidates the marker.
    if complete() and installed_sha and patch_marker.is_file():
        try:
            if patch_marker.read_text().strip() == expected_marker:
                return True, f'porter {installed_sha[:9]} already patched for payload {payload_version}'
        except OSError:
            pass
    r = subprocess.run([sys.executable, str(HERE / 'apply_patches.py'), str(REPO)], capture_output=True, text=True)
    out = (r.stdout + r.stderr).strip()
    try: STATUS.write_text(out + f'\nexit {r.returncode}\n')
    except OSError: pass
    if r.returncode == 0:
        try: (REPO / '.nx2a_patch_failed').unlink()
        except OSError: pass
        try: patch_marker.write_text(expected_marker + '\n')
        except OSError: pass
        return True, out
    try:
        patch_marker.unlink()
    except OSError:
        pass
    # apply_patches.py applies edits incrementally. If a later required patch
    # fails, quarantine the whole checkout so no build can use a half-patched
    # porter. sync() will replace it from a fresh archive on the next attempt.
    try: (REPO / '.nx2a_patch_failed').write_text(out[-12000:] + '\\n')
    except OSError: pass
    return False, out


def _install(sha, log, must_patch):
    """Downloads sha, checks it is complete and that our patches still fit, then swaps it in. Raises on any problem and leaves the current tree untouched."""
    tmp = REPO.with_name(REPO.name + '.new')
    archive = REPO.with_name(REPO.name + '.download')
    try:
        url = (os.environ.get('NX2A_PORTER_URL') or 'https://codeload.github.com/shirai91/nx2android/tar.gz/{sha}').format(sha=sha)
        size = _download(url, archive)
        log(f'porter archive downloaded ({size / (1024 * 1024):.1f} MiB); extracting')
        shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
        # GNU tar's native gzip/decompression and extraction path is materially
        # lighter than Python's tarfile loop on Android phones. Keep the
        # hardened Python extractor as a compatibility fallback for minimal
        # rootfs images where tar is absent or lacks the expected options.
        native_tar = shutil.which('tar')
        extracted = False
        if native_tar:
            try:
                result = subprocess.run(
                    [native_tar, '-xzf', str(archive), '-C', str(tmp),
                     '--no-same-owner', '--no-same-permissions'],
                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                    text=True, timeout=300)
                if result.returncode == 0:
                    extracted = True
                else:
                    detail = (result.stderr or '').strip().splitlines()
                    log('native tar extraction unavailable; using Python fallback'
                        + (': ' + detail[-1][:180] if detail else ''))
            except (OSError, subprocess.SubprocessError) as error:
                log(f'native tar extraction unavailable ({error}); using Python fallback')
        if not extracted:
            shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
            with tarfile.open(archive, mode='r:gz') as t:
                t.extractall(tmp, filter='data') if hasattr(tarfile, 'data_filter') else t.extractall(tmp)
        kids = list(tmp.iterdir())
        src = kids[0] if len(kids) == 1 and kids[0].is_dir() else tmp
        bad = missing(src)
        if bad: raise RuntimeError('the download is incomplete, missing ' + ', '.join(bad[:3]))
        r = subprocess.run([sys.executable, str(HERE / 'apply_patches.py'), str(src)], capture_output=True, text=True)
        if r.returncode != 0: raise RuntimeError('our patches no longer fit this commit: ' + (r.stdout + r.stderr).strip().replace(chr(10), ' | ')[:500])
        (src / '.nx2a_sha').write_text(sha)
        (src / '.nx2a_patch_version').write_text(f"{_payload().get('version', '')}:{sha}\n")
        old = None
        if REPO.exists():
            old = REPO.with_name(f'{REPO.name}.old{int(time.time())}'); REPO.rename(old)
        try: src.rename(REPO)
        except OSError:
            if old is not None: old.rename(REPO)
            raise
        if old is not None: shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        try: archive.unlink()
        except OSError: pass


def sync(force=False, log=print):
    """Install a fully patched porter. Never report success for an incomplete or unpatched tree."""
    pl = _payload()
    pinned = pl.get('porter_sha')
    track = pl.get('porter_track') == 'main'
    if mode() == 'good' and pl.get('porter_good'):
        pinned = pl['porter_good']; track = False
    try: have = (REPO / '.nx2a_sha').read_text().strip()
    except OSError: have = ''
    target = pinned
    if track:
        try: target = upstream_head()
        except Exception as e:
            log(f'cannot ask GitHub for the newest porter ({e}); keeping {have[:9] or pinned[:9]}')
            target = have or pinned

    if not force and complete() and have == target:
        ok, out = patch()
        return (True, 'porter ready (' + have[:9] + ')') if ok else (False, 'porter patch validation failed: ' + out)

    msgs = []
    candidates = []
    for sha, required in ((target, True), (pinned, True)):
        if sha and all(sha != existing for existing, _ in candidates):
            candidates.append((sha, required))
    for sha, required in candidates:
        if complete() and have == sha and not force:
            ok, out = patch()
            if ok: return True, ' ; '.join(msgs + ['staying on ' + have[:9]])
            msgs.append('existing porter patch validation failed: ' + out)
            continue
        log(f'downloading the porter ({sha[:9]})')
        try:
            _install(sha, log, must_patch=required)
            ok, out = patch()
            if not ok: raise RuntimeError('installed porter failed patch validation: ' + out)
            return True, ' ; '.join(msgs + [f'porter {sha[:9]} installed and patched'])
        except Exception as e:
            m = f'porter {sha[:9]} not installed: {e}'
            log(m); msgs.append(m)
            if complete() and sha == target and track:
                ok, out = patch()
                if ok: return True, ' ; '.join(msgs + [f'keeping the working porter {have[:9] or "already installed"}'])
                msgs.append('current porter patch validation failed: ' + out)

    try: STATUS.write_text(' ; '.join(msgs) + '\n')
    except OSError: pass
    return False, ' ; '.join(msgs) or 'porter unavailable'


if __name__ == '__main__':
    ok, msg = sync(force='--force' in sys.argv); print(msg); sys.exit(0 if ok else 1)
