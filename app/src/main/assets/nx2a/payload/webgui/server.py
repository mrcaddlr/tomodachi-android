#!/usr/bin/env python3
"""Tomodachi Android local API service (stdlib only) that drives `python -m porter`. The native Android app authenticates every request with a per-launch token and a loopback Host check."""
import contextlib, glob, hashlib, hmac, http.cookies, io, json, os, re, select, signal, subprocess, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / 'baseline'))
import update_pack   # noqa: E402


def reset_signals():
    """Android's Java process leaves some signals blocked or ignored, and children inherit that. Termux clears them before starting a shell; programs such as
    the .NET runtime assume a normal Unix process. Everything started from here (including every job) inherits the clean state."""
    try:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, signal.valid_signals())
        for s in signal.valid_signals():
            if s in (signal.SIGKILL, signal.SIGSTOP, signal.SIGPIPE): continue
            try:
                if signal.getsignal(s) == signal.SIG_IGN: signal.signal(s, signal.SIG_DFL)
            except (OSError, ValueError, RuntimeError): pass
    except Exception: pass


def sig_state():
    try: return {k: v for k, v in (l.split(':\t', 1) for l in Path('/proc/self/status').read_text().splitlines() if ':\t' in l) if k in ('SigBlk', 'SigIgn', 'SigCgt', 'Seccomp', 'NoNewPrivs')}
    except OSError: return {}


SIG_BEFORE = sig_state()
reset_signals()
os.umask(0o022)
sys.path.insert(0, str(HERE.parent))
import porter_sync   # noqa: E402
import dotnet_probe   # noqa: E402
import prebuilt   # noqa: E402
import adb_auto   # noqa: E402
import server_state   # noqa: E402
from tomodachi_policy import (ANDROID_PACKAGE, GAME_NAME, TITLE_ID, folder_signature, is_supported_title, mismatch_message)  # noqa: E402
server_state.set_before(SIG_BEFORE)
REPO = Path(os.environ.get('NX2A_REPO', Path.home() / 'nx2android'))
PORT = int(os.environ.get('NX2A_PORT', '7331'))
TOKEN = os.environ.get('NX2A_TOKEN', '')
VERSION = os.environ.get('NX2A_VERSION', '0')
HOSTS = {f'127.0.0.1:{PORT}', f'localhost:{PORT}'}
ENV = {k: v for k, v in os.environ.items() if k != 'NX2A_TOKEN'}
ENV.update(PYTHONUNBUFFERED='1', PYTHONIOENCODING='utf-8', DOTNET_EnableWriteXorExecute='0', DOTNET_SYSTEM_GLOBALIZATION_INVARIANT='1')
CFG = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'nx2android' / 'config.json'
GAMES = Path(os.environ.get('NX2A_GAMES', '/root/games'))
OTA = Path(os.environ.get('NX2A_OTA', '/root/ota'))
STATUS = Path(os.environ.get('NX2A_STATUS', '/root/patch_status.txt'))
DEFAULT_OUT = '/sdcard/Switch/Ports'
GAME_EXT = ('.nsp', '.xci', '.nsz', '.xcz')
JOB = {'p': None, 'lines': [], 'done': True, 'code': None, 'kind': '', 'stage': '', 'frac': None, 'seq': 0, 'started_at': 0.0}
PORTER_READY_SHA = ''
PREBUILT_ENV_CACHE = {}
LOCK = threading.Lock()
CANCEL = threading.Event()
DRIVER_CATALOG_CACHE = {'at': 0.0, 'release': None, 'raw': None, 'error': ''}
DRIVER_INSPECTIONS = {}
DRIVER_INSPECTION_SIGNATURES = {}
DRIVER_CATALOG_API = 'https://api.github.com/repos/TomerGamerTV/adreno-vulkan-drivers/releases/latest'


def job_active():
    with LOCK:
        return not JOB['done'] or bool(JOB.get('starting'))


# Porter sync can involve a network download and extraction. Serialize it, but do not
# keep the native client responsive while it waits during application startup.
PORTER_LOCK = threading.Lock()
PREBUILT_LOCK = threading.Lock()

# Environment checks can take several minutes on first launch while the porter
# is being synchronized. Run them in the background so the local HTTP request
# never expires and the UI can poll for the result.
DOCTOR_LOCK = threading.Lock()
DOCTOR = {'running': False, 'result': None, 'started': 0.0, 'generation': 0}


def run_doctor(generation):
    """Run the complete upstream 10-row doctor once; keep the result until explicitly refreshed."""
    try:
        out, err, code = porter('doctor', '--json', timeout=120, sync=False)
        try:
            checks = json.loads(out)
            if not isinstance(checks, list):
                raise ValueError('doctor did not return a check list')
            result = {'checks': checks, 'exit_code': code, 'checked_at': time.time()}
        except ValueError as e:
            result = {'error': f'Invalid environment-check response: {e}. ' + (err or out or '')[-500:]}
    except subprocess.TimeoutExpired:
        result = {'error': 'Environment check timed out after 120 seconds. Tap Re-check to try again.'}
    except (OSError, RuntimeError) as e:
        result = {'error': f'Environment check could not run: {e}'}
    except Exception as e:
        result = {'error': f'Unexpected environment check error: {e}'}
    with DOCTOR_LOCK:
        if generation == DOCTOR['generation']:
            DOCTOR['result'] = result
            DOCTOR['running'] = False


def cfg():
    try: return json.loads(CFG.read_text())
    except (OSError, ValueError): return {}


def check_required_key(key_name):
    """Check only whether a required key name exists; never read, log, or return key material."""
    config = cfg()
    raw_path = config.get('keys', '')
    if not isinstance(raw_path, str) or not raw_path.strip():
        return {'ok': False, 'status': 'not_configured', 'message': 'No prod.keys file is configured. Choose your prod.keys file in Setup first.'}
    path = Path(norm_keys_path(raw_path)).expanduser()
    if not path.is_file():
        return {'ok': False, 'status': 'missing_file', 'message': f'The configured prod.keys file cannot be found: {path}. Re-select it in Setup.'}
    if not os.access(path, os.R_OK):
        return {'ok': False, 'status': 'unreadable', 'message': 'The configured prod.keys file exists but Tomodachi Android cannot read it. Re-select the file and check its access permissions.'}
    value_state = 'missing'
    try:
        with path.open('r', encoding='utf-8-sig', errors='replace') as stream:
            for line in stream:
                parts = re.split('[=,]', line, maxsplit=1)
                if parts[0].strip().casefold() != key_name.casefold() or len(parts) != 2:
                    continue
                value = parts[1].strip()
                if not value:
                    value_state = 'empty'
                elif not re.fullmatch(r'[0-9a-fA-F]{32}', value):
                    value_state = 'malformed'
                else:
                    value_state = 'valid_format'
                break
    except OSError as error:
        return {'ok': False, 'status': 'unreadable', 'message': f'Could not read the configured prod.keys file: {error}'}
    if value_state == 'missing':
        return {'ok': False, 'status': 'key_missing', 'message': f'The configured prod.keys file does not contain {key_name}. Check that the selected file is the complete key set from your own console.'}
    if value_state == 'empty':
        return {'ok': False, 'status': 'key_empty', 'message': f'{key_name} is present but has no value. Check your own prod.keys file.'}
    if value_state == 'malformed':
        return {'ok': False, 'status': 'key_malformed', 'message': f'{key_name} is present, but its value is not a 32-character hexadecimal key. Check the integrity of your own prod.keys file.'}
    return {'ok': True, 'status': 'valid_format', 'message': f'{key_name} is present and has the expected text format. This cannot prove that its value matches the encrypted game files.'}


def job_env(prebuilt_env=None):
    """The base environment plus the .NET workaround the probe found, if any."""
    e = dict(ENV)
    e.update(prebuilt.env() if prebuilt_env is None else prebuilt_env)
    return e


UPD = {'t': 0, 'msg': 'not checked yet'}


def check_update():
    """Same download-and-verify as the launcher's, so the banner appears without restarting the app."""
    try:
        sys.path.insert(0, os.environ.get('NX2A_DIR', '/nx2a'))
        import launcher
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): got = launcher.update()
        UPD.update(t=time.time(), msg=(buf.getvalue().strip().splitlines() or ['up to date'])[-1])
        return got
    except Exception as e:
        UPD.update(t=time.time(), msg=f'update check failed: {e}'); return False


def sync_porter(force=False, log=print):
    """Serialize porter updates and remember the validated local tree for fast subsequent builds."""
    global PORTER_READY_SHA
    with PORTER_LOCK:
        ok, msg = porter_sync.sync(force=force, log=log)
        prebuilt.invalidate_key_cache()
        if ok and porter_sync.complete():
            PORTER_READY_SHA = porter_sync.commit()
        else:
            PORTER_READY_SHA = ''
        return ok, msg


def auto_porter():
    """Follows upstream's newest commit, but never swaps the porter while a job is running."""
    time.sleep(60)
    while True:
        try:
            if JOB['done']: sync_porter()
        except Exception as e: print('porter follow failed:', e, flush=True)
        time.sleep(6 * 3600)


def need_prebuilt(log=print):
    """Reuse the already validated phone-compatible .NET tool paths for this porter revision."""
    global PREBUILT_ENV_CACHE
    try:
        with PREBUILT_LOCK:
            sha = porter_sync.commit()
            cached = PREBUILT_ENV_CACHE.get(sha)
            if cached and Path(cached.get('NX2A_PREBUILT', '')).is_dir() and Path(cached.get('NX2A_PREBUILT_DOTNET', '')).is_file():
                return dict(cached)
            active = prebuilt.active()
            if not active:
                log('checking and installing ready-made .NET tools...')
                for line in prebuilt.install(): log(line)
                active = prebuilt.active()
            if not active:
                PREBUILT_ENV_CACHE.pop(sha, None)
                return {}
            env = {'NX2A_PREBUILT': active['dir'], 'NX2A_PREBUILT_DOTNET': active['wrapper']}
            PREBUILT_ENV_CACHE = {sha: env}
            return dict(env)
    except Exception as e:
        log(f'prebuilt tools failed: {e}')
        return {}


