"""CyMCPSDK AI, HTTP and stdio bindings. No implicit network/process fallback."""
import ctypes
from contextlib import contextmanager
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
import weakref
from functools import lru_cache

from .cymcp_sdk import CALLBACK, RELEASE, load_library, json_result


class SDKError(RuntimeError):
    def __init__(self, response):
        self.code = response['code']
        self.provider_code = response.get('provider_code')
        super().__init__(' · '.join(filter(None, (self.code, self.provider_code, response.get('detail')))))


@lru_cache(maxsize=1)
def library():
    lib = load_library()
    if not lib.cyai_sdk_features() & 8:
        raise RuntimeError('CyMCPSDK · adaptateur IA absent. Reconstruisez cyai_mcp ou réparez cette installation.')
    lib.cyai_ai_create.argtypes = []
    lib.cyai_ai_create.restype = ctypes.c_void_p
    for name in ('cancel','destroy'):
        fn = getattr(lib, 'cyai_ai_'+name)
        fn.argtypes = [ctypes.c_void_p]
        fn.restype = None
    lib.cyai_ai_exchange.argtypes = [ctypes.c_void_p,ctypes.c_char_p,CALLBACK,RELEASE]
    lib.cyai_ai_exchange.restype = ctypes.c_void_p
    return lib


class Handle:
    """One native cancellation scope. Active calls retain self even on a different thread."""
    def __init__(self):
        self.lib = library()
        self.address = self.lib.cyai_ai_create()
        if not self.address:
            raise MemoryError('CyMCPSDK: allocation failed')
        self.close = weakref.finalize(self, self.lib.cyai_ai_destroy, self.address)

    def cancel(self):
        self.lib.cyai_ai_cancel(self.address)

    def call(self, request, on_event=None):
        owned, errors = {}, []
        def callback(method, data):
            if errors:
                return None
            try:
                result = on_event(method.decode(), json.loads(data)) if on_event else None
                buf = ctypes.create_string_buffer(json.dumps(result,ensure_ascii=False).encode())
                ptr = ctypes.addressof(buf)
                owned[ptr] = buf
                return ptr
            except BaseException as exc:
                errors.append(exc)
                self.cancel()
                return None
        def release(ptr):
            owned.pop(ptr, None)
        encoded = json.dumps(request, ensure_ascii=False, allow_nan=False).encode()
        response = json_result(self.lib,self.lib.cyai_ai_exchange(
            self.address,encoded,CALLBACK(callback),RELEASE(release)))
        if errors:
            raise errors[0]
        if 'code' in response:
            raise SDKError(response)
        return response['result']


def exchange(request, control=None, on_event=None):
    if control:
        control.check()
    handle = Handle()
    done = threading.Event()
    def monitor():
        while not done.wait(.08):
            try:
                control.check()
            except Exception:
                handle.cancel()
                break
    watch = threading.Thread(target=monitor,daemon=True) if control else None
    if watch:
        watch.start()
    try:
        return handle.call(request,on_event)
    finally:
        done.set()
        if watch:
            watch.join()
        handle.close()
        if control:
            control.check()


class HTTPError(OSError):
    def __init__(self, status, body):
        super().__init__('CyMCPSDK HTTP '+str(status))
        self.code = status
        self.body = body
    def read(self):
        return self.body.encode()


def http(url, headers, body=None, method=None, timeout=20, control=None):
    try:
        response = exchange(dict(op='http',url=url,headers=headers,method=method or ('POST' if body is not None else 'GET'),
                                 body=json.dumps(body,ensure_ascii=False,allow_nan=False) if body is not None else '',
                                 timeout_ms=int(timeout*1000),stream=False),control)
    except SDKError as exc:
        raise OSError(str(exc)) from exc
    if not 200 <= response['status'] < 300:
        raise HTTPError(response['status'],response['body'])
    return response['body']


def request_json(url, body=None, headers=None, method=None, timeout=20, control=None):
    raw=http(url,{'Content-Type':'application/json', **(headers or {})},body,method,timeout,control)
    return json.loads(raw) if raw else {}


