#!/usr/bin/env python3
"""Stable boot script (changes rarely). Runs the newest valid payload, keeps it updated from GitHub, rolls back a bad update, and keeps the pinned porter patched."""
import hashlib, json, os, shutil, subprocess, sys, threading, time, urllib.request
from pathlib import Path

D = Path(os.environ.get('NX2A_DIR', '/nx2a'))
OTA = Path(os.environ.get('NX2A_OTA', '/root/ota'))
MARK = Path(os.environ.get('NX2A_SETUP_MARK', '/root/.nx2a_setup'))
BUNDLED = D / 'payload'


def log(*a): print('[launcher]', *a, flush=True)
def sha(b): return hashlib.sha256(b).hexdigest()
def run(cmd, **kw): return subprocess.run(cmd, text=True, capture_output=True, **kw)


def manifest(d):
    try: return json.loads((d / 'payload.json').read_text())
    except Exception: return None


def valid(d):
    m = manifest(d)
    try:
        if not isinstance(m, dict) or not isinstance(m.get('files'), dict) or not m['files']:
            return False
        int(m['version'])
        for rel, expected in m['files'].items():
            p = Path(rel)
            if p.is_absolute() or '..' in p.parts or not isinstance(expected, str):
                return False
            target = d / p
            if not target.is_file() or sha(target.read_bytes()) != expected:
                return False
        return True
    except Exception:
        return False


def pick():
    b, o = manifest(BUNDLED), manifest(OTA)
    if o and b and int(o['version']) > int(b['version']) and valid(OTA): return OTA
    return BUNDLED


def setup_if_needed(P, m):
    want = int(m.get('setup', 1))
    try: have = int(MARK.read_text().strip())
    except Exception: have = 0
    if have < want:
        log('running setup', want)
        r = subprocess.run(['bash', str(P / 'inner_setup.sh')])
        log('setup exit', r.returncode)
        if r.returncode != 0:
            raise RuntimeError(f'setup failed (exit {r.returncode}); fix the error and restart Tomodachi Android')
        try: have = int(MARK.read_text().strip())
        except Exception: have = 0
        if have < want:
            raise RuntimeError(f'setup did not record version {want}; restart Tomodachi Android to retry')


def fetch(url):
    last = None
    for _ in range(3):
        try: return urllib.request.urlopen(url, timeout=12).read()
        except Exception as e: last = e; time.sleep(2)
    raise last


def update():
    try:
        cfg = json.loads((D / 'update.json').read_text())
        base = os.environ.get('NX2A_UPDATE_BASE') or f"https://raw.githubusercontent.com/{cfg['repo']}/{cfg.get('branch', 'main')}/{cfg['path']}"
        man = json.loads(fetch(base + '/payload.json'))
        bundled_manifest = manifest(BUNDLED)
        if not isinstance(bundled_manifest, dict) or 'version' not in bundled_manifest:
            raise ValueError('the bundled payload manifest is missing or invalid')
        ota_version = int(manifest(OTA)['version']) if valid(OTA) else -1
        cur = max(int(bundled_manifest['version']), ota_version)
        if int(man['version']) <= cur: return False
        new = OTA.with_name(OTA.name + '.new'); shutil.rmtree(new, ignore_errors=True)
        for rel, h in man['files'].items():
            if rel.startswith('/') or '..' in rel.split('/'): raise ValueError('bad path ' + rel)
            data = fetch(base + '/' + rel)
            if sha(data) != h: raise ValueError('hash mismatch ' + rel)
            (new / rel).parent.mkdir(parents=True, exist_ok=True); (new / rel).write_bytes(data)
        (new / 'payload.json').write_text(json.dumps(man))
        backup = OTA.with_name(OTA.name + '.old')
        shutil.rmtree(backup, ignore_errors=True)
        if OTA.exists(): OTA.rename(backup)
        try:
            new.rename(OTA)
        except Exception:
            if backup.exists() and not OTA.exists(): backup.rename(OTA)
            raise
        shutil.rmtree(backup, ignore_errors=True)
        log('update downloaded: version', man['version']); return True
    except Exception as e:
        log('update check failed:', e); return False


def updater():
    time.sleep(5)
    while True:
        update(); time.sleep(300)


def main():
    threading.Thread(target=updater, daemon=True).start()
    crashes = 0
    while True:
        P = pick(); m = manifest(P)
        setup_if_needed(P, m)
        env = dict(os.environ, NX2A_VERSION=str(m['version']))
        log('starting payload version', m['version'], 'from', P)
        t0 = time.time()
        rc = subprocess.run([sys.executable, str(P / 'webgui/server.py')], env=env).returncode
        if rc == 75: crashes = 0; continue          # the GUI asked for a restart (to apply an update)
        log('server exited with', rc)
        if P == OTA and time.time() - t0 < 20:
            crashes += 1
            if crashes >= 2: log('downloaded payload keeps failing, rolling back'); shutil.rmtree(OTA, ignore_errors=True); crashes = 0
        time.sleep(3)


if __name__ == '__main__': main()
