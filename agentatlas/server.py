"""Local-only authenticated JSON API and static UI."""
import secrets,json,threading,webbrowser,sys
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from pathlib import Path
from .service import Service
from .store import HOME,dump,require
ROOT=Path(__file__).resolve().parents[1]/'web'

def create(store,port=0,readonly=False):
    api=Service(store)
    token=secrets.token_urlsafe(32)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,code,data,fmt='application/json; charset=utf-8'):
            payload=data if isinstance(data,bytes) else dump(data).encode()
            self.send_response(code)
            self.send_header('Content-Type',fmt)
            self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'none'; connect-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.send_header('Content-Length',str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        def okhost(self):
            return self.headers.get('Host')==addr
        def do_GET(self):
            if not self.okhost():return self.send(403,{'error':'错误来源'})
            assets={'/':('index.html','text/html'),'/app.css':('app.css','text/css'),'/app.js':('app.js','application/javascript')}
            assets['/research.js']=('research.js','application/javascript')
            assets['/questions.js']=('questions.js','application/javascript')
            assets['/resources.js']=('resources.js','application/javascript')
            assets['/proof-tools.js']=('proof-tools.js','application/javascript')
            assets['/methods.js']=('methods.js','application/javascript')
            assets['/agenda.js']=('agenda.js','application/javascript')
            if self.path not in assets:return self.send(404,{})
            name,fmt=assets[self.path]
            self.send(200,(ROOT/name).read_bytes(),fmt+'; charset=utf-8')
        def do_POST(self):
            if (self.path!='/api' or not self.okhost() or self.headers.get('Origin') not in (None,'http://'+addr)
                or not secrets.compare_digest(self.headers.get('X-Atlas','').encode(),token.encode())):
                return self.send(403,{'error':'授权已失效，请从本机启动入口重新打开'})
            try:
                n=int(self.headers.get('Content-Length','0'))
                require(0<n<=1024*1024,'请求大小不合规')
                args=json.loads(self.rfile.read(n))
                op=args.pop('op')
                if op in ('apply','sync_apply') and readonly:return self.send(403,{'error':'此会话只读'})
                if op in ('sync_preview','sync_apply'):
                    from .sync import sync
                    require(set(args)<= {'rev','sha'},'只允许本机固定来源')
                    apply=op=='sync_apply'
                    if apply:require(args.get('sha') and args.get('rev') is not None,'需要已预览的快照和本地版本')
                    result=sync(store,apply=apply,rev=args.get('rev'),sha=args.get('sha'))
                    return self.send(200,result)
                if op=='exit':
                    self.send(200,{'ok':True})
                    threading.Thread(target=self.server.shutdown,daemon=True).start()
                    return
                if op=='info':
                    # Report only the profile type, never the user’s absolute path.
                    profile = ('demo' if store.home == HOME / 'demo' else
                               'default' if store.home == HOME else 'custom')
                    self.send(200,{'readonly':readonly, 'profile':profile})
                    return
                result=api.call(op,**args)
                self.send(200,result)
            except (ValueError,KeyError,TypeError,AttributeError,OverflowError,RecursionError) as e:
                self.send(400,{'error':str(e)})
            except Exception as e:self.send(500,{'error':str(e)})
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    addr='127.0.0.1:'+str(server.server_port)
    return server,'http://'+addr+'/#'+token

def serve(store,port=0,open=False,readonly=False):
    server,url=create(store,port,readonly)
    if sys.stdout:print(url,flush=True)
    if open:webbrowser.open(url)
    with server:server.serve_forever()
