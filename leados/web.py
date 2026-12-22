"""Local, single-user portfolio demo. Do not expose to the public internet."""
from html import escape
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs
from engine import CRM, qualify
import csv, io, secrets

STYLE="""*{box-sizing:border-box}body{margin:0;background:#f3f5f8;color:#182537;font:15px system-ui}main{max-width:1120px;margin:auto;padding:28px}header{display:flex;align-items:center;justify-content:space-between;margin-bottom:24px}h1{font-size:34px;margin:0}p{color:#56687d;line-height:1.5}.tag{background:#dcece7;color:#175e46;padding:7px 12px;border-radius:20px;font-size:13px}.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:18px}.tile,section,article{background:white;border:1px solid #dce3ea;border-radius:12px;padding:19px}.num{font-size:32px;font-weight:700}.layout{display:grid;grid-template-columns:1fr 2fr;gap:18px}article{margin-bottom:12px}input,select,textarea{width:100%;border:1px solid #c9d2de;border-radius:8px;padding:10px;font:inherit;margin:5px 0 12px}label{font-size:13px;font-weight:600}button,.btn{background:#245c9b;color:white;border:0;padding:10px 13px;border-radius:8px;cursor:pointer;font:inherit;text-decoration:none;display:inline-block}button:hover{background:#123f72}.muted{font-size:12px;color:#526579}.line{display:flex;justify-content:space-between;gap:10px;align-items:center}.score{font-size:24px;color:#245c9b;font-weight:bold}.small{font-size:13px}.draft{white-space:pre-wrap;background:#eff4fa;padding:13px;border-radius:8px;overflow-wrap:anywhere}details{margin-top:10px}a{color:#245c9b}h2{margin-top:0;font-size:19px}.inline{display:inline}.error{color:#a01c30}@media(max-width:700px){main{padding:15px}.layout{grid-template-columns:1fr}.metrics{gap:6px}.tile{padding:10px}.num{font-size:23px}}"""
def render(crm,token='',error=''):
    rows=crm.list()
    e=lambda x: escape(str(x),quote=True)
    def action(i,act,label):
        return f'<form class="inline" method="post"><input type="hidden" name="csrf" value="{e(token)}"><input type="hidden" name="id" value="{i}"><button name="action" value="{act}">{label}</button></form>'
    cards=[]
    for r in rows:
        info=qualify(r)
        reasons=' · '.join(f'{e(k)} +{n}' for k,n in info['reasons'])
        controls='' if r['opted_out'] or not r['score'] else action(r['id'],'draft','Prepare draft')
        if r['source'] and r['evidence'] and not r['verified']: controls+=action(r['id'],'verify','Check source')
        if r['stage']=='Draft review': controls+=action(r['id'],'approve','Approve for export')
        draft=f'<details open><summary>Outreach draft</summary><div class="draft">{e(r["draft"])}</div></details>' if r['draft'] else ''
        cards.append(f'<article><div class="line"><div><strong>{e(r["company"])}</strong><div class="muted">{e(r["domain"])} · {e(r["stage"])}</div></div><span class="score">{r["score"]}</span></div><p class="small">{e(r["evidence"])}<br><span class="muted">{e(r["source"])}</span></p><p class="small">{reasons or "No qualified evidence"}</p>{controls}{draft}</article>')
    audit=''.join(f'<li>{e(x["at"])} · Account {x["account_id"]} · {e(x["action"])}</li>' for x in crm.audit()[:20])
    return f'''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>LeadOS | Account intelligence</title><style>{STYLE}</style><main><header><div><h1>LeadOS</h1><p>Evidence-first account qualification and CRM</p></div><span class="tag">Local demo · no sending</span></header>
    <div class="metrics"><div class="tile"><div class="muted">Unique accounts</div><div class="num">{len(rows)}</div></div><div class="tile"><div class="muted">Qualified (75+)</div><div class="num">{sum(r['score']>=75 and not r['opted_out'] for r in rows)}</div></div><div class="tile"><div class="muted">Approved drafts</div><div class="num">{sum(r['stage']=='Approved' for r in rows)}</div></div></div>
    <div class="layout"><section><h2>Add or enrich an account</h2><p class="small">Enter public company-level evidence. Matching domains merge into one record.</p><p class="error">{e(error)}</p><form method="post"><input type="hidden" name="csrf" value="{e(token)}"><label>Company<input name="company" required maxlength="100"></label><label>Domain<input name="domain" required placeholder="company.example"></label><label>Industry<select name="industry"><option>software</option><option>saas</option><option>ecommerce</option><option>retail</option><option>other</option></select></label><label>Estimated headcount<input type="number" name="employees" min="0" value="0" required></label><label>Evidence<textarea name="evidence" rows="3" maxlength="1500"></textarea></label><label>Source URL<input name="source" type="url"></label><label><input type="checkbox" name="opt_out" value="true" style="width:auto"> Suppress outreach permanently</label><br><button name="action" value="upsert">Save account</button></form></section>
    <div><div class="line"><h2>Account pipeline</h2><a class="btn" href="/export">Export approved</a></div>{''.join(cards) or '<article>No accounts yet. Add one using the form.</article>'}<section><h2>Activity log</h2><ul class="small">{audit}</ul></section></div></div></main></html>'''

def serve(path='leados.db',port=8765):
    crm=CRM(path)
    token=secrets.token_urlsafe(24)
    class Handler(BaseHTTPRequestHandler):
        def reply(self,body,status=200,kind='text/html; charset=utf-8'):
            self.send_response(status);self.send_header('Content-Type',kind)
            self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY')
            self.end_headers();self.wfile.write(body.encode())
        def do_GET(self):
            if self.path=='/':
                self.reply(render(crm,token))
            elif self.path=='/export':
                buf=io.StringIO();w=csv.writer(buf);w.writerow(['company','domain','draft'])
                def safe(s): return "'"+s if s.lstrip().startswith(('=','+','-','@')) else s
                for r in crm.list():
                    if r['stage']=='Approved' and not r['opted_out']: w.writerow([safe(r[k]) for k in ('company','domain','draft')])
                self.reply(buf.getvalue(),kind='text/csv; charset=utf-8')
            else: self.reply('Not found',404)
        def do_POST(self):
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=20000: raise ValueError('Invalid request length')
                p={k:v[0] for k,v in parse_qs(self.rfile.read(n).decode(),keep_blank_values=True).items()}
                if not secrets.compare_digest(p.get('csrf',''),token): self.reply('Forbidden',403);return
                act=p.get('action')
                if act=='upsert': crm.upsert(p)
                elif act=='verify':
                    if not crm.verify(int(p['id'])): raise ValueError('That quote was not found on the source page')
                elif act=='draft': crm.draft(int(p['id']))
                elif act=='approve': crm.approve(int(p['id']))
                else: raise ValueError('Unknown action')
                self.send_response(303);self.send_header('Location','/');self.end_headers()
            except (ValueError,KeyError,UnicodeError) as exc: self.reply(render(crm,token,str(exc)),400)
    print(f'Local demo: http://127.0.0.1:{port}')
    HTTPServer(('127.0.0.1',port),Handler).serve_forever()
if __name__=='__main__':
    serve()
