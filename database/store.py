import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, name TEXT NOT NULL, digest TEXT UNIQUE NOT NULL, created TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS chunks(id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id), location TEXT NOT NULL, text TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS datasets(id INTEGER PRIMARY KEY, name TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('train','test')), digest TEXT NOT NULL, rows_json TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(digest,role));
            CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY, created TEXT NOT NULL, operator TEXT NOT NULL, shift TEXT NOT NULL, equipment TEXT NOT NULL, observation TEXT NOT NULL, status TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, created TEXT NOT NULL, question TEXT NOT NULL, answer TEXT NOT NULL, verdict TEXT NOT NULL, note TEXT NOT NULL);
            """)
            columns={r[1] for r in db.execute("PRAGMA table_info(documents)")}
            if "index_version" not in columns:
                db.execute("ALTER TABLE documents ADD COLUMN index_version INTEGER NOT NULL DEFAULT 1")
            if "pdf_content" not in columns:
                db.execute("ALTER TABLE documents ADD COLUMN pdf_content BLOB")
    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    def add_document(self, name, digest, chunks, pdf_content=None):
        with self.connect() as db:
            old=db.execute("SELECT id,index_version FROM documents WHERE digest=?",(digest,)).fetchone()
            if old and old["index_version"]>=2:
                return {"id":old["id"],"duplicate":True,"chunks":0,"reindexed":False}
            if old:
                docid=old["id"]
                db.execute("DELETE FROM chunks WHERE document_id=?",(docid,))
                db.execute("UPDATE documents SET name=?,index_version=2,pdf_content=? WHERE id=?",(name,pdf_content,docid))
            else:
                docid=db.execute("INSERT INTO documents(name,digest,created,index_version,pdf_content) VALUES(?,?,?,2,?)",(name,digest,now(),pdf_content)).lastrowid
            db.executemany("INSERT INTO chunks(document_id,location,text) VALUES(?,?,?)",[(docid,loc,text) for loc,text in chunks])
            return {"id":docid,"duplicate":False,"chunks":len(chunks),"reindexed":bool(old)}
    def documents(self):
        with self.connect() as db:
            return [dict(x) for x in db.execute("SELECT d.id,d.name,d.created,d.index_version,(d.pdf_content IS NOT NULL) has_pdf,count(c.id) chunks FROM documents d LEFT JOIN chunks c ON c.document_id=d.id GROUP BY d.id ORDER BY d.id DESC")]
    def chunks(self):
        with self.connect() as db:
            return [dict(x) for x in db.execute("SELECT c.id,c.document_id,d.name,c.location,c.text,d.index_version,(d.pdf_content IS NOT NULL) has_pdf FROM chunks c JOIN documents d ON d.id=c.document_id ORDER BY c.id")]
    def pdf(self,docid):
        with self.connect() as db:
            row=db.execute("SELECT pdf_content FROM documents WHERE id=?",(docid,)).fetchone()
            return row["pdf_content"] if row else None
    def add_dataset(self,name,role,digest,rows):
        with self.connect() as db:
            other = db.execute("SELECT id,role FROM datasets WHERE digest=?", (digest,)).fetchone()
            if other:
                if other["role"] != role:
                    raise ValueError("Identical file cannot be assigned to training and test.")
                return {"id":other["id"],"duplicate":True,"rows":len(rows)}
            id_ = db.execute("INSERT INTO datasets(name,role,digest,rows_json,created) VALUES(?,?,?,?,?)",(name,role,digest,json.dumps(rows,allow_nan=False),now())).lastrowid
            return {"id":id_,"duplicate":False,"rows":len(rows)}
    def datasets(self):
        with self.connect() as db:
            result=[]
            for row in db.execute("SELECT id,name,role,rows_json,created FROM datasets ORDER BY id DESC"):
                rows=json.loads(row["rows_json"])
                result.append({"id":row["id"],"name":row["name"],"role":row["role"],"created":row["created"],"rows":len(rows),"columns":list(rows[0])})
            return result
    def dataset(self,id_):
        with self.connect() as db:
            row=db.execute("SELECT * FROM datasets WHERE id=?", (id_,)).fetchone()
            if not row: raise ValueError("Dataset not found.")
            return dict(row)|{"rows":json.loads(row["rows_json"])}
    def add_log(self,operator,shift,equipment,observation,status):
        with self.connect() as db:
            return db.execute("INSERT INTO logs(created,operator,shift,equipment,observation,status) VALUES(?,?,?,?,?,?)",(now(),operator,shift,equipment,observation,status)).lastrowid
    def logs(self):
        with self.connect() as db:
            return [dict(x) for x in db.execute("SELECT * FROM logs ORDER BY id DESC")]
    def add_feedback(self,question,answer,verdict,note):
        with self.connect() as db:
            return db.execute("INSERT INTO feedback(created,question,answer,verdict,note) VALUES(?,?,?,?,?)",(now(),question,answer,verdict,note)).lastrowid
    def feedback(self):
        with self.connect() as db:
            return [dict(x) for x in db.execute("SELECT * FROM feedback ORDER BY id DESC")]