@contextmanager
def open_stream(url, headers, payload, *, timeout, control):
    """Expose the SDK push stream as lines. Stop the transfer on parser errors too."""
    handle = Handle()
    events = queue.Queue(maxsize=32)
    closed = threading.Event()

    def put(value):
        while not closed.is_set():
            try:
                events.put(value, timeout=.08)
                return
            except queue.Full:
                pass

    def read():
        try:
            response = handle.call(dict(op='http',url=url,headers=headers,method='POST',body=payload,
                                        timeout_ms=int(timeout*1000),stream=True),
                                   lambda _, line: put(line.encode()))
            if not 200 <= response['status'] < 300:
                raise HTTPError(response['status'],response['body'])
        except Exception as exc:
            put(exc)
        finally:
            put(None)

    def lines():
        while True:
            control.check()
            try:
                value = events.get(timeout=.08)
            except queue.Empty:
                continue
            if value is None:
                return
            if isinstance(value, Exception):
                raise value
            yield value

    reader = threading.Thread(target=read,daemon=True)
    reader.start()
    try:
        yield lines()
    finally:
        closed.set()
        handle.cancel()
        reader.join()
        handle.close()


def models(provider, key='', base_url='', **settings):
    if base_url:
        settings['base_url'] = base_url
    return exchange(dict(op='models',provider=provider,key=key,settings=dict(timeout_ms=20000,**settings)))


def child_environment(args, env):
    # ProcessOptions extends the environment, so omitting a secret would inherit it.
    overrides = dict(env or {})
    for name in set(os.environ) | set(overrides):
        if name.upper().startswith('CYAI_') or name.upper().endswith(('_API_KEY','_AUTH_TOKEN')):
            overrides[name] = ''

    # Only the application's exact Node relay receives its explicit per-mission
    # loopback grant. It never inherits a grant or a provider key from the parent.
    if (env and len(args)==2 and str(args[0])==shutil.which('node')
            and Path(args[1]).resolve()==Path(__file__).with_name('plugin_bridge.mjs').resolve()
            and re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}/api/plugin-mcp',env.get('CYAI_PLUGIN_URL',''))
            and re.fullmatch(r'[A-Za-z0-9_-]{43}',env.get('CYAI_PLUGIN_TOKEN',''))):
        overrides.update({name:env[name] for name in ('CYAI_PLUGIN_URL','CYAI_PLUGIN_TOKEN')})
    return overrides


def command_options(args, root, env=None):
    return dict(executable=str(args[0]),args=list(map(str,args[1:])),cwd=str(Path(root).resolve()),
                env=child_environment(args,env))


class _Pipe:
    def __init__(self):
        self.lines = queue.Queue()
        self.closed = False

    def close(self):
        self.closed = True

    def __iter__(self):
        while not self.closed:
            line = self.lines.get()
            if line is None:
                break
            yield line


class _Input:
    def __init__(self, handle):
        self.handle = handle
        self.closed = False

    def write(self, text):
        if self.closed:
            raise ValueError('Input closed')
        try:
            self.handle.call(dict(op='write',text=text))
        except SDKError as exc:
            raise BrokenPipeError(str(exc)) from exc
        return len(text)

    def flush(self):
        pass

    def close(self):
        if not self.closed:
            self.closed = True
            self.handle.call(dict(op='eof'))


class Process:
    """Line transport for interactive protocols requiring host-side permission handling."""
    def __init__(self, args, root, env=None):
        self.pid = None
        self.handle = Handle()
        self.handle.call(dict(op='spawn',**command_options(args,root,env)))
        self.stdin = _Input(self.handle)
        self.stdout, self.stderr = _Pipe(), _Pipe()
        self.returncode = None
        self.done = threading.Event()
        self.reader = threading.Thread(target=self._pump,daemon=True)
        self.reader.start()

    def _pump(self):
        def push(channel, line):
            stream = self.stdout if channel=='stdout' else self.stderr
            if not stream.closed:
                stream.lines.put(line+'\n')
        try:
            self.returncode = self.handle.call({'op':'pump'},push)
        except Exception as exc:
            self.stderr.lines.put(str(exc))
            self.returncode = 130 if getattr(exc,'code',None)=='Cancelled' else 1
        finally:
            self.stdout.lines.put(None)
            self.stderr.lines.put(None)
            self.done.set()

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        if not self.done.wait(timeout):
            raise subprocess.TimeoutExpired('CyMCPSDK process',timeout)
        return self.returncode

    def terminate(self):
        self.handle.cancel()
        self.wait(5)


def capture(args, timeout=20):
    proc = Process(args,Path.cwd())
    try:
        proc.stdin.close()
        proc.wait(timeout)
        return subprocess.CompletedProcess(args,proc.returncode,''.join(proc.stdout),''.join(proc.stderr))
    finally:
        if proc.poll() is None:
            proc.terminate()
