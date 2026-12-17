"""File operations for both direct APIs. All names pass the conversation path policy."""
import codecs
import difflib
import fnmatch
import json
import os
from pathlib import Path
import re
import tempfile
import threading

from .security import scoped_workspace

MAX_FILE = 2_000_000
_WRITE_LOCK = threading.Lock()
_SKIP = {'node_modules', '__pycache__', '.venv', '.desktop-venv', 'venv', '.pytest_cache',
         'binaries', 'intermediate', 'deriveddatacache', 'build-native-sdk'}


def scoped(root, name, control, *, exists=True):
    path = scoped_workspace(root, name, getattr(control, 'workdirs', ()), must_exist=exists)
    if any(path.is_relative_to(Path(p).resolve()) for p in getattr(control, 'protected_roots', ())):
        raise ValueError('Dossier interne protégé.')
    if any(part.lower().startswith('.env') for part in path.parts):
        raise ValueError('Fichier de secrets exclu.')
    if path.exists() and not (path.is_dir() or path.is_file()):
        raise ValueError('Fichier spécial exclu.')
    return path


def file_bytes(path):
    if not path.is_file() or path.stat().st_size > MAX_FILE:
        raise ValueError('Fichier texte attendu (2 Mo maximum).')
    with path.open('rb') as stream:
        raw = stream.read(MAX_FILE + 1)
    if len(raw) > MAX_FILE or b'\0' in raw:
        raise ValueError('Fichier binaire ou trop volumineux.')
    return raw


def search(root, data, control):
    base = scoped(root, data.get('path', '.'), control)
    if not base.is_dir():
        raise ValueError('Dossier attendu.')
    query = data['query']
    pattern = re.escape(query)
    if data.get('whole_word'):
        pattern = r'(?<!\w)' + pattern + r'(?!\w)'
    matcher = re.compile(pattern, 0 if data.get('case_sensitive') else re.IGNORECASE)
    context = data.get('context', 1)
    include, exclude = data.get('include', ['*']), data.get('exclude', [])
    remaining = data.get('offset', 0)
    hits, scanned, total_bytes, skipped = [], 0, 0, 0
    result = {'matches': hits, 'truncated': False}
    size = 0

    def allowed(p):
        try:
            return not p.is_symlink() and scoped(root, str(p), control) == p
        except (ValueError, RuntimeError, OSError):
            return False

    def matches(rel, patterns):
        return any(fnmatch.fnmatch(rel.name, glob) or fnmatch.fnmatch(rel.as_posix(), glob)
                   for glob in patterns)

    for folder, dirs, names in os.walk(base, followlinks=False):
        control.check()
        parent = Path(folder)
        dirs[:] = sorted(d for d in dirs if d.lower() not in _SKIP and allowed(parent / d)
                         and not matches((parent / d).relative_to(base), exclude))
        for name in sorted(names):
            p = parent / name
            rel = p.relative_to(base)
            if not matches(rel, include) or matches(rel, exclude) or not allowed(p):
                continue
            control.check()
            scanned += 1
            if scanned > 12000 or total_bytes >= 100_000_000:
                return {**result, 'truncated': True, 'notice': 'Narrow the folder or include patterns.'}
            try:
                raw = file_bytes(p)
                total_bytes += len(raw)
                lines = raw.decode('utf-8-sig').splitlines()
            except (OSError, ValueError):
                skipped += 1
                continue
            for i, line in enumerate(lines):
                found = matcher.search(line)
                if not found:
                    continue
                if remaining:
                    remaining -= 1
                    continue
                start = max(0, found.start()-140)
                hit = {'file': str(p), 'line': i+1, 'column': found.start()+1,
                       'text': line[start:start+600],
                       'before': [s[:250] for s in lines[max(0, i-context):i]],
                       'after': [s[:250] for s in lines[i+1:i+context+1]]}
                hits.append(hit)
                size += len(json.dumps(hit))
                if len(hits) >= data.get('limit', 40) or size >= 30000:
                    return {**result, 'truncated': True, 'next_offset': data.get('offset', 0)+len(hits)}
    return {**result, 'scanned': scanned, 'skipped': skipped}


