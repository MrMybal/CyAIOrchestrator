"""Offline fixtures. All real SDK provider requests are routed to an ephemeral loopback port."""
import json
import threading
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from unittest.mock import patch

from cyai import sdk_ai


@contextmanager
def wire_stream(**kwargs):
    """Unit tests for the HTTP extension path, including malformed SSE."""
    with patch('cyai.api_connectors.use_provider',return_value=False), \
            patch('cyai.sdk_ai.open_stream',**kwargs) as mock:
        yield mock


def frames(events,ollama=False):
    if ollama:
        return b''.join((json.dumps(item)+'\n').encode() for item in events)
    return b''.join(('data: '+(item if isinstance(item,str) else json.dumps(item,ensure_ascii=False))+'\n\n').encode()
                    for item in events)


@contextmanager
def server(*replies):
    requests = []
    waiting = threading.Event()

    class Endpoint(BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def do_GET(self):
            body = self.rfile.read(int(self.headers.get('Content-Length',0)))
            requests.append((self.path,dict(self.headers),json.loads(body) if body else {}))
            if len(requests)>len(replies):
                self.send_error(500)
                return
            reply = replies[len(requests)-1]
            if callable(reply):
                reply = reply(waiting)
            code,raw = reply if isinstance(reply,tuple) else (200,reply)
            if hasattr(raw,'getvalue'):
                raw = raw.getvalue()
            self.send_response(code)
            self.send_header('Content-Type','text/event-stream' if raw.startswith(b'data:') else 'application/json')
            self.send_header('Content-Length',str(len(raw)))
            self.end_headers()
            try:
                self.wfile.write(raw)
            except OSError:
                pass

        do_POST = do_GET

    http = ThreadingHTTPServer(('127.0.0.1',0),Endpoint)
    root = 'http://127.0.0.1:'+str(http.server_port)
    thread = threading.Thread(target=http.serve_forever,args=(.02,),daemon=True)
    thread.start()
    original = sdk_ai.Handle.call

    def routed(handle,request,*args,**kwargs):
        if request['op'] in ('models','send'):
            base = root if request['provider']=='ollama' else root+'/v1'
            request = dict(request,settings=dict(request['settings'],base_url=base))
        elif request['op']=='http':
            from urllib.parse import urlsplit
            request = dict(request,url=root+urlsplit(request['url']).path)
        return original(handle,request,*args,**kwargs)

    try:
        with patch.object(sdk_ai.Handle,'call',routed):
            yield root,requests
    finally:
        waiting.set()
        http.shutdown()
        thread.join()
        http.server_close()