def need_dotnet(log=print):
    return need_prebuilt(log)   # reuse the validated tool paths; do not hash the full porter source tree again

def need_porter(log=print):
    global PORTER_READY_SHA
    try:
        with PORTER_LOCK:
            current = porter_sync.commit()
            if PORTER_READY_SHA and current == PORTER_READY_SHA and porter_sync.complete() and (REPO / 'porter' / 'cli.py').is_file():
                return True
            log('checking porter sources...')
            ok, msg = porter_sync.sync(log=log)
            prebuilt.invalidate_key_cache()
            log(msg)
            if not ok or not porter_sync.complete() or not (REPO / 'porter' / 'cli.py').is_file():
                PORTER_READY_SHA = ''
                log('porter is unavailable. Build startup has been stopped; no process will be launched.')
                return False
            PORTER_READY_SHA = porter_sync.commit()
            return True
    except Exception as e:
        PORTER_READY_SHA = ''
        log('porter sync failed: ' + str(e))
        return False


def porter(*args, timeout=120, sync=True):
    if job_active(): return '', 'A build task is running. Wait for it to finish before running porter checks.', 1
    # Read-only doctor must not contact GitHub or revalidate/repatch the full checkout.
    if sync:
        if not need_porter():
            raise RuntimeError('porter sources are unavailable; sync failed, so the command was not started')
    elif not porter_sync.complete() or not (REPO / 'porter' / 'cli.py').is_file():
        raise RuntimeError('porter is not installed yet; run Setup once before checking the environment')
    r = subprocess.run([sys.executable, '-m', 'porter', *args], cwd=REPO, env=job_env(), capture_output=True, text=True, timeout=timeout)
    return r.stdout, r.stderr, r.returncode


def norm_path(p):
    """/storage/emulated/0/x and /storage/self/primary/x are /sdcard/x here: the Android file picker and file managers show the first, but only /sdcard is visible inside the app's Ubuntu."""
    if isinstance(p, str):
        for pre in ('/storage/emulated/0', '/storage/self/primary', '/mnt/sdcard', '/sdcard0'):
            if p == pre or p.startswith(pre + '/'): return '/sdcard' + p[len(pre):]
    return p


def norm_keys_path(p):
    """Repair picker paths containing accidental edge whitespace in a directory component, but only when the cleaned file really exists."""
    p = norm_path(p)
    if not isinstance(p, str) or not p:
        return p
    cleaned = '/'.join(part.strip() for part in p.split('/'))
    if cleaned != p and os.path.isfile(cleaned):
        return cleaned
    return p


def adb_ready():
    """True when adb lists a device that is ready (wireless debugging to this phone is connected)."""
    try:
        out, _, _ = porter('devices', '--json', timeout=40)
        return any(d.get('state') == 'device' for d in json.loads(out))
    except (ValueError, OSError, subprocess.TimeoutExpired, AttributeError): return False


