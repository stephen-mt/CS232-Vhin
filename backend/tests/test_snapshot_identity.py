from pathlib import Path
import sys
import duckdb

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"scripts"))
from seed_demo import logical_snapshot_id


def test_logical_identity_ignores_layout_and_insertion_order(tmp_path):
    ids=[]
    for n,rows in enumerate(([(1,"a"),(2,"b")],[(2,"b"),(1,"a")])):
        c=duckdb.connect(str(tmp_path/f"{n}.duckdb"))
        c.execute("CREATE TABLE facts(id INTEGER, value VARCHAR)")
        c.executemany("INSERT INTO facts VALUES (?,?)",rows)
        ids.append(logical_snapshot_id(c,{"facts":{}}))
        c.execute("UPDATE facts SET value='changed' WHERE id=2")
        assert logical_snapshot_id(c,{"facts":{}})!=ids[-1]
        c.close()
    assert ids[0]==ids[1]
