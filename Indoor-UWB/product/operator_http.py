"""Authenticated loopback operator view. No external sends, no config writes.
Token hashes must be outside the repo, 0600; never logged. Local simulation.
"""
import base64
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'security'))
# Etiquetas de evidencia: unica fuente de verdad en contracts/.
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'contracts'))
from auth import TokenStore, require_loopback
from secretos import load_secret
from identifiers import EVIDENCE_SIMULADO

class OperatorHTTP:
    def __init__(self,service,token_path,host='127.0.0.1',port=0):
        require_loopback(host)
        path=Path(token_path)
        load_secret(path.name,path.parent) # enforce outside repo, regular file, 0600
        store=TokenStore(path)
        self.service=service
        ui=ROOT/'product-ui'/'ui'
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass # no auth headers/paths in logs
            def token(self):
                h=self.headers.get('Authorization','')
                if h.startswith('Bearer '):return h[7:]
                if h.startswith('Basic '):
                    try:return base64.b64decode(h[6:],validate=True).decode().split(':',1)[1]
                    except (ValueError,UnicodeError,IndexError):return ''
                return ''
            def allowed(self,action):
                who,ok=store.authorize(self.token(),action)
                if not ok:
                    self.send_response(401 if who is None else 403)
                    self.send_header('WWW-Authenticate','Basic realm="Lazarillo local"')
                    self.send_header('Cache-Control','no-store');self.end_headers()
                return who if ok else None
            def reply(self,code,data,mime='application/json'):
                if not isinstance(data,bytes):data=json.dumps(data,allow_nan=False).encode()
                self.send_response(code);self.send_header('Content-Type',mime)
                self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
                self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
                self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
            def do_GET(self):
                if not self.allowed('ver_salud' if self.path=='/health' else 'leer_estado'):return
                with service.state_lock:
                    if self.path in ('/snapshot.json','/demo_snapshot.json'):return self.reply(200,service.p.snapshot(service.clock()))
                    if self.path=='/health':return self.reply(200,service.core.health())
                    if self.path=='/alerts':return self.reply(200,service.p.alerts.abiertas())
                name={'/':'index.html','/index.html':'index.html','/app.js':'app.js','/styles.css':'styles.css'}.get(self.path)
                if not name:return self.reply(404,{'error':'not found'})
                self.reply(200,(ui/name).read_bytes(),{'html':'text/html; charset=utf-8','js':'text/javascript','css':'text/css'}[name.rsplit('.',1)[1]])
            def do_POST(self):
                # No unauthenticated mutations, cross-origin posts, config APIs or contacts.
                if self.headers.get('Origin') or self.headers.get('Sec-Fetch-Site') in ('cross-site','same-site'):
                    return self.reply(403,{'error':'cross-origin mutation forbidden'})
                who=self.allowed('confirmar_evento')
                if not who:return
                if self.path!='/ack':return self.reply(404,{'error':'not found'})
                try:
                    n=int(self.headers.get('Content-Length','0'))
                    if not 0<n<=1024:raise ValueError()
                    d=json.loads(self.rfile.read(n))
                    with service.state_lock:
                        now=service.p.alerts._t or 0.0;principal=who.replace('_','-')
                        ok=service.p.alerts.ack(d['alerta_id'],now,principal)
                        service._rec({'kind':'ack','received_s':now,'alerta_id':d['alerta_id'],'principal':principal})
                    self.reply(200,{'acknowledged':ok,'evidence':EVIDENCE_SIMULADO,'external_notifications':'NONE'})
                except (ValueError,KeyError,TypeError):self.reply(400,{'error':'invalid request'})
        self.server=ThreadingHTTPServer((host,port),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
    def start(self):self.thread.start()
    def stop(self):self.server.shutdown();self.server.server_close();self.thread.join(5)
