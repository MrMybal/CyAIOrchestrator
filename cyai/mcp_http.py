"""HTTP attachment of the native LocalMcpEndpoint on the existing CyAI listener."""
import base64
import json
import secrets
import threading
import time
from urllib.parse import urlsplit,parse_qs
from .cymcp_sdk import LocalMcpEndpoint, access_config

MODERN='2026-07-28'
LEGACY={'2025-11-25','2025-06-18'}

class McpHttp:
    def __init__(self,service,token):
        self.endpoint=LocalMcpEndpoint(service);self.token=token
        self.sessions={};self.clients={};self.lock=threading.Lock()
    def close(self):
        with self.lock:self.sessions.clear();self.clients.clear()
        self.endpoint.close()
    def send(self,h,status,body=None,headers=None):
        payload=b'' if body is None else json.dumps(body,ensure_ascii=False).encode('utf-8')
        h.send_response(status)
        for key,value in (headers or {}).items():h.send_header(key,value)
        h.send_header('Content-Type','application/json; charset=utf-8')
        h.send_header('Content-Length',str(len(payload)));h.send_header('Cache-Control','no-store')
        h.send_header('X-Content-Type-Options','nosniff');h.end_headers()
        try:h.wfile.write(payload)
        except (BrokenPipeError,ConnectionResetError):pass
    def handle(self,h,path):
        if path not in {'/.well-known/cymcp','/mcp','/v1'}:return False
        try:self.dispatch(h,path)
        except (RuntimeError,OSError) as error:self.send(h,503,{'error':self.endpoint.service.engine.secrets.redact(str(error))})
        except (ValueError,KeyError,TypeError) as error:self.send(h,400,{'error':self.endpoint.service.engine.secrets.redact(str(error))})
        return True
    def dispatch(self,h,path):
        hosts={f'127.0.0.1:{h.server.server_port}',f'localhost:{h.server.server_port}'}
        if len(h.headers.get_all('Host',[]))!=1 or h.headers.get('Host') not in hosts or h.headers.get_all('Origin',[]):
            return self.send(h,403,{'error':'Local MCP requires loopback host without a browser Origin.'})
        if path!='/v1' and access_config(self.endpoint.service.config).get('enabled',True) is False:return self.send(h,404)
        endpoint=self.endpoint.endpoint()
        if path=='/.well-known/cymcp':
            return self.send(h,200,endpoint.advertisement()) if h.command=='GET' else self.send(h,405)
        requires_token=path=='/v1' or endpoint.settings['require_token']
        credentials=h.headers.get_all('Authorization',[])
        if requires_token and (len(credentials)!=1 or not secrets.compare_digest(credentials[0],'Bearer '+self.token)):
            return self.send(h,401,{'error':'Bearer token required.'},{'WWW-Authenticate':'Bearer'})
        version=h.headers.get('MCP-Protocol-Version','')
        if version and version not in LEGACY|{MODERN}:return self.send(h,400,{'error':'Unsupported MCP protocol version.'})
        session=h.headers.get('Mcp-Session-Id','')
        if len(h.headers.get_all('Mcp-Session-Id',[]))>1:return self.send(h,400)
        if h.command=='GET':return self.send(h,405)
        if h.command=='DELETE':
            if version==MODERN:return self.send(h,405)
            with self.lock:entry=self.sessions.pop(session,None)
            return self.send(h,204 if entry and entry[1] is endpoint else 404)
        if h.command!='POST':return self.send(h,405)
        length=int(h.headers.get('Content-Length','0'))
        if not 0<length<=25000000:return self.send(h,413,{'error':'JSON body must contain 1–25000000 bytes.'})
        if h.headers.get_content_type()!='application/json':return self.send(h,415)
        # Reject duplicate keys rather than allowing a different interpretation across layers.
        def unique(pairs):
            result={}
            for key,value in pairs:
                if key in result:raise ValueError('Duplicate JSON key')
                result[key]=value
            return result
        request=json.loads(h.rfile.read(length),object_pairs_hook=unique)
        if path=='/v1':
            return self.send(h,200,endpoint.app(request))
        if not isinstance(request,dict) or request.get('jsonrpc')!='2.0' or not isinstance(request.get('method'),str):
            return self.send(h,400,{'error':'JSON-RPC 2.0 object required.'})
        method=request['method'];params=request.get('params',{})
        if not isinstance(params,dict):return self.send(h,400)
        metadata=params.get('_meta',{})
        if not isinstance(metadata,dict):return self.send(h,400)
        modern=version==MODERN or 'io.modelcontextprotocol/protocolVersion' in metadata
        if modern:
            if version!=MODERN or metadata.get('io.modelcontextprotocol/protocolVersion')!=version or h.headers.get('Mcp-Method')!=method:
                return self.send(h,400,{'error':'MCP metadata and HTTP headers must agree.'})
            field='name' if method in {'tools/call','prompts/get'} else 'uri' if method=='resources/read' else None
            if field:
                value=params.get(field)
                if not isinstance(value,str):return self.send(h,400)
                encoded='=?base64?'+base64.b64encode(value.encode()).decode()+'?='
                if h.headers.get('Mcp-Name') not in {value,encoded}:return self.send(h,400)
            clients=h.headers.get_all('CyAI-Mcp-Client',[])
            query_clients=parse_qs(urlsplit(h.path).query,keep_blank_values=True).get('cyai_mcp_client',[])
            if len(clients)>1 or len(query_clients)>1 or (clients and query_clients and clients!=query_clients):
                return self.send(h,400)
            # SDK McpClient accepts a URL but no arbitrary HTTP headers. Carry
            # this client's opaque capability on its private transport URL.
            clients=clients or query_clients
            if clients and not clients[0]:return self.send(h,400)
            client=clients[0] if clients else ''
            with self.lock:
                now=time.monotonic()
                self.clients={k:v for k,v in self.clients.items() if now-v[0]<1800}
                if client:
                    entry=self.clients.get(client)
                    if not entry or entry[1] is not endpoint:return self.send(h,404,{'error':'MCP client identity expired; reconnect.'})
                else:
                    client=secrets.token_hex(24)
                    if len(self.clients)>=1024:self.clients.pop(min(self.clients,key=lambda k:self.clients[k][0]))
                self.clients[client]=(now,endpoint)
            scope='modern:'+client
        elif method=='initialize':
            if session:return self.send(h,400)
            scope='legacy:'+secrets.token_hex(24)
        else:
            with self.lock:
                entry=self.sessions.get(session)
                if not entry or entry[1] is not endpoint or time.monotonic()-entry[0]>1800:
                    return self.send(h,404,{'error':'MCP session expired; initialize again.'})
                if version and version!=entry[2]:return self.send(h,400)
                self.sessions[session]=(time.monotonic(),endpoint,entry[2])
            scope='legacy:'+session
        reply=endpoint.handle(request,scope)
        headers={'CyAI-Mcp-Client':client} if modern else {}
        if method=='initialize' and not modern and isinstance(reply,dict) and 'result' in reply:
            session=scope.removeprefix('legacy:')
            with self.lock:
                if len(self.sessions)>=1024:
                    self.sessions.pop(min(self.sessions,key=lambda k:self.sessions[k][0]))
                self.sessions[session]=(time.monotonic(),endpoint,reply['result']['protocolVersion'])
            headers['Mcp-Session-Id']=session
        self.send(h,202 if reply is None else 200,reply,headers)