def build_update_pack_args(options, allowed_roots=None):
    """Build an update-only command using an existing data pack, never a base-game dump."""
    if not isinstance(options, dict):
        raise ValueError('Choose an existing Tomodachi data pack and its update NSP.')

    def shared_path(raw, label, want_dir):
        if not isinstance(raw, str) or not raw.strip():
            raise ValueError(f'Choose the {label}.')
        candidate = Path(norm_path(raw)).expanduser()
        if candidate.is_symlink():
            raise ValueError(f'The selected {label} cannot be a symbolic link.')
        try:
            resolved = candidate.resolve(strict=True)
        except OSError as error:
            raise ValueError(f'The selected {label} cannot be opened: {error}')
        roots = allowed_roots
        if roots is None:
            roots = []
            for raw_root in ('/sdcard', '/storage'):
                try:
                    root = Path(raw_root).resolve(strict=True)
                    if root.is_dir() and root not in roots:
                        roots.append(root)
                except OSError:
                    pass
        roots = [Path(root).resolve() for root in roots]
        if not any(resolved == root or root in resolved.parents for root in roots):
            raise ValueError(f'Choose the {label} from shared device storage or an SD card.')
        if want_dir and not resolved.is_dir():
            raise ValueError(f'The selected {label} is not a folder.')
        if not want_dir and not resolved.is_file():
            raise ValueError(f'The selected {label} is not a file.')
        return resolved

    pack = shared_path(options.get('data_pack'), 'existing data-pack folder', True)
    update = shared_path(options.get('update'), 'game update NSP', False)
    if update.suffix.lower() != '.nsp':
        raise ValueError('Choose the game update as an NSP file.')

    if not update_pack._has_basic_pack_manifest(pack):
        raise ValueError('This is not a completed Tomodachi Android data pack.')
    try:
        manifest = json.loads((pack / 'nx2a-data.json').read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise ValueError(f'The data-pack manifest could not be read: {error}')
    if manifest.get('package') != ANDROID_PACKAGE or str(manifest.get('title_id') or '').strip().upper() != TITLE_ID:
        raise ValueError('This data pack belongs to a different game or Android package.')
    if not update_pack._has_pack_manifest(pack):
        raise ValueError(
            'This data pack has no compatible update baseline. A fresh full port may create one; '
            'if its build log reports that baseline capture is unavailable for this game/layout, '
            'update-only reconstruction is not supported yet.'
        )

    config = cfg()
    raw_keys = config.get('keys', '')
    if not isinstance(raw_keys, str) or not raw_keys.strip():
        raise ValueError('Choose your prod.keys file in Setup before updating the game.')
    keys_candidate = Path(norm_keys_path(raw_keys)).expanduser()
    if keys_candidate.is_symlink():
        raise ValueError('The configured prod.keys path cannot be a symbolic link.')
    try:
        keys = keys_candidate.resolve(strict=True)
    except OSError as error:
        raise ValueError(f'The configured prod.keys file cannot be opened: {error}')
    if not keys.is_file() or not os.access(keys, os.R_OK):
        raise ValueError('The configured prod.keys file is missing or unreadable. Re-select it in Setup.')
    key_check = check_required_key('key_area_key_application_15')
    if not key_check.get('ok'):
        raise ValueError(key_check.get('message') or 'The configured prod.keys file is missing a required game key.')

    try:
        jobs = int(options.get('jobs') or 3)
    except (TypeError, ValueError):
        raise ValueError('Choose a valid build speed.')
    if jobs < 1 or jobs > 8:
        raise ValueError('Parallel jobs must be between 1 and 8.')

    script = HERE.parent / 'baseline' / 'update_pack.py'
    if not script.is_file():
        raise ValueError('The update tool is missing from this installation. Repair the build environment and try again.')
    return [
        sys.executable, str(script), '--data-pack', str(pack), '--update', str(update),
        '--keys', str(keys), '--jobs', str(jobs), '--progress', 'json',
    ]


def start_job(argv, kind='', options=None):
    """Returns at once: the preparation (porter sources, ready-made .NET tools: downloads that can take minutes) runs in the job's own thread, so the screen never waits on it."""
    command = list(argv)  # Capture the command before entering the worker closure.
    with LOCK:
        if not JOB['done']: return False
        CANCEL.clear()
        opts = options or {}
        task_name = 'Game data update' if kind == 'update' else 'Build'
        prep_stage = 'Preparing update environment' if kind == 'update' else 'Preparing port environment'
        JOB.update(p=None, lines=[f'{task_name} request accepted. Preparing the environment...'], done=False, code=None, failure='', kind=kind, stage=prep_stage, frac=None, seq=JOB['seq'] + 1, starting=True, started_at=time.time(), keep=bool(opts.get('keep_work')), fps60=bool(opts.get('fps60')), data_pack=str(opts.get('data_pack') or ''), out=str(opts.get('out') or ''), graphics_sr=bool(opts.get('graphics_sr', False)), graphics_sharpness=opts.get('graphics_sharpness', 0))

    def job_log(message):
        line = str(message)
        with LOCK:
            JOB['lines'].append(line)
            JOB['stage'] = line[:70]

    def run():
        try:
            if kind in ('port', 'tools', 'install', 'host', 'update'):
                job_log('Preparing porter sources...')
                if not need_porter(job_log): raise RuntimeError('porter installation or patch validation failed. See the porter sync messages above. The build was not started.')
            if CANCEL.is_set(): raise RuntimeError('Task cancelled during preparation. The porter process was not started.')
            if kind == 'repair':
                job_log('Checking upstream and updating the porter...')
                ok, msg = sync_porter(force=False, log=job_log)
                if not ok:
                    raise RuntimeError(msg)
                job_log(msg)
                with LOCK:
                    JOB['code'] = 0
                    JOB['starting'] = False
                    JOB['done'] = True
                return
            tool_env = {}
            if kind in ('port', 'tools', 'update'):
                job_log('Preparing ready-made .NET tools...'); tool_env = need_dotnet(job_log)   # the ready-made tools first: with them active the porter does not download the 1.5 GB .NET SDK
            if CANCEL.is_set(): raise RuntimeError('Task cancelled during preparation. The porter process was not started.')
            if kind != 'repair' and (not REPO.is_dir() or not (REPO / 'porter' / 'cli.py').is_file()):
                raise RuntimeError(f'porter directory is missing or incomplete: {REPO}. The build was not started.')
            command_to_run = list(command)
            if kind == 'port':
                if len(command_to_run) <= 4:
                    raise RuntimeError('Invalid porter command: the output folder argument is missing.')
                command_to_run[4] = stage_folder(command_to_run[4])
                if '--vulkan-driver' in command_to_run:
                    driver_index = command_to_run.index('--vulkan-driver')
                    if driver_index + 1 < len(command_to_run): command_to_run[driver_index + 1] = stage_driver(command_to_run[driver_index + 1])
            job_log('Starting the porter process...')
            if CANCEL.is_set(): raise RuntimeError('Task cancelled before the porter process started.')
            p = subprocess.Popen(command_to_run, cwd=(HERE.parent if kind == 'repair' else REPO), env=job_env(tool_env), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace', start_new_session=True)
        except Exception as e:
            with LOCK:
                JOB['lines'].append(f'could not start: {e}'); JOB['code'] = 1; JOB['failure'] = str(e); JOB['starting'] = False; JOB['done'] = True
            return
        with LOCK:
            JOB['p'] = p; JOB['starting'] = False
        if CANCEL.is_set():
            try: os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError: pass
        pump(p)

    def pump(p):
        # Do not wait forever for EOF on stdout. Some porter child processes can
        # inherit the pipe after the main porter has already exited successfully.
        # In that case the APK is complete, but a normal "for line in stdout"
        # loop never ends and the UI remains stuck at 99%.
        pending = ''
        fd = p.stdout.fileno()

        def record(ln):
            ln = ln.rstrip('\r')
            JOB['lines'].append(ln)
            try:
                if ln.startswith('{'):
                    ev = json.loads(ln)
                    if ev.get('ev') == 'stage':
                        JOB['stage'] = f"{ev.get('k')}/{ev.get('n')} {ev.get('name')}"
                        JOB['frac'] = None
                    elif ev.get('ev') == 'progress' and ev.get('frac') is not None:
                        JOB['frac'] = ev['frac']
                elif ln.strip():
                    JOB['stage'] = ln.strip()[:70]
            except ValueError:
                pass

        while True:
            readable, _, _ = select.select([fd], [], [], 0.25)
            if readable:
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                pending += chunk.decode('utf-8', errors='replace')
                while '\n' in pending:
                    ln, pending = pending.split('\n', 1)
                    record(ln)
            elif p.poll() is not None:
                # The main process is gone and no more output is immediately
                # available. Do not let an inherited child pipe hold completion.
                break
        if pending:
            record(pending)
        try:
            p.stdout.close()
        except Exception:
            pass
        JOB['code'] = p.wait()
        if JOB['code'] != 0:
            failure_line = next((line for line in reversed(JOB['lines']) if any(term in line.lower() for term in ('[red]', 'traceback', 'exception', 'error:', 'failed:', 'could not start'))), '')
            JOB['failure'] = failure_line[-220:] if failure_line else f"Process exited with code {JOB['code']}; see the retained build output for details."
        if JOB['kind'] == 'tools' and JOB['code'] == 0:
            try:
                JOB['lines'].append('Phone-ready .NET tools: ' + (prebuilt.state() if prebuilt.active() else 'not active; porter-managed fallback remains available'))
            except Exception as e:
                JOB['lines'].append(f'.NET status check skipped: {e}')
        if JOB['kind'] == 'port':
            try:
                txt = '\n'.join(l for l in JOB['lines'] if l.startswith('{"ev": "say"'))
                if JOB.get('fps60') and JOB['code'] == 0 and ('keeps its own frame rate' in txt or 'cannot be applied' in txt):
                    JOB['lines'].append('NOTE: 60 fps was NOT applied to this port: there is no community 60 fps config (FPSLocker-Warehouse) for this exact game version, or it could not be used. The game keeps its own frame rate (see the "60 fps" line above).')
                red = ([l for l in txt.splitlines() if '[RED]' in l] or [''])[-1]   # the failure itself: only a failed on-device step is an adb matter (a host build or a shader error is not)
                devfail = any(k in red for k in ('Oodle decoder', 'on the device', 'captured only', 'GLSLC capture', 'adb'))
                if devfail and JOB['code'] != 0 and ('to push' in txt or 'exit 139' in '\n'.join(JOB['lines'])):
                    JOB['lines'].append('HINT: adb is connected (the game was sent to the phone) but the game crashed there. Send the last lines above. If a line says "[RED] main build ... is not the tested ..." the port used a game version the profile has no fixes for: put the game\'s update NSP (the version named after "tested on") in the same folder as the base game and port again.')
                elif devfail and JOB['code'] != 0:
                    JOB['lines'].append('HINT: this game\'s shaders need a device connected over adb. Pair the phone through its Wireless debugging settings before retrying. The finished APK can still be installed from the Build screen, and Shizuku can transfer the data pack.')
            except Exception: pass
        if JOB['kind'] == 'port' and JOB['code'] == 0:
            try:
                raw_out = JOB.get('out') or cfg().get('out') or str(DEFAULT_OUT)
                output_dir = Path(raw_out).expanduser()
                if not output_dir.is_absolute(): output_dir = REPO / output_dir
                output_dir = output_dir.resolve()
                started_at = float(JOB.get('started_at') or 0)
                candidates = []
                for data_dir in output_dir.iterdir():
                    if not data_dir.is_dir() or data_dir.is_symlink(): continue
                    marker = data_dir / 'nx2a-data.json'
                    if marker.is_symlink() or not marker.is_file(): continue
                    try:
                        metadata = json.loads(marker.read_text(encoding='utf-8'))
                        stamp = max(data_dir.stat().st_mtime, marker.stat().st_mtime)
                    except (OSError, ValueError):
                        continue
                    if metadata.get('package') == ANDROID_PACKAGE and stamp >= started_at - 5:
                        candidates.append((stamp, data_dir))
                if not candidates:
                    JOB['lines'].append('Graphics defaults were not applied automatically because the new data pack could not be located. Open Graphics and apply them to the finished pack.')
                else:
                    _, data_dir = max(candidates, key=lambda item: item[0])
                    result = configure_graphics_settings(
                        str(data_dir), bool(JOB.get('graphics_sr', False)),
                        int(JOB.get('graphics_sharpness', 0)), allowed_roots=[output_dir])
                    JOB['lines'].append('Graphics defaults saved to the new data pack. Copy the updated pack to the game to apply them.')
            except Exception as error:
                JOB['lines'].append(f'Graphics defaults could not be applied automatically: {error}. Open Graphics to apply them to the finished pack.')
        if JOB['kind'] == 'port' and JOB['code'] == 0:
            # clean_work protects every discovered APK and completed data pack,
            # including outputs configured inside the build directory.
            if JOB.get('keep'):
                JOB['lines'].append('Port completed. Working files were kept as requested; APK and data outputs are preserved.')
            else:
                try:
                    freed = clean_work()
                    JOB['lines'].append(f'Port completed. Temporary build files cleaned ({freed / (1024 * 1024):.1f} MiB freed). Finished APK and data outputs were preserved.')
                except Exception as e:
                    JOB['lines'].append(f'Port completed. Automatic cleanup was skipped: {e}. Finished outputs were left untouched.')
        JOB['done'] = True
    threading.Thread(target=run, daemon=True).start()
    return True


def rm_tree(p):
    """rmtree that also removes read-only files and folders (game extractions often are): the owner may delete them once it makes them writable. Returns the first error or ''."""
    import shutil, stat
    errs = []
    def fix(func, path, exc_info):
        try:
            os.chmod(os.path.dirname(path) or '.', 0o700); os.chmod(path, 0o700) if not os.path.islink(path) else None
            func(path)
        except OSError as e: errs.append(f'{path}: {e}')
    shutil.rmtree(p, onerror=fix)
    return errs[0] if errs else ''


def build_dirs():
    return [d for d in GAMES.glob('*/*_build') if d.is_dir() and not d.is_symlink()]


def finished_outputs(d):
    """Find completed artifacts that may have been configured inside a porter work folder."""
    found = set()
    try:
        found.update(_clean_path(p) for p in d.rglob('*.apk'))
        found.update(_clean_path(p.parent) for p in d.rglob('nx2a-data.json')
                     if p.parent.is_dir())
    except OSError:
        pass
    return found


def dir_size(d):
    n = 0
    for root, _, files in os.walk(d):
        for f in files:
            try: n += os.lstat(os.path.join(root, f)).st_size
            except OSError: pass
    return n


def _clean_path(raw):
    """Normalize a porter result path. Relative output paths are relative to the porter process cwd (REPO)."""
    p = Path(str(raw)).expanduser()
    if not p.is_absolute(): p = REPO / p
    return Path(os.path.abspath(str(p)))


def _within(parent, child):
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def _remove_work_entry(p):
    """Remove one work entry without following a symlink."""
    if p.is_symlink() or p.is_file():
        size = p.lstat().st_size
        p.unlink()
        return size
    size = dir_size(p)
    err = rm_tree(p)
    if err: raise OSError(err)
    return size


def clean_work(keep_paths=()):
    """Remove temporary contents of porter *_build folders while preserving completed APKs and data packs.

    A final APK or -data folder can be configured inside the work folder itself. Removing the
    entire *_build directory in that case either destroys the finished output or forces us to
    keep every temporary file. Prune around the exact output paths instead.
    """
    protected = set()
    for raw in keep_paths:
        if not raw: continue
        p = _clean_path(raw)
        if p.exists() or p.is_symlink(): protected.add(p)

    # Manual cleanup has no current job result to pass in. Discover completed outputs too,
    # so the same safety guarantee applies to the "Delete working files" button.
    for d in build_dirs():
        try:
            protected.update(_clean_path(p) for p in d.rglob('*.apk'))
            protected.update(_clean_path(p.parent) for p in d.rglob('nx2a-data.json')
                             if p.parent.is_dir())
        except OSError:
            pass

    freed = 0
    for d in build_dirs():
        root = _clean_path(d)
        keep_inside = [p for p in protected if _within(root, p)]
        if not keep_inside:
            freed += _remove_work_entry(d)
            continue

        def prune(folder):
            nonlocal freed
            for child in list(folder.iterdir()):
                cp = _clean_path(child)
                descendants = [p for p in keep_inside if _within(cp, p)]
                if not descendants:
                    freed += _remove_work_entry(child)
                elif child.is_dir() and not child.is_symlink() and cp not in descendants:
                    prune(child)

        prune(d)
    return freed

def work_inventory():
    """Separate disposable build work from final APK/data outputs in the same folder."""
    working = outputs_size = 0
    dirs = build_dirs()
    outputs_all = set()
    for d in dirs:
        outputs = finished_outputs(d)
        outputs_all.update(outputs)
        working += _work_size_without(d, outputs)
    # Do not double-count a file if a future output layout nests it inside a data pack.
    roots = [p for p in outputs_all if not any(p != q and _within(q, p) for q in outputs_all)]
    outputs_size = sum(_entry_size(p) for p in roots)
    return {'bytes': working, 'outputs_bytes': outputs_size, 'outputs': sorted(p.name for p in roots),
            'dirs': [d.name for d in dirs]}


def _entry_size(p):
    try:
        return p.lstat().st_size if p.is_symlink() or p.is_file() else dir_size(p)
    except OSError:
        return 0


def _work_size_without(p, protected):
    path = _clean_path(p)
    if path in protected: return 0
    nested = [x for x in protected if _within(path, x)]
    if not nested: return _entry_size(p)
    if p.is_dir() and not p.is_symlink():
        return sum(_work_size_without(child, protected) for child in p.iterdir())
    return 0


PROTECTED = None


def remove_paths(paths):
    """Delete files and folders chosen in the file manager. Only under the private storage (/root), the internal storage (/sdcard) and SD cards (/storage/<id>); never the
    storage roots, the porter, the tools or the app's own settings. A symlink is removed itself, never what it points to. Returns [(path, 'ok' | error)]."""
    import shutil
    global PROTECTED
    if PROTECTED is None:
        PROTECTED = {Path(x) for x in ('/', '/root', '/sdcard', '/storage', '/root/.config', '/root/games', '/root/prebuilt', '/root/.config/nx2android', '/nx2a')} | {REPO, REPO.parent}
    out = []
    for raw in paths:
        p = Path(os.path.abspath(str(raw)))   # tidies .. and double slashes, does not follow a final symlink
        # Resolve parent symlinks so deletion cannot be redirected outside allowed storage.
        p = Path(os.path.realpath(str(p.parent))) / p.name if p.name else p
        s = str(p)
        if not s.startswith(('/root/', '/sdcard/', '/storage/')) or p in PROTECTED or (s.startswith('/storage/') and (len(p.parts) < 4 or s.startswith(('/storage/emulated/0/Android', '/storage/self')) and len(p.parts) < 5)) or s in ('/storage/emulated/0', '/storage/emulated/legacy'):
            out.append((s, 'not allowed')); continue
        if any(p == q or q in p.parents for q in (REPO, Path('/root/prebuilt'), Path('/root/.config/nx2android'))):
            out.append((s, 'part of the app: use Update / repair instead')); continue
        try:
            if p.is_symlink() or p.is_file(): p.unlink()
            elif p.is_dir():
                err = rm_tree(p)
                if err: out.append((s, err)); continue
            else: out.append((s, 'not found')); continue
            out.append((s, 'ok'))
        except OSError as e: out.append((s, str(e)))
    return out


def stage_folder(folder):
    """Link shared-storage game dumps into internal storage, reusing unchanged staging links."""
    p = Path(folder)
    if not str(p).startswith(('/sdcard', '/storage')): return str(p)
    slug = re.sub(r'[^A-Za-z0-9._-]+', '_', p.name) or 'game'
    source_id = hashlib.sha256(str(p.resolve()).encode('utf-8')).hexdigest()[:10]
    d = GAMES / f'{slug}-{source_id}'
    if d.is_symlink() or (d.exists() and not d.is_dir()):
        raise ValueError(f'the internal staging folder is not a real directory: {d}')
    d.mkdir(parents=True, exist_ok=True)

    expected = {}
    for source in p.iterdir():
        if source.suffix.lower() in GAME_EXT and (source.is_file() or source.is_symlink()):
            expected[source.name] = source

    # Keep valid links in place. Recreating them on every inspection and build
    # adds avoidable filesystem work and can briefly leave the staging tree empty.
    for existing in d.iterdir():
        if not existing.is_symlink() or existing.suffix.lower() not in GAME_EXT:
            continue
        source = expected.get(existing.name)
        try:
            unchanged = source is not None and existing.resolve(strict=False) == source.resolve(strict=False)
        except OSError:
            unchanged = False
        if not unchanged:
            existing.unlink()

    for name, source in expected.items():
        target = d / name
        if target.is_symlink():
            try:
                if target.resolve(strict=False) == source.resolve(strict=False):
                    continue
            except OSError:
                pass
            target.unlink()
        elif target.exists():
            raise ValueError(f'the internal staging path is occupied by a non-link: {target}')
        target.symlink_to(source)
    return str(d)


def stage_driver(path):
    """A custom Vulkan driver (Turnip and the like) for --vulkan-driver: a .so, or a .zip that holds one. Copied to internal storage; checked to be an arm64 ELF library."""
    import shutil, zipfile
    p = Path(path.strip()).expanduser()
    if not p.is_file(): raise ValueError(f'driver not found: {p}')
    if p.stat().st_size > 100 * 1024 * 1024: raise ValueError('driver file exceeds the 100 MB safety limit')
    d = GAMES / '_drivers'; d.mkdir(parents=True, exist_ok=True)
    if p.suffix.lower() == '.zip':
        with zipfile.ZipFile(p) as z:
            matches = [i for i in z.infolist() if i.filename.lower().endswith('.so') and not i.is_dir()]
            names = [i.filename for i in matches]
            if not names: raise ValueError(f'{p.name}: no .so library inside the zip')
            if len(names) > 1: raise ValueError(f'{p.name}: more than one .so inside ({", ".join(Path(n).name for n in names[:4])}); extract the driver and pick the .so')
            info = matches[0]
            if info.file_size <= 0 or info.file_size > 100 * 1024 * 1024:
                raise ValueError('driver library inside the archive exceeds the 100 MB safety limit')
            if info.compress_size and info.file_size / info.compress_size > 200:
                raise ValueError('driver archive has an unsafe compression ratio')
            out = d / Path(names[0]).name
            with z.open(info) as r, open(out, 'wb') as f: shutil.copyfileobj(r, f)
    elif p.suffix.lower() == '.so':
        out = d / p.name
        if p.resolve() != out.resolve(): shutil.copyfile(p, out)
    else: raise ValueError('the driver must be a .so file (or a .zip that holds one)')
    h = out.read_bytes()[:20]
    if h[:4] != b'\x7fELF' or h[4] != 2 or int.from_bytes(h[18:20], 'little') != 183:
        if p.resolve() != out.resolve(): out.unlink()
        raise ValueError(f'{out.name} is not an arm64 (64-bit ARM) library')
    return str(out)


def check_game_folder(folder):
    folder = (folder or '').strip()
    if not folder: raise ValueError('Choose the game folder first on the Build screen.')
    p = Path(folder)
    if not p.is_dir():
        hint = ' The SD card needs the newest APK (Releases, latest) so the app can see it.' if folder.startswith('/storage/') and not folder.startswith('/storage/emulated') else ''
        raise ValueError(f'Folder not found: {folder}.{hint}')
    if not any(f.suffix.lower() in GAME_EXT for f in p.iterdir() if f.is_file() or f.is_symlink()):
        raise ValueError(f'No game files (.nsp .xci .nsz .xcz) directly inside {folder}. Pick the folder that holds them, not a folder above it.')
    return folder


def build_port_args(o):
    folder = check_game_folder(o.get('folder'))
    key = str(Path(folder).resolve())
    info = DRIVER_INSPECTIONS.get(key)
    signature = folder_signature(folder)
    if not is_supported_title(info):
        raise ValueError(mismatch_message(info))
    if DRIVER_INSPECTION_SIGNATURES.get(key) != signature:
        DRIVER_INSPECTIONS.pop(key, None)
        DRIVER_INSPECTION_SIGNATURES.pop(key, None)
        raise ValueError('The selected game files changed after inspection. Inspect the Tomodachi dump again before building.')
    # Inspect and port the same internal symlink staging directory. The porter
    # creates temporary build files beside its input, which must not live on
    # Android's restricted shared-storage filesystem.
    staged_folder = stage_folder(folder)
    o = dict(o, folder=staged_folder)
    a = ['port', o['folder'], '--progress', 'json']
    configured_keys = cfg().get('keys', '')
    if configured_keys:
        a += ['--keys', norm_keys_path(configured_keys)]
    out = o.get('out') or ('' if cfg().get('out') else DEFAULT_OUT)
    if out: a += ['-o', out]
    a += ['--app-name', GAME_NAME, '--package', ANDROID_PACKAGE]
    if o.get('language'): a += ['-l', o['language']]
    for flag in ('touch', 'fps60', 'install', 'replace_signer'):
        if o.get(flag): a.append('--' + flag.replace('_', '-'))
    if o.get('jobs'): a += ['--jobs', str(min(8, max(1, int(o['jobs']))))]
    driver = str(o.get('vulkan_driver') or '').strip()
    if driver == 'auto':
        # Keep the inspected result from the original shared-storage folder.
        # o['folder'] is now the internal staging link directory, so looking up
        # the inspection cache with it silently lost the detected Adreno GPU.
        driver = auto_driver_for_game(info).get('driver', '')
    if driver and driver != 'system':
        source = Path(norm_path(driver)).expanduser().resolve()
        staged_root = (GAMES / '_drivers').resolve()
        if source.suffix.lower() == '.zip' or (source.is_file() and staged_root not in source.parents and source != staged_root):
            driver = stage_driver(str(source))
        elif source.suffix.lower() == '.so':
            with source.open('rb') as stream: header = stream.read(20)
            if len(header) < 20 or header[:4] != b'\x7fELF' or header[4] != 2 or int.from_bytes(header[18:20], 'little') != 183:
                raise ValueError('Selected Vulkan driver is not an arm64 ELF library.')
            driver = str(source)
        else:
            raise ValueError('Choose an arm64 .so or a .zip containing one Vulkan driver.')
    if driver: a += ['--vulkan-driver', driver]
    return a


def device_graphics_info():
    gpu = str(os.environ.get('NX2A_DEVICE_GPU') or '').strip()
    soc = str(os.environ.get('NX2A_DEVICE_SOC') or '').strip()
    model = str(os.environ.get('NX2A_DEVICE_MODEL') or '').strip()
    m = re.search(r'Adreno\s*(?:\(TM\)\s*)?(\d{3,4})', gpu, re.I)
    number = int(m.group(1)) if m else 0
    family = f'Adreno {number // 100}xx' if number else ('Mali' if 'mali' in gpu.lower() else 'unknown')
    return {'gpu': gpu or 'Not detected', 'family': family, 'soc': soc or 'Not reported',
            'model': model or 'Android device', 'android_api': os.environ.get('NX2A_ANDROID_API', ''),
            'abi': os.environ.get('NX2A_DEVICE_ABI', ''), 'turnip_supported': 600 <= number < 800}


def driver_catalog(force=False):
    """Verified community Vulkan builds. System/vendor drivers are listed separately, never downloaded here."""
    now = time.time()
    if not force and DRIVER_CATALOG_CACHE['release'] and now - DRIVER_CATALOG_CACHE['at'] < 900:
        return DRIVER_CATALOG_CACHE['release']
    sources = [
        ('TomerGamerTV/adreno-vulkan-drivers',
         'https://api.github.com/repos/TomerGamerTV/adreno-vulkan-drivers/releases?per_page=10'),
        ('K11MCH1/AdrenoToolsDrivers',
         'https://api.github.com/repos/K11MCH1/AdrenoToolsDrivers/releases?per_page=30'),
    ]
    assets, raw_assets, errors = [], {}, []
    device = device_graphics_info()
    family = device.get('family', 'unknown')
    for source, api_url in sources:
        request = urllib.request.Request(api_url, headers={
            'Accept': 'application/vnd.github+json', 'User-Agent': 'nx2android-driver-manager'})
        try:
            with urllib.request.urlopen(request, timeout=18) as response:
                releases = json.loads(response.read(6 * 1024 * 1024).decode('utf-8'))
            if not isinstance(releases, list): releases = [releases]
            for release in releases:
                tag = str(release.get('tag_name') or '')
                for asset in release.get('assets', []):
                    name = str(asset.get('name') or '')
                    digest = str(asset.get('digest') or '')
                    low = name.lower()
                    # Only Turnip archives with a GitHub-published SHA-256 are installable.
                    if not low.endswith('.zip') or 'turnip' not in low or not digest.startswith('sha256:'):
                        continue
                    if 'a8xx' in low or 'adreno 8' in low:
                        continue
                    if family not in ('Adreno 6xx', 'Adreno 7xx', 'unknown'):
                        continue
                    item = {'id': int(asset['id']), 'name': name, 'size': int(asset.get('size') or 0),
                            'sha256': digest.split(':', 1)[1], 'downloads': int(asset.get('download_count') or 0),
                            'source': source, 'release': tag,
                            'published_at': str(release.get('published_at') or '')}
                    if item['size'] <= 0 or item['size'] > 100 * 1024 * 1024: continue
                    assets.append(item)
                    raw_assets[str(item['id'])] = {
                        'asset': asset, 'source': source, 'release': release,
                        'prefix': 'https://github.com/' + source + '/releases/download/'}
        except Exception as error:
            errors.append(source + ': ' + str(error))
    # Newest first, stable releases ahead of release candidates/experimental builds.
    # Sort newest first, then make stable releases outrank experimental/RC builds
    # without losing publication order within either group.
    assets.sort(key=lambda x: x['published_at'], reverse=True)
    assets.sort(key=lambda x: ('rc' in x['release'].lower() or 'experimental' in x['name'].lower()))
    recommended = next((x for x in assets
                        if x['source'] == 'TomerGamerTV/adreno-vulkan-drivers'
                        and 'experimental' not in x['name'].lower()), None)
    result = {'ok': bool(assets), 'source': 'Verified community Turnip catalogues',
              'release': assets[0]['release'] if assets else '',
              'support': 'Turnip builds are for compatible Adreno GPUs. Mali and PowerVR should use the Android vendor Vulkan driver.',
              'drivers': assets[:80], 'recommended_asset_id': recommended['id'] if recommended else None,
              'device': device, 'errors': errors}
    DRIVER_CATALOG_CACHE.update(at=now, release=result, raw=raw_assets, error='; '.join(errors))
    return result


def download_catalog_driver(asset_id):
    device = device_graphics_info()
    if device.get('family') not in ('unknown', 'Adreno 6xx', 'Adreno 7xx'):
        raise ValueError(f'No verified Turnip build is available for {device.get("gpu", "this GPU")}. Keep the Android vendor Vulkan driver.')
    catalog = driver_catalog()
    raw_assets = DRIVER_CATALOG_CACHE.get('raw') or {}
    entry = raw_assets.get(str(asset_id))
    if not catalog.get('ok') or not entry:
        raise ValueError('That driver is not in the verified catalogue. Refresh the list and try again.')
    asset = entry['asset']
    source = entry['source']
    name = str(asset.get('name') or '')
    url = str(asset.get('browser_download_url') or '')
    digest = str(asset.get('digest') or '')
    size = int(asset.get('size') or 0)
    prefix = entry['prefix']
    if not name.lower().endswith('.zip') or 'turnip' not in name.lower() or not url.startswith(prefix) or not digest.startswith('sha256:'):
        raise ValueError('The catalogue entry is missing a trusted download URL or SHA-256 digest.')
    if size <= 0 or size > 100 * 1024 * 1024:
        raise ValueError('The driver archive size is outside the allowed 1–100 MB range.')
    root = GAMES / '_drivers' / 'downloads'
    root.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r'[^A-Za-z0-9._-]', '_', source.replace('/', '_') + '_' + name)
    temp = root / (safe_name + '.part')
    final = root / safe_name
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'nx2android-driver-manager'})
        h = hashlib.sha256()
        total = 0
        with urllib.request.urlopen(req, timeout=90) as response, temp.open('wb') as stream:
            while True:
                block = response.read(1024 * 1024)
                if not block: break
                total += len(block)
                if total > size or total > 100 * 1024 * 1024:
                    raise ValueError('The downloaded driver archive exceeded its published size.')
                h.update(block)
                stream.write(block)
        if total != size or h.hexdigest().lower() != digest.split(':', 1)[1].lower():
            raise ValueError('Driver archive verification failed. The file was not installed.')
        temp.replace(final)
        staged = stage_driver(str(final))
        from porter import config as porter_config
        porter_config.set_value('turnip', staged)
        return {'ok': True, 'path': staged, 'name': name, 'source': source,
                'sha256': h.hexdigest(),
                'message': 'Driver downloaded, SHA-256 verified, and saved as the Turnip default.'}
    finally:
        for item in (temp, final):
            try: item.unlink()
            except OSError: pass


