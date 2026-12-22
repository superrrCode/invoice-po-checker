"""Durable task coordination: transactional claims, expiry, fencing, review."""
import json, sqlite3, time, uuid
from contextlib import contextmanager

class Conflict(Exception): pass

def encode(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)

class Queue:
    def __init__(self,path,clock=time.time):
        self.path=path; self.clock=clock
        with self.connect() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript("""
            CREATE TABLE IF NOT EXISTS tasks(
              id INTEGER PRIMARY KEY, key TEXT UNIQUE NOT NULL, payload TEXT NOT NULL,
              state TEXT NOT NULL DEFAULT 'queued', requires_review INTEGER NOT NULL,
              max_attempts INTEGER NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
              worker TEXT, token TEXT, lease_until REAL, result TEXT
            );
            CREATE TABLE IF NOT EXISTS events(
              id INTEGER PRIMARY KEY, task_id INTEGER NOT NULL REFERENCES tasks(id),
              kind TEXT NOT NULL, at REAL NOT NULL, detail TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_tasks_available ON tasks(state,lease_until,id);
            """)
    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path,timeout=20,isolation_level=None)
        db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try: yield db
        finally: db.close()
    @contextmanager
    def tx(self):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            try: yield db; db.commit()
            except BaseException: db.rollback(); raise
    def _event(self,db,i,kind,now,detail=None):
        db.execute('INSERT INTO events(task_id,kind,at,detail) VALUES(?,?,?,?)',(i,kind,now,encode(detail or {})))
    def submit(self,key,payload,review=False,max_attempts=3):
        if not isinstance(key,str) or not key.strip() or not isinstance(payload,dict) or type(max_attempts) is not int or not 1<=max_attempts<=20:
            raise ValueError('Invalid task')
        spec=(encode(payload),int(bool(review)),max_attempts)
        with self.tx() as db:
            r=db.execute('SELECT * FROM tasks WHERE key=?',(key,)).fetchone()
            if r:
                if (r['payload'],r['requires_review'],r['max_attempts'])!=spec: raise Conflict('Idempotency key payload conflict')
                return r['id']
            i=db.execute('INSERT INTO tasks(key,payload,requires_review,max_attempts) VALUES(?,?,?,?)',(key,*spec)).lastrowid
            self._event(db,i,'submitted',self.clock()); return i
    def claim(self,worker,lease_seconds=30):
        if not isinstance(worker,str) or not worker.strip() or not 0<lease_seconds<=3600: raise ValueError('Invalid lease')
        with self.tx() as db:
            now=self.clock()
            depleted=db.execute("SELECT id FROM tasks WHERE state='running' AND lease_until<=? AND attempts>=max_attempts",(now,)).fetchall()
            for r in depleted:
                db.execute("UPDATE tasks SET state='dead',token=NULL WHERE id=?",(r['id'],))
                self._event(db,r['id'],'dead',now)
            r=db.execute("SELECT * FROM tasks WHERE (state='queued' OR (state='running' AND lease_until<=?)) AND attempts<max_attempts ORDER BY id LIMIT 1",(now,)).fetchone()
            if not r: return None
            token=uuid.uuid4().hex
            db.execute("UPDATE tasks SET state='running',worker=?,token=?,lease_until=?,attempts=attempts+1 WHERE id=?",(worker,token,now+lease_seconds,r['id']))
            self._event(db,r['id'],'claimed',now,{'worker':worker,'attempt':r['attempts']+1,'recovered':r['state']=='running'})
            return {'id':r['id'],'key':r['key'],'payload':json.loads(r['payload']),'token':token,'attempts':r['attempts']+1}
    def finish(self,i,token,result):
        if not isinstance(result,dict): raise ValueError('Result must be an object')
        data=encode(result)
        with self.tx() as db:
            now=self.clock()
            r=db.execute('SELECT * FROM tasks WHERE id=?',(i,)).fetchone()
            if not r or not token or r['token']!=token: raise Conflict('Invalid or stale lease')
            if r['state'] in ('done','review','rejected') and r['result']==data: return
            if r['state']!='running' or r['lease_until']<=now: raise Conflict('Lease expired or task finalized')
            state='review' if r['requires_review'] else 'done'
            db.execute('UPDATE tasks SET state=?, result=? WHERE id=?',(state,data,i))
            self._event(db,i,'completed',now)
    def _held(self,db,i,token,now):
        """Return the task only if this token still holds a live lease on it."""
        r=db.execute('SELECT * FROM tasks WHERE id=?',(i,)).fetchone()
        if not r or not token or r['token']!=token or r['state']!='running' or r['lease_until']<=now:
            raise Conflict('Lease is not held by this token')
        return r
    def heartbeat(self,i,token,lease_seconds=30):
        """Extend a live lease so a long task is not handed to someone else."""
        if not 0<lease_seconds<=3600: raise ValueError('Invalid lease')
        with self.tx() as db:
            now=self.clock(); self._held(db,i,token,now)
            db.execute('UPDATE tasks SET lease_until=? WHERE id=?',(now+lease_seconds,i))
            return now+lease_seconds
    def fail(self,i,token,error,retry=True):
        """Report a failure. Requeue while attempts remain, otherwise mark the task dead."""
        if not isinstance(error,str) or not error.strip() or type(retry) is not bool: raise ValueError('Describe the failure')
        with self.tx() as db:
            now=self.clock(); r=self._held(db,i,token,now)
            state='queued' if retry and r['attempts']<r['max_attempts'] else 'dead'
            db.execute('UPDATE tasks SET state=?,token=NULL,lease_until=NULL WHERE id=?',(state,i))
            self._event(db,i,'failed',now,{'error':error[:500],'state':state})
            return state
    def review(self,i,approve):
        if type(approve) is not bool: raise ValueError('Approval must be boolean')
        with self.tx() as db:
            r=db.execute('SELECT state FROM tasks WHERE id=?',(i,)).fetchone()
            if not r or r['state']!='review': raise Conflict('Task not waiting for review')
            db.execute('UPDATE tasks SET state=? WHERE id=?',('done' if approve else 'rejected',i))
            self._event(db,i,'approved' if approve else 'rejected',self.clock())
    def list(self):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT id,key,state,attempts,worker,result FROM tasks ORDER BY id')]
    def events(self,i):
        with self.connect() as db:
            return [dict(r) for r in db.execute('SELECT kind,at,detail FROM events WHERE task_id=? ORDER BY id',(i,))]
