"""Create a fresh immutable snapshot from trusted CSV or Parquet tables."""
import argparse
import json
from pathlib import Path
from datetime import datetime,timezone
import re
import duckdb
from seed_demo import profile,logical_snapshot_id

def main():
    p=argparse.ArgumentParser();p.add_argument("directory",type=Path);p.add_argument("tables",nargs="+",help="name=/path/to/file.csv or .parquet");a=p.parse_args()
    a.directory.mkdir(parents=True,exist_ok=True)
    target=a.directory/"snapshot.duckdb"
    if target.exists() or (a.directory/"manifest.json").exists():raise FileExistsError("Use a new empty snapshot directory")
    conn=duckdb.connect(str(target))
    try:
        for value in a.tables:
            name,raw=value.split("=",1);path=Path(raw).resolve()
            if not re.fullmatch(r"[a-z_][a-z0-9_]*",name):raise ValueError("Use lower-case SQL identifiers")
            fn={".csv":"read_csv_auto",".parquet":"read_parquet"}.get(path.suffix.lower())
            if not fn or not path.is_file():raise ValueError("Expected local CSV or Parquet")
            conn.execute(f'CREATE TABLE "{name}" AS SELECT * FROM {fn}(?)',[str(path)])
        tables=profile(conn);snapshot_id=logical_snapshot_id(conn,tables)
    except Exception:
        conn.close();target.unlink(missing_ok=True);raise
    conn.close()
    (a.directory/"manifest.json").write_text(json.dumps({"snapshot_id":snapshot_id,"last_updated_at":datetime.now(timezone.utc).isoformat(),"tables":tables},indent=2))
if __name__=="__main__":main()