def auto_install_driver():
    """Install the catalogue's verified recommended Turnip build for supported Adreno devices."""
    device = device_graphics_info()
    if device.get('family') not in ('Adreno 6xx', 'Adreno 7xx'):
        return {'ok': False, 'skipped': True,
                'message': 'No generic external driver is safe to install for this GPU. Android vendor Vulkan remains the recommended driver.'}
    configured = str(cfg().get('turnip') or '').strip()
    if configured and Path(configured).is_file():
        return {'ok': True, 'already_installed': True, 'path': configured,
                'message': 'A Turnip driver is already installed. Auto will select it for this Tomodachi Life build on the supported Adreno GPU.'}
    catalog = driver_catalog()
    asset_id = catalog.get('recommended_asset_id')
    if not asset_id:
        return {'ok': False, 'message': 'No verified recommended Turnip build is available right now.'}
    result = download_catalog_driver(asset_id)
    result['message'] = 'Recommended Turnip driver installed and verified. Auto will select it for this Tomodachi Life build on the supported Adreno GPU.'
    return result

def profile_vulkan_driver(info):
    profile_id = str(info.get('profile') or '')
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,80}', profile_id): return ''
    path = REPO / 'nxnative' / 'dm' / 'games' / profile_id / 'android.tsv'
    try:
        for line in path.read_text(encoding='utf-8', errors='replace').splitlines():
            if not line or line.lstrip().startswith('#'): continue
            fields = line.split('\t', 1)
            if len(fields) == 2 and fields[0].strip() == 'vulkan_driver':
                return fields[1].strip().lower()
    except OSError:
        pass
    return ''


