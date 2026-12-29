"""IntakeGuard — local, synthetic customer data intake reliability prototype."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

FIELDS = {"id", "amount_cents", "currency", "event_date"}
KEY = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
MAX_PAGES = 1000
MAX_ROWS = 5000

class Retryable(Exception):
    """Temporary upstream failure."""

class TransferError(Exception):
    """Permanent transfer issue or invalid configuration."""

@dataclass(frozen=True)
class Page:
    records: list
    next_cursor: str | None

@dataclass(frozen=True)
class Manifest:
    count: int
    amount_cents: int

def validate(row):
    """Return a non-sensitive reason code, never the original value."""
    if not isinstance(row, dict) or set(row) != FIELDS: return "SCHEMA"
    if not isinstance(row["id"], str) or not KEY.fullmatch(row["id"]): return "ID"
    if type(row["amount_cents"]) is not int or not 0 <= row["amount_cents"] <= 10**12: return "AMOUNT"
    if row["currency"] != "USD": return "CURRENCY"
    try:
        if not isinstance(row["event_date"], str) or date.fromisoformat(row["event_date"]).isoformat() != row["event_date"]: return "DATE"
    except ValueError: return "DATE"
    return None

def digest(row):
    return hashlib.sha256(json.dumps(row, sort_keys=True,separators=(",",":")).encode()).hexdigest()

class HttpSource:
    """Read a paginated JSON API. Demo uses local HTTP; remote requires HTTPS."""
    def __init__(self, base_url, timeout=5):
        u=urlsplit(base_url)
        if u.scheme!="https" and not (u.scheme=="http" and u.hostname in ("127.0.0.1","localhost")):
            raise TransferError("remote source must use HTTPS")
        if u.query or u.fragment or u.username or u.password: raise TransferError("use a clean source URL")
        self.base_url=base_url
        self.timeout=timeout
    def fetch(self,cursor):
        try:
            with urlopen(self.base_url+"?"+urlencode({"cursor":cursor}),timeout=self.timeout) as response:
                raw=response.read(2_000_001)
                if len(raw)>2_000_000: raise TransferError("page exceeds byte limit")
                payload=json.loads(raw)
        except HTTPError as e:
            if e.code in (429,500,502,503,504): raise Retryable("temporary HTTP failure") from None
            raise TransferError("upstream rejected request") from None
        except (URLError, TimeoutError): raise Retryable("upstream connection failed") from None
        except (ValueError,UnicodeError): raise TransferError("invalid JSON response") from None
        if not isinstance(payload,dict) or set(payload)!={"records","next_cursor"}: raise TransferError("bad page schema")
        return Page(payload["records"],payload["next_cursor"])

SCHEMA = """
CREATE TABLE IF NOT EXISTS batches (
 tenant TEXT, batch TEXT, expected_count INTEGER NOT NULL, expected_cents INTEGER NOT NULL,
 cursor TEXT, state TEXT NOT NULL DEFAULT 'RUNNING', pages INTEGER NOT NULL DEFAULT 0,
 duplicates INTEGER NOT NULL DEFAULT 0, invalid INTEGER NOT NULL DEFAULT 0,
 conflicts INTEGER NOT NULL DEFAULT 0, retries INTEGER NOT NULL DEFAULT 0,
 reason TEXT, PRIMARY KEY(tenant,batch));
CREATE TABLE IF NOT EXISTS records (
 tenant TEXT, batch TEXT, id TEXT, amount_cents INTEGER NOT NULL,
 currency TEXT NOT NULL, event_date TEXT NOT NULL, fingerprint TEXT NOT NULL,
 PRIMARY KEY(tenant,batch,id));
CREATE TABLE IF NOT EXISTS checkpoints (
 tenant TEXT, batch TEXT, cursor TEXT, PRIMARY KEY(tenant,batch,cursor));
CREATE TABLE IF NOT EXISTS rejects (
 tenant TEXT, batch TEXT, page INTEGER, row_index INTEGER, code TEXT NOT NULL,
 PRIMARY KEY(tenant,batch,page,row_index));
