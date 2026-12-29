"""Synthetic localhost demo server with a deliberate transient failure."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from intakeguard import Page

def make_server(port=0, fail_p2=1):
    def row(id,cents): return dict(id=id,amount_cents=cents,currency="USD",event_date="2026-12-28")
    pages={"start":Page([row("a",100)],"p2"),"p2":Page([row("a",100),row("b",200)],None)}
    remaining={"p2":fail_p2}
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            u=urlparse(self.path)
            cursor=parse_qs(u.query).get("cursor",[""])[0]
            if u.path!="/events" or cursor not in pages:
                self.send_error(404); return
            if remaining.get(cursor,0):
                remaining[cursor]-=1
                self.send_error(503); return
            page=pages[cursor]
            data=json.dumps(dict(records=page.records,next_cursor=page.next_cursor)).encode()
            self.send_response(200); self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
        def log_message(self,*args): pass
    return ThreadingHTTPServer(("127.0.0.1",port),Handler)

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port",default=8080,type=int)
    p.add_argument("--fail-p2",default=1,type=int)
    a=p.parse_args()
    with make_server(a.port,a.fail_p2) as server:
        print(f"Fixture: http://127.0.0.1:{server.server_port}/events (synthetic only)",flush=True)
        server.serve_forever()