def auto_driver_for_game(info):
    if not isinstance(info, dict):
        return {'driver': '', 'auto_install_turnip': False,
                'reason': 'No inspected game profile. Android system Vulkan remains the safe default.'}
    device = device_graphics_info()
    configured = str(cfg().get('turnip') or '').strip()
    installed = Path(configured).is_file() if configured else False
    title_id = str(info.get('title_id') or '').upper()
    family = device.get('family')
    # The current verified community catalogue covers Adreno 6xx/7xx. Do not
    # guess compatibility for Adreno 8xx or non-Adreno GPUs.
    supported_adreno = family in ('Adreno 6xx', 'Adreno 7xx')
    if title_id == '010051F0207B2000' and supported_adreno:
        if installed:
            return {'driver': configured, 'auto_install_turnip': False,
                    'reason': f'{family} detected. The verified Turnip driver is selected automatically for Tomodachi Life.'}
        return {'driver': '', 'auto_install_turnip': True,
                'reason': f'{family} detected. Tomodachi Android will install a checksum-verified Turnip build before porting, then use Android system Vulkan if no compatible build is available.'}
    return {'driver': '', 'auto_install_turnip': False,
            'reason': 'This GPU is outside the verified Turnip range. Keep Android system Vulkan.'}


def driver_inventory():
    """List Android's system Vulkan option and verified arm64 libraries already present in app-managed storage."""
    configured = str(cfg().get('turnip') or '').strip()
    roots = [GAMES / '_drivers', REPO / 'tools' / 'turnip', CFG.parent / 'toolchains' / 'turnip']
    candidates = [Path(configured).expanduser()] if configured else []
    for root in roots:
        try:
            if root.is_dir(): candidates.extend(root.rglob('*.so'))
        except OSError:
            pass
    drivers, seen = [], set()
    for path in candidates:
        try:
            path = path.resolve()
            if path in seen or not path.is_file() or path.suffix.lower() != '.so': continue
            with path.open('rb') as stream: header = stream.read(20)
            if len(header) < 20 or header[:4] != b'\x7fELF' or header[4] != 2 or int.from_bytes(header[18:20], 'little') != 183: continue
            seen.add(path)
            drivers.append({'name': path.name, 'path': str(path), 'kind': 'turnip' if path.name in ('libvulkan_freedreno.so', 'vulkan.turnip.so') else 'custom'})
        except OSError:
            continue
    drivers.sort(key=lambda item: (item['kind'] != 'turnip', item['name'].lower(), item['path']))
    turnip = next((d['path'] for d in drivers if d['path'] == configured), next((d['path'] for d in drivers if d['kind'] == 'turnip'), ''))
    return {'drivers': drivers, 'turnip_path': turnip, 'turnip_available': bool(turnip),
            'system': {'name': 'Android system Vulkan', 'available': True}, 'device': device_graphics_info()}