def modify(root, name, data, control, provider):
    path = scoped(root, data['path'], control, exists=False)
    original = file_bytes(path) if path.exists() else None
    old = (original or b'').decode('utf-8-sig')
    if name == 'apply_patch':
        if original is None:
            raise ValueError('Utilisez write_file pour créer un fichier.')
        new = old
        newline = '\r\n' if '\r\n' in old else '\n'
        for change in data['changes']:
            target, replacement = (change[key].replace('\r\n', '\n').replace('\n', newline)
                                   for key in ('old', 'new'))
            first = new.find(target)
            if first < 0 or new.find(target, first+1) >= 0:
                raise ValueError('Bloc absent ou ambigu. Relisez le fichier et fournissez un bloc unique.')
            new = new[:first] + replacement + new[first+len(target):]
            if len(new) > MAX_FILE:
                raise ValueError('Fichier trop volumineux.')
    else:
        new = data['content']
    raw = (codecs.BOM_UTF8 if (original or b'').startswith(codecs.BOM_UTF8) else b'') + new.encode()
    if len(raw) > MAX_FILE or b'\0' in raw:
        raise ValueError('Fichier texte attendu (2 Mo maximum).')
    if original == raw:
        return 'Aucun changement.'
    changes = difflib.unified_diff(old.splitlines(True), new.splitlines(True),
                                   fromfile=str(path) if original is not None else '/dev/null',
                                   tofile=str(path))
    diff = ''.join(line if line.endswith('\n') else line+'\n\\ No newline at end of file\n'
                   for line in changes)
    if not diff:
        diff = 'Create empty file: '+str(path)
    if data.get('preview'):
        return diff[:40000] + ('\n[diff truncated]' if len(diff) > 40000 else '')
    control.check()
    if getattr(control, 'planning', False) or not control.approve({
            'tool': name, 'provider': provider, 'path': str(path),
            'summary': diff, 'content': new}):
        raise ValueError('Écriture refusée.')
    with _WRITE_LOCK:
        control.check()
        if (scoped(root, data['path'], control, exists=False) != path or
                (file_bytes(path) if path.exists() else None) != original):
            raise ValueError('Fichier modifié pendant la demande. Relisez-le avant de réessayer.')
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp_path = Path(tmp.name)
            try:
                tmp.write(raw)
            except Exception:
                tmp.close()
                tmp_path.unlink(missing_ok=True)
                raise
        try:
            if original is not None:
                tmp_path.chmod(path.stat().st_mode & 0o777)
            tmp_path.replace(path)
        finally:
            tmp_path.unlink(missing_ok=True)
    control.agent_dirty = True
    control.emit('artifact', {'path': data['path'], 'content': new})
    return 'Fichier écrit.\n' + diff[:10000]


def run(root, name, data, control, provider):
    if name in ('write_file', 'apply_patch'):
        return modify(root, name, data, control, provider)
    if name == 'search_code':
        return json.dumps(search(root, data, control), ensure_ascii=False)
    path = scoped(root, data['path'], control)
    if name == 'read_file':
        lines = file_bytes(path).decode('utf-8-sig').splitlines(keepends=True)
        start = data.get('start_line', 1)-1
        text = ''.join(lines[start:start+data.get('lines', len(lines))])
        if len(text) > 100000:
            raise ValueError('Lecture trop longue. Précisez start_line et lines (100 000 caractères maximum).')
        return text
    children = []
    for p in sorted(path.iterdir()):
        try:
            scoped(root, str(p), control)
        except (ValueError, OSError, RuntimeError):
            continue
        children.append({'name': p.name, 'directory': p.is_dir()})
        if len(children) == 1000:
            break
    return json.dumps(children, ensure_ascii=False)