"""

class Intake:
    def __init__(self, db, sleep=time.sleep, max_attempts=3):
        self.db=Path(db)
        self.sleep=sleep
        self.max_attempts=max_attempts
        if not 1<=max_attempts<=10: raise ValueError("max_attempts 1..10")
        with self.connection() as con: con.executescript(SCHEMA)
    @contextmanager
    def connection(self):
        con=sqlite3.connect(self.db,timeout=5)
        con.row_factory=sqlite3.Row
        try:
            with con: yield con
        finally: con.close()
    def _read(self, con, key):
        return con.execute("SELECT * FROM batches WHERE tenant=? AND batch=?",key).fetchone()
    def _pause(self,key,cursor,reason):
        with self.connection() as con:
            con.execute("UPDATE batches SET state='PAUSED',reason=? WHERE tenant=? AND batch=? AND cursor=? AND state='RUNNING'",(reason,*key,cursor))
    def _fetch(self,source,cursor,key):
        for attempt in range(self.max_attempts):
            try: return source.fetch(cursor)
            except Retryable:
                with self.connection() as con:
                    con.execute("UPDATE batches SET retries=retries+1 WHERE tenant=? AND batch=?",key)
                if attempt+1==self.max_attempts: raise TransferError("RETRY_EXHAUSTED") from None
                self.sleep(min(2**attempt,8))
        raise AssertionError("unreachable")
    def run(self,tenant,batch,source,manifest):
        if not (isinstance(tenant,str) and KEY.fullmatch(tenant) and isinstance(batch,str) and KEY.fullmatch(batch)): raise TransferError("invalid tenant or batch")
        if type(manifest.count) is not int or not 0<=manifest.count<=MAX_PAGES*MAX_ROWS or type(manifest.amount_cents) is not int or not 0<=manifest.amount_cents<=2**63-1: raise TransferError("invalid manifest")
        key=(tenant,batch)
        with self.connection() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("INSERT OR IGNORE INTO batches(tenant,batch,expected_count,expected_cents,cursor) VALUES (?,?,?,?,'start')",(*key,manifest.count,manifest.amount_cents))
            b=self._read(con,key)
            if (b["expected_count"],b["expected_cents"])!=(manifest.count,manifest.amount_cents): raise TransferError("manifest changed; start a new batch")
            if b["state"]=="PAUSED": con.execute("UPDATE batches SET state='RUNNING',reason=NULL WHERE tenant=? AND batch=?",key)
        while True:
            with self.connection() as con: b=self._read(con,key)
            if b["state"]!="RUNNING": return self.report(*key)
            cursor=b["cursor"]
            if b["pages"]>=MAX_PAGES:
                self._pause(key,cursor,"PAGE_LIMIT"); return self.report(*key)
            try:
                page=self._fetch(source,cursor,key)
                if not isinstance(page,Page) or not isinstance(page.records,list) or len(page.records)>MAX_ROWS: raise TransferError("BAD_PAGE")
                nxt=page.next_cursor
                if nxt is not None and (not isinstance(nxt,str) or not KEY.fullmatch(nxt)): raise TransferError("BAD_CURSOR")
                with self.connection() as con:
                    con.execute("BEGIN IMMEDIATE")
                    current=self._read(con,key)
                    if current["state"]!="RUNNING" or current["cursor"]!=cursor: continue
                    if nxt==cursor or (nxt is not None and con.execute("SELECT 1 FROM checkpoints WHERE tenant=? AND batch=? AND cursor=?",(*key,nxt)).fetchone()):
                        raise TransferError("CURSOR_CYCLE")
                    invalid=duplicates=conflicts=0
                    page_num=current["pages"]+1
                    for i,row in enumerate(page.records,1):
                        reason=validate(row)
                        if reason:
                            invalid+=1
                            con.execute("INSERT INTO rejects VALUES (?,?,?,?,?)",(*key,page_num,i,reason))
                            continue
                        fp=digest(row)
                        old=con.execute("SELECT fingerprint FROM records WHERE tenant=? AND batch=? AND id=?",(*key,row["id"])).fetchone()
                        if old:
                            if old["fingerprint"]==fp: duplicates+=1
                            else:
                                conflicts+=1
                                con.execute("INSERT INTO rejects VALUES (?,?,?,?,?)",(*key,page_num,i,"CONFLICT"))
                            continue
                        con.execute("INSERT INTO records VALUES (?,?,?,?,?,?,?)",(*key,row["id"],row["amount_cents"],row["currency"],row["event_date"],fp))
                    con.execute("INSERT INTO checkpoints VALUES (?,?,?)",(*key,cursor))
                    con.execute("UPDATE batches SET cursor=?,pages=pages+1,duplicates=duplicates+?,invalid=invalid+?,conflicts=conflicts+? WHERE tenant=? AND batch=?",(nxt,duplicates,invalid,conflicts,*key))
                    if nxt is None:
                        count,total=con.execute("SELECT COUNT(*),COALESCE(SUM(amount_cents),0) FROM records WHERE tenant=? AND batch=?",key).fetchone()
                        row=self._read(con,key)
                        status="COMPLETE" if (count,total)==(manifest.count,manifest.amount_cents) and not row["invalid"] and not row["conflicts"] else "REVIEW"
                        con.execute("UPDATE batches SET state=? WHERE tenant=? AND batch=?",(status,*key))
            except TransferError as e:
                # Do not copy arbitrary upstream exception messages into a user report.
                code=str(e)
                allowed={"RETRY_EXHAUSTED","BAD_PAGE","BAD_CURSOR","CURSOR_CYCLE"}
                self._pause(key,cursor,code if code in allowed else "UPSTREAM_INVALID")
                return self.report(*key)
    def report(self,tenant,batch):
        key=(tenant,batch)
        with self.connection() as con:
            b=self._read(con,key)
            if not b: raise TransferError("batch not found")
            count,total=con.execute("SELECT COUNT(*),COALESCE(SUM(amount_cents),0) FROM records WHERE tenant=? AND batch=?",key).fetchone()
            reasons={r[0]:r[1] for r in con.execute("SELECT code,COUNT(*) FROM rejects WHERE tenant=? AND batch=? GROUP BY code ORDER BY code",key)}
        matching=(count,total)==(b["expected_count"],b["expected_cents"])
        status=b["state"]
        next_action={"COMPLETE":"Reconciled. Customer can review and approve the batch.","PAUSED":"Resolve the transfer issue and rerun the same batch to resume.","REVIEW":"Review quarantined records and reconciliation totals; correct source data in a new batch.","RUNNING":"Transfer is still in progress."}[status]
        return dict(tenant=tenant,batch=batch,status=status,pages=b["pages"],accepted=count,accepted_cents=total,expected_count=b["expected_count"],expected_cents=b["expected_cents"],manifest_matches=matching,duplicate=b["duplicates"],invalid=b["invalid"],conflict=b["conflicts"],retry_attempts=b["retries"],quarantine_reasons=reasons,blocking_reason=b["reason"],next_action=next_action)

def demo_source():
    class Demo:
        def fetch(self,cursor): return pages[cursor]
    def row(id,amount): return dict(id=id,amount_cents=amount,currency="USD",event_date="2026-12-28")
    pages={"start":Page([row("a",100),row("b",200)],"p2"),
           "p2":Page([row("b",200),row("c",300),row("a",900),dict(row("bad",400),amount_cents="invalid")],None)}
    return Demo(),Manifest(3,600)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",default="demo.sqlite")
    p.add_argument("--tenant",default="demo")
    p.add_argument("--batch",default="example")
    p.add_argument("--url",help="HTTPS paginated source URL, or local HTTP fixture")
    p.add_argument("--expected-count",type=int)
    p.add_argument("--expected-cents",type=int)
    p.add_argument("--report",help="write aggregate JSON report")
    args=p.parse_args()
    if args.url:
        if args.expected_count is None or args.expected_cents is None: p.error("URL requires both manifest totals")
        source,manifest=HttpSource(args.url),Manifest(args.expected_count,args.expected_cents)
    else: source,manifest=demo_source()
    report=Intake(args.db).run(args.tenant,args.batch,source,manifest)
    data=json.dumps(report,indent=2,sort_keys=True)
    print(data)
    if args.report: Path(args.report).write_text(data+"\n")
    return 0 if report["status"]=="COMPLETE" else 2 if report["status"]=="REVIEW" else 3

if __name__=="__main__": raise SystemExit(main())