def last_build_log():
    """The newest build log of a port that just ran: what failed is in there, the job output only says which stage."""
    best = None
    for pat in (str(GAMES / '*' / '*_build' / 'logs' / '*.log'), '/sdcard/Switch/**/*_build/logs/*.log'):
        for f in glob.glob(pat, recursive=True):
            try: m = os.path.getmtime(f)
            except OSError: continue
            if not best or m > best[0]: best = (m, f)
    if not best or time.time() - best[0] > 900: return {}
    lines = Path(best[1]).read_text(errors='replace').splitlines()[-60:]
    return {'file': best[1], 'tail': '\n'.join(l[:300] for l in lines)}


def recent_outputs():
    """List finished APKs and their matching data packs from the configured output folder."""
    out = Path(cfg().get('out') or DEFAULT_OUT).expanduser()
    if not out.is_absolute(): out = REPO / out
    out = out.resolve()
    items = []
    try:
        for apk in out.glob('*.apk'):
            if not apk.is_file(): continue
            data = out / (apk.stem + '-data')
            marker = data / 'nx2a-data.json'
            has_data = data.is_dir() and marker.is_file()
            try: stamp = max(apk.stat().st_mtime, data.stat().st_mtime if has_data else 0)
            except OSError: stamp = apk.stat().st_mtime
            items.append({'name': apk.stem, 'apk': str(apk), 'data': str(data) if has_data else '',
                          'apk_bytes': apk.stat().st_size, 'data_bytes': dir_size(data) if has_data else 0,
                          'modified': int(stamp)})
    except OSError:
        pass
    items.sort(key=lambda x: x['modified'], reverse=True)
    return {'folder': str(out), 'items': items[:20]}


def ver(d):
    try: return int(json.loads((d / 'payload.json').read_text())['version'])
    except Exception: return -1


