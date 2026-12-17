"""Opt-in local commands. Approval is the trust boundary, not a filesystem sandbox."""
from collections import deque
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import threading
import time

from .agent_workspace import file_bytes, scoped


def executable(configured, *defaults):
    if configured:
        path = Path(configured)
        if not path.is_absolute() or not path.is_file() or (os.name == 'nt' and path.suffix.lower() != '.exe'):
            raise ValueError('Choisissez le chemin absolu d’un exécutable installé.')
        return str(path)
    for name in defaults:
        # Never resolve an executable from the project's working directory.
        paths = os.environ.get('PATH', '').split(os.pathsep)
        for directory in paths:
            if Path(directory).is_absolute():
                found = shutil.which(str(Path(directory) / (name + '.exe' if os.name == 'nt' else name)))
                if found:
                    return found
    raise ValueError('Exécutable absent. Configurez son chemin dans le connecteur API.')


def environment():
    allowed = {'PATH', 'PATHEXT', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'SYSTEMDRIVE', 'TEMP', 'TMP',
               'HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'PROGRAMDATA', 'PROGRAMFILES',
               'PROGRAMFILES(X86)', 'PROGRAMW6432', 'COMMONPROGRAMFILES', 'NUMBER_OF_PROCESSORS',
               'PROCESSOR_ARCHITECTURE', 'LANG', 'LC_ALL', 'USERNAME', 'USER', 'HOMEDRIVE', 'HOMEPATH'}
    return {**{k: v for k, v in os.environ.items() if k.upper() in allowed},
            'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8', 'GIT_TERMINAL_PROMPT': '0',
            'GIT_OPTIONAL_LOCKS': '0', 'GIT_PAGER': 'cat', 'NO_COLOR': '1'}


def stop(proc):
    if os.name == 'nt':
        if proc.poll() is None:
            try:
                subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/taskkill.exe'),
                                '/PID', str(proc.pid), '/T', '/F'], timeout=5,
                               capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
            except (OSError, subprocess.TimeoutExpired):
                pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if proc.poll() is None:
        proc.kill()
    proc.wait(timeout=5)


def capture(argv, cwd, control, seconds):
    """Drain the pipe continuously. Retain at most the last 64 KiB of diagnostics."""
    control.check()
    started = time.monotonic()
    proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, env=environment(),
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, shell=False,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
                            start_new_session=os.name != 'nt')
    tail = deque()
    size = total = 0

    def drain():
        nonlocal size, total
        with proc.stdout:
            while chunk := proc.stdout.read1(8192):
                size += len(chunk)
                total += len(chunk)
                tail.append(chunk)
                while size > 65536:
                    size -= len(tail.popleft())

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    timeout = False
    try:
        while proc.poll() is None:
            control.check()
            if time.monotonic() - started > seconds:
                timeout = True
                stop(proc)
                break
            time.sleep(.05)
    except BaseException:
        stop(proc)
        raise
    finally:
        reader.join(timeout=1)
    control.check()
    output = b''.join(list(tail)).decode('utf-8', errors='replace')
    return {'exit_code': proc.returncode, 'timed_out': timeout, 'truncated': total > size or reader.is_alive(),
            'output': output, 'elapsed_seconds': round(time.monotonic()-started, 2)}


def git_args(root, cwd, data, control):
    if not (cwd / '.git').exists():
        raise ValueError('Sélectionnez la racine d’un dépôt existant.')
    action = data['action']
    paths = []
    for value in data.get('paths', []):
        path = scoped(root, cwd / value, control, exists=False)
        if not path.is_relative_to(cwd) or path.is_dir():
            raise ValueError('Git attend des chemins de fichiers du dépôt.')
        paths.append(path.relative_to(cwd).as_posix())
    argv = [executable('', 'git'), '--no-pager', '--literal-pathspecs', '-c', 'core.fsmonitor=false']
    if action == 'status':
        return argv + ['status', '--short', '--branch', '--', *paths]
    if action == 'log':
        return argv + ['log', '-n', str(data.get('limit', 12)), '--oneline', '--', *paths]
    if action == 'branches':
        return argv + ['branch', '--list']
    if action in ('diff', 'staged'):
        return argv + ['diff', '--no-ext-diff', '--no-textconv'] + (['--cached'] if action == 'staged' else []) + ['--', *paths]
    if not paths:
        raise ValueError('Sélectionnez explicitement les fichiers Git.')
    if action == 'stage':
        return argv + ['add', '--', *paths]
    if action == 'commit' and data.get('message', '').strip():
        return argv + ['commit', '--only', '-m', data['message'], '--', *paths]
    raise ValueError('Message de commit requis.')


def run(root, name, data, control, provider):
    options = control.agent_options
    if not options.get('enable_'+name) or getattr(control, 'planning', False) or getattr(control, 'benchmark', False):
        raise ValueError('Exécution désactivée.')
    cwd = scoped(root, data.get('cwd', '.'), control)
    if not cwd.is_dir():
        raise ValueError('Dossier de travail attendu.')
    request = {'tool': name, 'provider': provider, 'cwd': str(cwd), 'manual_only': True,
               'notice': 'Exécution locale avec vos droits système. Vérifiez le dossier et la commande.'}
    if name == 'python':
        script = scoped(root, data['path'], control)
        if script.suffix.lower() != '.py':
            raise ValueError('Script .py attendu.')
        raw = file_bytes(script)
        request.update(script=raw.decode('utf-8-sig'), sha256=hashlib.sha256(raw).hexdigest())
        argv = [executable(options.get('python_path'), 'python', 'python3'), '-X', 'utf8',
                str(script), *data.get('args', [])]
    elif name == 'git':
        argv = git_args(root, cwd, data, control)
    else:
        if name == 'check':
            command = options.get(data['kind']+'_command')
            if not command:
                raise ValueError('Commande non configurée.')
            request['manual_only'] = not options.get('trust_checks', False)
        else:
            command = data['command']
        # Non-terminating PowerShell errors and failing native commands must fail the check.
        wrapped = ("$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                   "$global:LASTEXITCODE=0;\n" + command +
                   "\nif (!$?) { exit 1 }; exit $LASTEXITCODE")
        argv = [executable(options.get('powershell_path'), 'pwsh', 'powershell'),
                '-NoLogo', '-NoProfile', '-NonInteractive', '-Command', wrapped]
    request['argv'] = argv
    request['summary'] = str(cwd) + '\n' + (argv[0]+'\n'+command if name in ('check','powershell') else json.dumps(argv, ensure_ascii=False))
    if name == 'python':
        request['summary'] += '\n\n' + request['script']
    request['timeout_seconds'] = options.get('command_timeout', 120)
    if not control.approve(request):
        raise ValueError('Exécution refusée.')
    control.check()
    if scoped(root, data.get('cwd', '.'), control) != cwd:
        raise ValueError('Dossier modifié pendant la demande.')
    if name == 'python' and (scoped(root, data['path'], control) != script or file_bytes(script) != raw):
        raise ValueError('Script modifié pendant la demande.')
    if name == 'git' and git_args(root, cwd, data, control) != argv:
        raise ValueError('Chemins Git modifiés pendant la demande.')
    if name in ('python', 'powershell'):
        control.agent_dirty = True
    result = capture(argv, cwd, control, request['timeout_seconds'])
    return json.dumps(result, ensure_ascii=False), bool(result['exit_code'] or result['timed_out'])
