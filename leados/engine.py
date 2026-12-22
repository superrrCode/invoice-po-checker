"""Evidence-first account scoring and local CRM. No messages are transmitted."""
import re
import sqlite3
from urllib.parse import urlsplit
from datetime import datetime, timezone
from verify import fetch_text, quote_on_page

def normalize_domain(value):
    value=str(value).strip().lower()
    domain=urlsplit(value if '://' in value else 'https://'+value).hostname or ''
    domain=domain.removeprefix('www.').rstrip('.')
    if not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}',domain):
        raise ValueError('Enter a valid company domain')
    return domain

def qualify(row, verified=None):
    source=str(row.get('source','')).strip()
    evidence=str(row.get('evidence','')).strip()
    if not evidence or urlsplit(source).scheme not in ('https','http') or not urlsplit(source).hostname:
        return {'score':0,'reasons':[]}
    # A link alone proves little: full points need the quote to be found on the page.
    if verified is None: verified=bool(row.get('verified'))
    reasons=[('Quote found on source page',40) if verified else ('Source link supplied, not checked',10)]
    if str(row.get('industry','')).lower() in ('software','saas','ecommerce','retail'):
        reasons.append(('Target industry',25))
    if 10 <= int(row.get('employees',0)) <= 500:
        reasons.append(('Target headcount',20))
    if re.search(r'\b(hiring|expansion|launch|automation|support)\b',evidence,re.I):
        reasons.append(('Relevant trigger',15))
    return {'score':sum(n for _,n in reasons),'reasons':reasons}

class CRM:
    def __init__(self,path='leados.db'):
        self.db=sqlite3.connect(path)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS accounts(id INTEGER PRIMARY KEY, domain TEXT UNIQUE NOT NULL, company TEXT NOT NULL, industry TEXT NOT NULL, employees INTEGER NOT NULL, evidence TEXT NOT NULL, source TEXT NOT NULL, score INTEGER NOT NULL, opted_out INTEGER NOT NULL DEFAULT 0, stage TEXT NOT NULL, draft TEXT NOT NULL DEFAULT '', verified INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, account_id INTEGER NOT NULL, action TEXT NOT NULL, at TEXT NOT NULL);
        """)
        if 'verified' not in [c[1] for c in self.db.execute('PRAGMA table_info(accounts)')]:
            with self.db: self.db.execute('ALTER TABLE accounts ADD COLUMN verified INTEGER NOT NULL DEFAULT 0')
    def _log(self,i,action):
        self.db.execute('INSERT INTO audit(account_id,action,at) VALUES(?,?,?)',(i,action,datetime.now(timezone.utc).isoformat()))
    def upsert(self,row):
        d=normalize_domain(row['domain'])
        company=str(row['company']).strip()
        if not company: raise ValueError('Company required')
        industry=str(row.get('industry','')).lower().strip()
        employees=int(row.get('employees',0))
        if employees<0: raise ValueError('Headcount must be nonnegative')
        evidence=str(row.get('evidence','')).strip()
        source=str(row.get('source','')).strip()
        opt=int(str(row.get('opt_out',False)).lower() in ('1','true','yes'))
        prior=self.db.execute('SELECT * FROM accounts WHERE domain=?',(d,)).fetchone()
        if prior: opt=max(opt,prior['opted_out'])
        # A check stays valid only while the quote and link it checked are unchanged.
        verified=bool(prior) and prior['verified'] and (prior['evidence'],prior['source'])==(evidence,source)
        score=qualify(dict(row,industry=industry,employees=employees),verified=bool(verified))['score']
        new=(company,industry,employees,evidence,source,score,opt)
        with self.db:
            if prior:
                i=prior['id']
                old=tuple(prior[k] for k in ('company','industry','employees','evidence','source','score','opted_out'))
                if new!=old:
                    self.db.execute('UPDATE accounts SET verified=? WHERE id=?',(int(bool(verified)),i))
                    self.db.execute("UPDATE accounts SET company=?,industry=?,employees=?,evidence=?,source=?,score=?,opted_out=?,stage=?,draft='' WHERE id=?",(*new,'Suppressed' if opt else 'Research',i))
                    self._log(i,'Account updated and draft invalidated')
            else:
                i=self.db.execute('INSERT INTO accounts(domain,company,industry,employees,evidence,source,score,opted_out,stage) VALUES(?,?,?,?,?,?,?,?,?)',(d,*new,'Suppressed' if opt else 'Research')).lastrowid
                self._log(i,'Account imported')
        return i
    def verify(self,i,fetch=fetch_text):
        r=self._get(i)
        if not r['evidence'] or not r['source']: raise ValueError('Evidence and source are required')
        found=quote_on_page(r['evidence'],fetch(r['source']))
        score=qualify(dict(r),verified=found)['score']
        with self.db:
            self.db.execute("UPDATE accounts SET verified=?,score=?,draft='',stage=? WHERE id=?",(int(found),score,'Suppressed' if r['opted_out'] else 'Research',i))
            self._log(i,'Quote found on source' if found else 'Quote not found on source')
        return found
    def list(self):
        return [dict(r) for r in self.db.execute('SELECT * FROM accounts ORDER BY score DESC, company')]
    def _get(self,i):
        r=self.db.execute('SELECT * FROM accounts WHERE id=?',(i,)).fetchone()
        if r is None: raise ValueError('Account not found')
        return r
    def draft(self,i):
        r=self._get(i)
        if r['opted_out'] or r['score']==0: raise ValueError('Suppressed or missing evidence')
        msg=f"Hello {r['company']} team,\n\nI noticed this public signal: {r['evidence']} ({r['source']}). Would exploring a support or workflow automation pilot be useful? Happy to share a short example.\n\nBest,\n[Your name]"
        with self.db:
            self.db.execute("UPDATE accounts SET draft=?,stage='Draft review' WHERE id=?",(msg,i))
            self._log(i,'Draft prepared')
        return msg
    def approve(self,i):
        r=self._get(i)
        if r['opted_out'] or r['stage']!='Draft review' or not r['draft']: raise ValueError('A non-suppressed draft is required')
        with self.db:
            self.db.execute("UPDATE accounts SET stage='Approved' WHERE id=?",(i,))
            self._log(i,'Approved for export only')
    def audit(self):
        return [dict(r) for r in self.db.execute('SELECT * FROM audit ORDER BY id DESC')]