def configure_graphics_settings(raw_path, sr, sharpness, allowed_roots=None):
    """Save FSR 1 EASU enablement and the planned RCAS sharpness preference."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError('Choose the Tomodachi data-pack folder first.')
    if not isinstance(sr, bool):
        raise ValueError('The upscaler setting must be enabled or disabled.')
    if isinstance(sharpness, bool) or not isinstance(sharpness, int) or sharpness not in (0, 25, 50, 75, 100):
        raise ValueError('Sharpness must be 0, 25, 50, 75 or 100.')

    candidate = Path(norm_path(raw_path)).expanduser()
    try:
        data_dir = candidate.resolve(strict=True)
    except OSError as error:
        raise ValueError(f'The selected data-pack folder cannot be opened: {error}')
    if not data_dir.is_dir():
        raise ValueError('The selected path is not a folder.')

    roots = allowed_roots
    if roots is None:
        roots = []
        for raw_root in ('/sdcard', '/storage'):
            try:
                root = Path(raw_root).resolve(strict=True)
                if root.is_dir() and root not in roots:
                    roots.append(root)
            except OSError:
                pass
    roots = [Path(root).resolve() for root in roots]
    if not any(data_dir == root or root in data_dir.parents for root in roots):
        raise ValueError('Choose a data-pack folder on shared device storage or an SD card.')

    manifest = data_dir / 'nx2a-data.json'
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError('This folder is not a Tomodachi data pack: nx2a-data.json is missing.')
    try:
        metadata = json.loads(manifest.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise ValueError(f'The data-pack manifest could not be read: {error}')
    if not isinstance(metadata, dict) or metadata.get('package') != ANDROID_PACKAGE:
        raise ValueError('This data pack does not belong to the supported Tomodachi Life Android package.')

    settings_file = data_dir / 'settings.txt'
    if settings_file.is_symlink() or (settings_file.exists() and not settings_file.is_file()):
        raise ValueError('settings.txt is not a regular file. Refusing to replace it.')
    if settings_file.exists() and settings_file.stat().st_size > 1024 * 1024:
        raise ValueError('settings.txt is unexpectedly large. Refusing to rewrite it.')
    try:
        previous = settings_file.read_text(encoding='utf-8') if settings_file.exists() else ''
    except (OSError, UnicodeError) as error:
        raise ValueError(f'settings.txt could not be read: {error}')

    rows = [line for line in previous.splitlines()
            if not re.match(r'^\s*(?:sr|sharpness)\s*=', line)]
    rows.extend((f'sr={1 if sr else 0}', f'sharpness={sharpness}'))
    updated = '\n'.join(rows).rstrip('\n') + '\n'
    if updated == previous:
        return {'ok': True, 'changed': False, 'message': 'Graphics preferences are already saved.',
                'path': str(settings_file)}

    temp_file = data_dir / '.settings.txt.nx2a.tmp'
    if temp_file.is_symlink() or (temp_file.exists() and not temp_file.is_file()):
        raise ValueError('A temporary settings file already exists and is not a regular file.')
    if temp_file.exists():
        temp_file.unlink()
    mode = (settings_file.stat().st_mode & 0o777) if settings_file.exists() else 0o600
    try:
        with temp_file.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(updated)
        os.chmod(temp_file, mode)
        os.replace(temp_file, settings_file)
    except OSError as error:
        try:
            temp_file.unlink()
        except OSError:
            pass
        raise ValueError(f'Could not save graphics preferences: {error}')
    return {'ok': True, 'changed': True,
            'message': ('FSR 1 EASU enabled. RCAS sharpness is saved for the next renderer stage.' if sr else 'FSR 1 EASU disabled. Native presentation will be used.'),
            'path': str(settings_file)}


def configure_renderer_diagnostics(raw_path, enabled, allowed_roots=None):
    """Safely add or remove Vulkan pass-map and NVN timestamp-caller diagnostics."""
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError('Choose the Tomodachi data-pack folder first.')
    if not isinstance(enabled, bool):
        raise ValueError('The renderer capture setting must be enabled or disabled.')
    candidate = Path(norm_path(raw_path)).expanduser()
    try:
        data_dir = candidate.resolve(strict=True)
    except OSError as error:
        raise ValueError(f'The selected data-pack folder cannot be opened: {error}')
    if not data_dir.is_dir():
        raise ValueError('The selected path is not a folder.')

    roots = allowed_roots
    if roots is None:
        roots = []
        for raw_root in ('/sdcard', '/storage'):
            try:
                root = Path(raw_root).resolve(strict=True)
                if root.is_dir() and root not in roots:
                    roots.append(root)
            except OSError:
                pass
    roots = [Path(root).resolve() for root in roots]
    if not any(data_dir == root or root in data_dir.parents for root in roots):
        raise ValueError('Choose a data-pack folder on shared device storage or an SD card.')

    manifest = data_dir / 'nx2a-data.json'
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError('This folder is not a Tomodachi data pack: nx2a-data.json is missing.')
    try:
        metadata = json.loads(manifest.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise ValueError(f'The data-pack manifest could not be read: {error}')
    if not isinstance(metadata, dict) or metadata.get('package') != ANDROID_PACKAGE:
        raise ValueError('This data pack does not belong to the supported Tomodachi Life Android package.')

    env_file = data_dir / 'env.txt'
    if env_file.is_symlink() or (env_file.exists() and not env_file.is_file()):
        raise ValueError('env.txt is not a regular file. Refusing to replace it.')
    if env_file.exists() and env_file.stat().st_size > 1024 * 1024:
        raise ValueError('env.txt is unexpectedly large. Refusing to rewrite it.')
    try:
        previous = env_file.read_text(encoding='utf-8') if env_file.exists() else ''
    except (OSError, UnicodeError) as error:
        raise ValueError(f'env.txt could not be read: {error}')

    owned = {
        '# Tomodachi Android renderer capture': r'\s*DM_VK_TRACE_PASS\s*=\s*-2\s*',
        '# Tomodachi Android GPU timestamp capture': r'\s*DM_NVN_TS_CALLER\s*=\s*0x0\s*',
    }
    rows = []
    skip_owned_value = None
    for line in previous.splitlines():
        marker = line.strip()
        if marker in owned:
            skip_owned_value = owned[marker]
            continue
        if skip_owned_value is not None:
            expected = skip_owned_value
            skip_owned_value = None
            if re.fullmatch(expected, line):
                continue
        rows.append(line)
    if enabled:
        rows.extend((
            '# Tomodachi Android renderer capture',
            'DM_VK_TRACE_PASS=-2',
            '# Tomodachi Android GPU timestamp capture',
            'DM_NVN_TS_CALLER=0x0',
        ))
    updated = ('\n'.join(rows).rstrip('\n') + '\n') if rows else ''
    if updated == previous:
        return {'ok': True, 'enabled': enabled, 'changed': False,
                'message': 'Renderer and GPU timestamp diagnostics are already ' + ('prepared.' if enabled else 'disabled.'),
                'path': str(env_file)}
    if not updated and not env_file.exists():
        return {'ok': True, 'enabled': False, 'changed': False,
                'message': 'Renderer capture is already disabled.', 'path': str(env_file)}

    temp_file = data_dir / '.env.txt.nx2a.tmp'
    if temp_file.is_symlink() or (temp_file.exists() and not temp_file.is_file()):
        raise ValueError('A temporary env.txt entry already exists and is not a regular file.')
    if temp_file.exists():
        temp_file.unlink()
    mode = (env_file.stat().st_mode & 0o777) if env_file.exists() else 0o600
    try:
        with temp_file.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write(updated)
        os.chmod(temp_file, mode)
        os.replace(temp_file, env_file)
    except OSError as error:
        try:
            temp_file.unlink()
        except OSError:
            pass
        raise ValueError(f'Could not safely update env.txt: {error}')
    return {'ok': True, 'enabled': enabled, 'changed': True, 'path': str(env_file),
            'message': ('One-submission Vulkan pass map and GPU timestamp caller capture prepared. Copy this updated data pack to the installed game before launching.'
                        if enabled else 'Renderer and GPU timestamp diagnostics disabled. Copy this updated data pack to the installed game to remove the settings.')}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, body, ctype='application/json', code=200, headers=None):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header('Content-Type', ctype + '; charset=utf-8'); self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)

    def j(self, obj, code=200): self.send(json.dumps(obj), code=code)

    def gate(self, path, q, post=False):
        if self.headers.get('Host', '') not in HOSTS: self.send('bad host', 'text/plain', 403); return False
        origin = self.headers.get('Origin')
        if post and origin and urlparse(origin).netloc not in HOSTS: self.send('bad origin', 'text/plain', 403); return False
        if not TOKEN: return True
        try:
            ck = http.cookies.SimpleCookie(self.headers.get('Cookie', ''))
            if 'nx2a' in ck and hmac.compare_digest(ck['nx2a'].value, TOKEN): return True
        except (TypeError, http.cookies.CookieError): pass
        self.send('forbidden', 'text/plain', 403); return False

    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if not self.gate(u.path, q): return
        if u.path == '/api/status':
            try: pat = STATUS.read_text()[-400:]
            except OSError: pat = ''
            return self.j({'version': VERSION, 'ota': ver(OTA), 'update_ready': ver(OTA) > int(VERSION or 0), 'patches': pat, 'porter': porter_sync.state(), 'porter_commit': porter_sync.commit(), 'porter_mode': porter_sync.mode(), 'porter_good': str(porter_sync._payload().get('porter_good') or '')[:9], 'update_msg': UPD['msg']})
        if u.path == '/api/doctor':
            if job_active():
                return self.j({'pending': True, 'stage': JOB.get('stage', 'Preparing build tools')})
            with DOCTOR_LOCK:
                refresh = q.get('refresh', ['0'])[0] == '1'
                if refresh and not DOCTOR['running']:
                    DOCTOR['generation'] += 1
                    DOCTOR['result'] = None
                if DOCTOR['result'] is None and not DOCTOR['running']:
                    DOCTOR['running'] = True
                    DOCTOR['started'] = time.time()
                    generation = DOCTOR['generation']
                    threading.Thread(target=run_doctor, args=(generation,), name='nx2a-doctor', daemon=True).start()
                if DOCTOR['running']:
                    return self.j({'pending': True, 'started': DOCTOR['started']})
                return self.j(DOCTOR['result'] or {'error': 'Environment check returned no result. Tap Re-check to try again.'})
        if u.path == '/api/config': return self.j(cfg())
        if u.path == '/api/drivers': return self.j(driver_inventory())
        if u.path == '/api/drivers/catalog': return self.j(driver_catalog(q.get('refresh', ['0'])[0] == '1'))
        if u.path == '/api/keys/check': return self.j(check_required_key('key_area_key_application_15'))
        if u.path == '/api/lastlog': return self.j(last_build_log())
        if u.path == '/api/work': return self.j(work_inventory())
        if u.path == '/api/outputs': return self.j(recent_outputs())
        if u.path == '/api/summary': return self.j({'running': not JOB['done'], 'kind': JOB['kind'], 'stage': JOB['stage'], 'frac': JOB['frac'], 'code': JOB['code'], 'failure': JOB.get('failure', ''), 'seq': JOB['seq'], 'started_at': JOB.get('started_at', 0), 'data_pack': JOB.get('data_pack', '')})
        if u.path == '/api/job':
            since = int(q.get('since', ['0'])[0])
            return self.j({'lines': JOB['lines'][since:], 'next': len(JOB['lines']), 'done': JOB['done'], 'code': JOB['code'], 'seq': JOB['seq'], 'kind': JOB['kind']})
        if u.path == '/api/ls':
            p = Path(norm_path(q.get('path', ['/sdcard'])[0]))
            try:
                items = sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
                return self.j({'path': str(p), 'parent': str(p.parent), 'items': [{'n': x.name, 'd': x.is_dir(), 's': (x.lstat().st_size if x.is_file() and not x.is_symlink() else None), 'l': x.is_symlink()} for x in items if not x.name.startswith('.') or q.get('hidden')][:1000]})
            except OSError as e: return self.j({'path': str(p), 'parent': str(p.parent), 'items': [], 'error': str(e)})
        if u.path == '/api/devices':
            out, err, _ = porter('devices', '--json')
            try: devs = json.loads(out); return self.j({'devices': devs, 'ready': any(d.get('state') == 'device' for d in devs), 'paired': bool(adb_auto.load().get('paired')), 'note': adb_auto.load().get('last', '')})
            except ValueError: return self.j({'devices': [], 'error': (err or out)[-300:]})
        self.send('not found', 'text/plain', 404)

    def do_POST(self):
        u = urlparse(self.path); q = {}
        if not self.gate(u.path, q, post=True): return
        n = int(self.headers.get('Content-Length') or 0)
        try: o = json.loads(self.rfile.read(n) or b'{}')
        except ValueError: return self.j({'error': 'bad json'}, 400)
        for k in ('data', 'apk', 'folder', 'vulkan_driver', 'out', 'path'):
            if k in o: o[k] = norm_path(o[k])
        if isinstance(o.get('paths'), list): o['paths'] = [norm_path(x) for x in o['paths']]
        if u.path == '/api/config':
            if o.get('key') not in ('keys', 'out'): return self.j({'ok': False, 'msg': 'unknown setting'})
            if o.get('key') == 'keys': o['value'] = norm_keys_path(o.get('value', ''))
            out, err, c = porter('config', o['key'], o['value']); return self.j({'ok': c == 0, 'msg': (err or out)[-300:]})
        if u.path == '/api/drivers/auto-install':
            if job_active(): return self.j({'ok': False, 'error': 'Wait for the current port or build task to finish before installing a graphics driver.'}, 409)
            try: return self.j(auto_install_driver())
            except Exception as e: return self.j({'ok': False, 'error': str(e)})
        if u.path == '/api/drivers/download':
            if job_active(): return self.j({'ok': False, 'error': 'Wait for the current build task to finish before installing a driver.'}, 409)
            try: return self.j(download_catalog_driver(o.get('asset_id')))
            except Exception as e: return self.j({'ok': False, 'error': str(e)}, 400)
        if u.path == '/api/drivers':
            if job_active(): return self.j({'ok': False, 'error': 'Wait for the current port or build task to finish before changing the Turnip default.'}, 409)
            try:
                raw = str(o.get('path') or '').strip()
                source = Path(norm_path(raw)).expanduser().resolve() if raw else None
                staged_root = (GAMES / '_drivers').resolve()
                if source and (source == staged_root or staged_root in source.parents):
                    with source.open('rb') as stream: header = stream.read(20)
                    if len(header) < 20 or header[:4] != b'\x7fELF' or header[4] != 2 or int.from_bytes(header[18:20], 'little') != 183:
                        raise ValueError('Selected driver is not an arm64 ELF library.')
                    staged = str(source)
                else:
                    staged = stage_driver(str(source)) if source else ''
                sys.path.insert(0, str(REPO))
                from porter import config as porter_config
                porter_config.set_value('turnip', staged)
                return self.j({'ok': True, 'path': staged, 'msg': 'Turnip default saved.' if staged else 'Turnip default cleared.'})
            except Exception as e:
                return self.j({'ok': False, 'error': str(e)}, 400)
        if u.path == '/api/tools': return self.j({'started': start_job([sys.executable, str(HERE.parent / 'fast_tools.py')], 'tools')})
        if u.path == '/api/inspect':
            try:
                folder = check_game_folder(o.get('folder'))
                out, err, c = porter('inspect', stage_folder(folder), '--json')
                result = json.loads(out)
                if isinstance(result, dict) and not result.get('error'):
                    key = str(Path(folder).resolve())
                    if not is_supported_title(result):
                        DRIVER_INSPECTIONS.pop(key, None)
                        DRIVER_INSPECTION_SIGNATURES.pop(key, None)
                        return self.j({'error': mismatch_message(result)}, 400)
                    result['driver_advice'] = auto_driver_for_game(result)
                    DRIVER_INSPECTIONS[key] = result
                    DRIVER_INSPECTION_SIGNATURES[key] = folder_signature(folder)
                return self.j(result)
            except (ValueError, OSError) as e:
                return self.j({'error': str(e)}, 400)
        if u.path == '/api/port':
            try: args = build_port_args(o)
            except (ValueError, OSError, Exception) as e: return self.j({'started': False, 'error': str(e)})
            return self.j({'started': start_job([sys.executable, '-m', 'porter', *args], 'port', o)})
        if u.path == '/api/update-pack':
            if job_active(): return self.j({'started': False, 'error': 'Wait for the current task to finish before updating game data.'}, 409)
            try:
                command = build_update_pack_args(o)
                pack_path = str(Path(norm_path(o.get('data_pack'))).expanduser().resolve(strict=True))
                jobs = int(o.get('jobs') or 3)
            except (ValueError, OSError) as error:
                return self.j({'started': False, 'error': str(error)}, 400)
            started = start_job(command, 'update', {'data_pack': pack_path, 'jobs': jobs})
            return self.j({'started': started, 'error': '' if started else 'Another task started first. Wait for it to finish, then try again.'})
        if u.path == '/api/graphics/settings':
            if job_active():
                return self.j({'ok': False, 'error': 'Wait for the current port or update task to finish before changing data-pack graphics settings.'}, 409)
            try:
                return self.j(configure_graphics_settings(o.get('data'), o.get('sr'), o.get('sharpness')))
            except (ValueError, OSError, RuntimeError) as error:
                return self.j({'ok': False, 'error': str(error)}, 400)
        if u.path == '/api/renderer/diagnostics':
            try:
                return self.j(configure_renderer_diagnostics(o.get('data'), o.get('enabled')))
            except (ValueError, OSError, RuntimeError) as error:
                return self.j({'ok': False, 'error': str(error)}, 400)
        if u.path == '/api/host':
            if job_active(): return self.j({"started": False, "error": "Wait for the current task to finish before updating a game's native runtime."}, 409)
            package = str(o.get('package') or '').strip()
            if not re.fullmatch(r'[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+', package):
                return self.j({'started': False, 'error': 'Choose the installed Tomodachi Life game package.'}, 400)
            try: jobs = min(8, max(1, int(o.get('jobs') or 3)))
            except (TypeError, ValueError): jobs = 3
            command = [sys.executable, '-m', 'porter', 'host', '--package', package, '--jobs', str(jobs), '--json']
            return self.j({'started': start_job(command, 'host')})
        if u.path == '/api/install':   # the game data (and the APK, if it is not on the phone yet) over adb: the one way Android lets this app put files into Android/data
            if not adb_ready(): return self.j({'started': False, 'error': 'No adb device is connected. Install the finished APK from the Build screen and use Shizuku to move the data pack.'})
            d = Path(o.get('data') or '')
            if not d.is_dir(): return self.j({'started': False, 'error': f'The data folder does not exist: {d}. Port the game first, or fix the path (it must be a folder like /sdcard/Switch/Ports/Game-data).'})
            if not (d / 'nx2a-data.json').is_file(): return self.j({'started': False, 'error': f'{d} is not a finished data pack (nx2a-data.json is missing). Choose the folder that ends in -data next to the APK.'})
            a = ['install', o['data']] + (['--apk', o['apk']] if o.get('apk') else []) + ['--progress', 'json'] + (['--replace-signer'] if o.get('replace_signer') else [])
            return self.j({'started': start_job([sys.executable, '-m', 'porter', *a], 'install')})
        if u.path == '/api/adb':   # wireless debugging to this same phone (optional): pair once, the app reconnects by itself afterwards (adb_auto.py)
            op = o.get('op')
            if op == 'auto':
                ok, msg = adb_auto.auto(ENV); return self.j({'out': msg, 'ok': ok})
            if op == 'forget':
                adb_auto.save(paired=False, connect='')
                try: subprocess.run(['adb', 'disconnect'], capture_output=True, text=True, timeout=15, env=ENV)
                except (OSError, subprocess.TimeoutExpired): pass
                return self.j({'out': 'Forgotten: the app will not reconnect by itself until you pair again.'})
            if op not in ('pair', 'connect', 'disconnect'): return self.j({'out': 'bad operation'})
            cmd = ['adb', op, str(o['host'])] + ([str(o['code'])] if op == 'pair' and o.get('code') else [])
            try: r = subprocess.run(cmd, capture_output=True, text=True, timeout=30, env=ENV)
            except (OSError, subprocess.TimeoutExpired) as e: return self.j({'out': str(e)})
            out = (r.stdout + r.stderr).strip(); low = out.lower()
            if op == 'pair' and 'successfully paired' in low: adb_auto.save(paired=True)
            if op == 'connect' and 'connected to' in low and 'failed' not in low: adb_auto.save(connect=str(o['host']), paired=True)
            return self.j({'out': out})
        if u.path == '/api/cancel':
            with LOCK:
                if JOB['done']: return self.j({'ok': False, 'msg': 'No task is running.'})
                CANCEL.set()
                p = JOB['p']
            if p and p.poll() is None:
                try: os.killpg(p.pid, signal.SIGKILL)
                except ProcessLookupError: pass
            return self.j({'ok': True, 'stopping': True, 'msg': 'Cancellation requested. Any active download or setup step will finish before the porter is prevented from starting.'})
        if u.path == '/api/checkupdate':
            got = check_update(); return self.j({'ready': got or ver(OTA) > int(VERSION or 0), 'msg': UPD['msg']})
        if u.path == '/api/expfile':
            t = Path('/sdcard/Switch/tomodachi-android-proot-experiments.txt')
            try: return self.j({'path': str(t), 'age': int(time.time() - t.stat().st_mtime), 'text': t.read_text(errors='replace')})
            except OSError: return self.j({})
        if u.path == '/api/tracefile':
            t = Path('/sdcard/Switch/tomodachi-android-proot-trace.txt')
            try: return self.j({'path': str(t), 'age': int(time.time() - t.stat().st_mtime), 'tail': '\n'.join(t.read_text(errors='replace').splitlines()[-90:])})
            except OSError: return self.j({})
        if u.path == '/api/dotnet':
            rep = dotnet_probe.full_report()
            try: Path('/sdcard/Switch').mkdir(parents=True, exist_ok=True); Path('/sdcard/Switch/tomodachi-android-dotnet-report.txt').write_text('\n'.join(rep))
            except OSError: pass
            return self.j({'report': rep, 'saved': dotnet_probe.saved()})
        if u.path == '/api/rm':
            if (JOB['p'] and JOB['p'].poll() is None) or JOB.get('starting'): return self.j({'error': 'a job is running: wait for it to finish'})
            return self.j({'results': remove_paths(o.get('paths') or [])})
        if u.path == '/api/clean':
            if (JOB['p'] and JOB['p'].poll() is None) or JOB.get('starting'): return self.j({'error': 'a job is running'})
            return self.j({'freed': clean_work()})
        if u.path == '/api/prebuilt':
            if job_active(): return self.j({'started': False, 'error': 'A build task is running. Wait for it to finish.'}, 409)
            if not need_porter(): return self.j({'started': False, 'error': 'Porter installation or patch validation failed. Update the porter first.'}, 503)
            return self.j({'started': start_job([sys.executable, str(HERE.parent / 'prebuilt.py')], 'prebuilt')})
        if u.path == '/api/porter_mode':   # off (default): the porter follows upstream's newest commit; on: the version known to work (payload.json porter_good). A switch for one port, never a change for everyone
            if job_active(): return self.j({'ok': False, 'msg': 'A build task is running. Wait for it to finish before changing porter versions.'}, 409)
            with PORTER_LOCK:
                porter_sync.set_mode('good' if o.get('mode') == 'good' else 'newest')
                ok, msg = porter_sync.sync()
            return self.j({'ok': ok, 'msg': msg, 'mode': porter_sync.mode(), 'porter': porter_sync.state(), 'porter_commit': porter_sync.commit()})
        if u.path == '/api/repair':
            if job_active(): return self.j({'started': False, 'error': 'A build task is running. Wait for it to finish before updating the porter.'}, 409)
            return self.j({'started': start_job([], 'repair')})
        if u.path == '/api/restart':
            threading.Timer(0.5, lambda: os._exit(75)).start(); return self.j({'ok': True})
        self.send('not found', 'text/plain', 404)


def bootstrap_build_environment():
    """Install the Android NDK and phone-ready .NET tools automatically when missing."""
    if job_active():
        return
    try:
        tools_root = Path(os.environ.get('NX2A_TOOLS_DIR') or Path.home() / '.config/nx2android/toolchains')
        ndk_ready = any((p / 'source.properties').is_file() for p in tools_root.glob('android-ndk-*'))
        dotnet_ready = bool(prebuilt.active())
        if not ndk_ready or not dotnet_ready:
            print('First-launch toolchain setup: Android NDK and .NET tools are not both ready; starting installation.', flush=True)
            started = start_job([sys.executable, str(HERE.parent / 'fast_tools.py')], 'tools')
            if not started:
                print('First-launch toolchain setup could not start because another task is active.', flush=True)
            return
        if need_porter():
            need_prebuilt()
    except Exception as e:
        print('First-launch toolchain setup failed to start: ' + str(e), flush=True)


if __name__ == '__main__':
    # Keep the UI responsive while build prerequisites are checked and warmed in background.
    threading.Thread(target=bootstrap_build_environment, name='nx2a-build-bootstrap', daemon=True).start()
    threading.Thread(target=auto_porter, daemon=True).start()
    threading.Thread(target=adb_auto.loop, args=(ENV, lambda: not JOB['done']), daemon=True).start()
    print(f'Tomodachi Android API {VERSION} on 127.0.0.1:{PORT} (porter: {REPO}; initial sync in background)', flush=True)
    ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
