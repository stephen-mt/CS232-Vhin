"""Local downstream analysis sessions, query artifacts and workspace knowledge."""
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .documents import dump, uid, now


class Workspace:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db(True) as db:
            db.executescript("""CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,title TEXT NOT NULL,settings TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS turns(id TEXT PRIMARY KEY,session_id TEXT NOT NULL REFERENCES sessions(id),question TEXT NOT NULL,status TEXT NOT NULL,data TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS results(id TEXT PRIMARY KEY,session_id TEXT NOT NULL REFERENCES sessions(id),data TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS knowledge(id TEXT PRIMARY KEY,data TEXT NOT NULL,revision INTEGER NOT NULL,updated_at TEXT NOT NULL);
            CREATE UNIQUE INDEX IF NOT EXISTS one_running_turn ON turns(session_id) WHERE status='running';""")
            db.execute("UPDATE turns SET status='failed',data=json_set(data,'$.error',?) WHERE status='running'",("Interrupted by API restart",))
    @contextmanager
    def db(self,write=False):
        db=sqlite3.connect(self.path,timeout=15);db.row_factory=sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL");db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:db.execute("BEGIN IMMEDIATE")
            yield db
            if write:db.commit()
        except BaseException:
            db.rollback();raise
        finally:db.close()
    def new_session(self,settings):
        s={"id":uid(),"title":"New conversation","settings":settings,"created_at":now()}
        with self.db(True) as db:db.execute("INSERT INTO sessions VALUES(?,?,?,?)",(s["id"],s["title"],dump(settings),s["created_at"]))
        return s
    def sessions(self):
        with self.db() as db:return [dict(r)|{"settings":json.loads(r["settings"])} for r in db.execute("SELECT * FROM sessions ORDER BY created_at DESC")]
    def session(self,s):
        with self.db() as db:
            r=db.execute("SELECT * FROM sessions WHERE id=?",(s,)).fetchone()
            if not r:raise KeyError(s)
            return dict(r)|{"settings":json.loads(r["settings"]),"turns":[{k:t[k] for k in ("id","question","status","created_at")}|json.loads(t["data"]) for t in db.execute("SELECT * FROM turns WHERE session_id=? ORDER BY created_at",(s,))]}

    def delete_session(self, session_id: str) -> bool:
        """Delete one session and its saved artifacts, unless a turn is running."""
        with self.db(True) as db:
            if not db.execute("SELECT 1 FROM sessions WHERE id=?", (session_id,)).fetchone():
                raise KeyError(session_id)
            if db.execute("SELECT 1 FROM turns WHERE session_id=? AND status='running'", (session_id,)).fetchone():
                return False
            db.execute("DELETE FROM results WHERE session_id=?", (session_id,))
            db.execute("DELETE FROM turns WHERE session_id=?", (session_id,))
            db.execute("DELETE FROM sessions WHERE id=?", (session_id,))
        return True

    def start(self,s,q):
        t=uid()
        with self.db(True) as db:
            if not db.execute("SELECT 1 FROM sessions WHERE id=?", (s,)).fetchone():
                raise KeyError(s)
            try:db.execute("INSERT INTO turns VALUES(?,?,?,'running','{}',?)",(t,s,q,now()))
            except sqlite3.IntegrityError as e:raise ValueError("Session already has a running turn") from e
            db.execute("UPDATE sessions SET title=? WHERE id=? AND title='New conversation'",(q[:75],s))
        return t
    def checkpoint(self,t,data):
        with self.db(True) as db:
            db.execute("UPDATE turns SET data=json_patch(data,?) WHERE id=? AND status='running'",(dump(data),t))
    def interrupt(self,t,error="Response stream interrupted"):
        with self.db(True) as db:
            db.execute("UPDATE turns SET status='failed',data=json_set(data,'$.error',?) WHERE id=? AND status='running'",(error,t))

    def finish(self,t,status,data):
        with self.db(True) as db:db.execute("UPDATE turns SET status=?,data=? WHERE id=? AND status='running'",(status,dump(data),t))
    def save_result(self,s,result):
        r={**result,"id":uid()}
        with self.db(True) as db:
            if not db.execute("SELECT 1 FROM sessions WHERE id=?", (s,)).fetchone():
                raise KeyError(s)
            db.execute("INSERT INTO results VALUES(?,?,?,?)",(r["id"],s,dump(r),now()))
        return r
    def result(self,s,r):
        with self.db() as db:
            row=db.execute("SELECT data FROM results WHERE id=? AND session_id=?",(r,s)).fetchone()
            if not row:raise KeyError(r)
            return json.loads(row[0])
    def results(self,s):
        self.session(s)
        with self.db() as db:
            return [{k:d[k] for k in ("id","sql","row_count","snapshot_id","truncated") if k in d}|{"created_at":r["created_at"]} for r in db.execute("SELECT data,created_at FROM results WHERE session_id=? ORDER BY created_at DESC LIMIT 100",(s,)) for d in [json.loads(r["data"])]]

    def recent_receipts(self, limit=20):
        with self.db() as db:
            return [(r["session_id"],json.loads(r["data"])) for r in db.execute(
                "SELECT session_id,data FROM results ORDER BY created_at DESC LIMIT ?",(limit,))]

    def knowledge(self):
        with self.db() as db:
            return [json.loads(r["data"])|{k:r[k] for k in ("id","revision","updated_at")}
                    for r in db.execute("SELECT * FROM knowledge ORDER BY updated_at DESC,id")]

    def save_knowledge(self,data,ident=None,revision=None):
        with self.db(True) as db:
            if ident is None:
                if db.execute("SELECT COUNT(*) FROM knowledge").fetchone()[0]>=50:
                    raise ValueError("Workspace limit: 50 knowledge entries")
                ident=uid();revision=1;updated=now()
                db.execute("INSERT INTO knowledge VALUES(?,?,?,?)",(ident,dump(data),revision,updated))
            else:
                updated=now()
                if not db.execute("UPDATE knowledge SET data=?,revision=revision+1,updated_at=? WHERE id=? AND revision=?",
                                  (dump(data),updated,ident,revision)).rowcount:
                    raise ValueError("Knowledge was changed or removed; refresh and try again")
                revision+=1
        return data|{"id":ident,"revision":revision,"updated_at":updated}

    def delete_knowledge(self,ident,revision):
        with self.db(True) as db:
            if not db.execute("DELETE FROM knowledge WHERE id=? AND revision=?",(ident,revision)).rowcount:
                raise ValueError("Knowledge was changed or removed; refresh and try again")
