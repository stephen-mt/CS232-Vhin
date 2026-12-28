"""Single-writer session state and executed artifacts."""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .context import dump, uid, now

ALL_TOOLS=["ontology_search","ontology_get_asset_info","ontology_list_domains","execute_metric","execute_sql","inspect_result","ontology_create_page"]
class Workspace:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        with self.db(True) as db:
            db.executescript("""CREATE TABLE IF NOT EXISTS profiles(id TEXT PRIMARY KEY,data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,profile_id TEXT NOT NULL REFERENCES profiles(id),title TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS turns(id TEXT PRIMARY KEY,session_id TEXT NOT NULL REFERENCES sessions(id),question TEXT NOT NULL,status TEXT NOT NULL,data TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS results(id TEXT PRIMARY KEY,session_id TEXT NOT NULL REFERENCES sessions(id),data TEXT NOT NULL,created_at TEXT NOT NULL);
            CREATE UNIQUE INDEX IF NOT EXISTS one_running_turn ON turns(session_id) WHERE status='running';""")
            db.execute("UPDATE turns SET status='failed',data=? WHERE status='running'",(dump({"error":"Interrupted by API restart"}),))
            p={"id":"retail","name":"Retail analyst","instructions":"Use the certified retail policies to answer sales questions.","domains":["retail"],"datasets":["sales"],"tools":ALL_TOOLS,"mode":"multimodal_ontorank"}
            if os.getenv("VHIN_BOOTSTRAP_DEMO","on")=="on":db.execute("INSERT OR IGNORE INTO profiles VALUES(?,?)",(p["id"],dump(p)))
    @contextmanager
    def db(self,write=False):
        db=sqlite3.connect(self.path,timeout=8);db.row_factory=sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL");db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:db.execute("BEGIN IMMEDIATE")
            yield db
            if write:db.commit()
        except BaseException:
            if write:db.rollback()
            raise
        finally:db.close()
    def profiles(self):
        with self.db() as db:return [json.loads(r[0]) for r in db.execute("SELECT data FROM profiles ORDER BY id")]
    def profile(self,ident):
        with self.db() as db:
            row=db.execute("SELECT data FROM profiles WHERE id=?",(ident,)).fetchone()
            if not row:raise KeyError(ident)
            return json.loads(row[0])
    def save_profile(self,p):
        with self.db(True) as db:
            # Profiles are immutable after sessions exist: new scopes need new profile IDs.
            if db.execute("SELECT 1 FROM sessions WHERE profile_id=?",(p["id"],)).fetchone():raise ValueError("Create a new profile to change an active session's scope")
            db.execute("INSERT INTO profiles VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",(p["id"],dump(p)))
        return p
    def new_session(self,p):
        self.profile(p);s={"id":uid(),"profile_id":p,"title":"New conversation","created_at":now()}
        with self.db(True) as db:db.execute("INSERT INTO sessions VALUES(?,?,?,?)",tuple(s.values()))
        return s
    def sessions(self,p=None):
        with self.db() as db:return [dict(r) for r in db.execute("SELECT * FROM sessions WHERE (? IS NULL OR profile_id=?) ORDER BY created_at DESC",(p,p))]
    def session(self,s):
        with self.db() as db:
            r=db.execute("SELECT * FROM sessions WHERE id=?",(s,)).fetchone()
            if not r:raise KeyError(s)
            return dict(r)|{"turns":[{k:t[k] for k in ("id","session_id","question","status","created_at")}|json.loads(t["data"]) for t in db.execute("SELECT * FROM turns WHERE session_id=? ORDER BY created_at",(s,))]}
    def start(self,s,q):
        t=uid()
        with self.db(True) as db:
            try:db.execute("INSERT INTO turns VALUES(?,?,?,'running','{}',?)",(t,s,q,now()))
            except sqlite3.IntegrityError as e:raise ValueError("Session already has a running turn") from e
            db.execute("UPDATE sessions SET title=? WHERE id=? AND title='New conversation'",(q[:75],s))
        return t
    def finish(self,t,status,data):
        with self.db(True) as db:db.execute("UPDATE turns SET status=?,data=? WHERE id=? AND status='running'",(status,dump(data),t))
    def save_result(self,s,result):
        r={**result,"id":uid()}
        with self.db(True) as db:db.execute("INSERT INTO results VALUES(?,?,?,?)",(r["id"],s,dump(r),now()))
        return r
    def discuss_result(self,source,result_id):
        """Create a new conversation with only the explicitly selected artifact."""
        with self.db(True) as db:
            session=db.execute("SELECT profile_id FROM sessions WHERE id=?",(source,)).fetchone()
            row=db.execute("SELECT data FROM results WHERE id=? AND session_id=?",(result_id,source)).fetchone()
            if not session or not row:raise KeyError(result_id)
            target=uid();copy=json.loads(row["data"]);copy["id"]=uid()
            copy["copied_from"]={"session_id":source,"result_id":result_id}
            db.execute("INSERT INTO sessions VALUES(?,?,?,?)",(target,session["profile_id"],"Discuss query result",now()))
            db.execute("INSERT INTO results VALUES(?,?,?,?)",(copy["id"],target,dump(copy),now()))
        return {"session_id":target,"result_id":copy["id"]}
    def result(self,s,r):
        with self.db() as db:
            row=db.execute("SELECT data FROM results WHERE id=? AND session_id=?",(r,s)).fetchone()
            if not row:raise KeyError(r)
            return json.loads(row[0])

    def results(self,s):
        with self.db() as db:
            out=[]
            for r in db.execute("SELECT data,created_at FROM results WHERE session_id=? ORDER BY created_at DESC LIMIT 100",(s,)):
                data=json.loads(r["data"])
                out.append({k:data[k] for k in ("id","sql","row_count","snapshot_id","truncated") if k in data}|{"created_at":r["created_at"]})
            return out
