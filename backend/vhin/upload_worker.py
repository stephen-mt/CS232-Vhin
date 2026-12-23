"""Convert a bounded uploaded CSV/Parquet into one trusted Parquet file."""
from __future__ import annotations
import json,os,re,resource,sys
from pathlib import Path

def main():
    if hasattr(os,"sched_getaffinity"):
        os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:2])
    resource.setrlimit(resource.RLIMIT_AS,(6*1024**3,6*1024**3))
    resource.setrlimit(resource.RLIMIT_CPU,(20,21))
    import duckdb
    path=Path(sys.argv[1]);out=Path(sys.argv[2])
    kind=sys.argv[3]
    if kind not in {"csv","parquet"}: raise ValueError("Unsupported format")
    with duckdb.connect() as c:
        c.execute("SET autoinstall_known_extensions=false")
        c.execute("SET autoload_known_extensions=false")
        c.execute("SET memory_limit='512MB'")
        c.execute("SET temp_directory=''")
        f="read_csv_auto" if kind=="csv" else "read_parquet"
        quoted="'"+str(path).replace("'","''")+"'"
        c.execute(f"CREATE TEMP VIEW input_data AS SELECT * FROM {f}({quoted})")
        columns=c.execute("DESCRIBE input_data").fetchall()
        if not 1<=len(columns)<=100: raise ValueError("Dataset must contain 1–100 columns")
        row_count=c.execute("SELECT count(*) FROM input_data").fetchone()[0]
        if not 1<=row_count<=100000: raise ValueError("Dataset must contain 1–100000 rows")
        mapping={"BOOLEAN":("BOOLEAN","boolean","boolean"),"BIGINT":("LONG","bigint","long"),"INTEGER":("INT","int","integer"),
            "DOUBLE":("DOUBLE","double","double"),"FLOAT":("FLOAT","float","float"),"DATE":("DATE","date","date"),
            "TIMESTAMP":("TIMESTAMP","timestamp","timestamp"),"VARCHAR":("STRING","string","string")}
        expressions=[];schema=[]
        for pos,(name,dtype,*_) in enumerate(columns):
            if not name or len(name)>120: raise ValueError("Invalid column name")
            # Never silently coerce an unsupported source type to text.
            if re.fullmatch(r"DECIMAL\(\d+,\d+\)",dtype):
                sql_type=dtype.lower();uc=("DECIMAL",sql_type,sql_type)
            elif dtype in mapping: uc=mapping[dtype]
            elif dtype in {"SMALLINT","TINYINT"}:uc=("INT","int","integer")
            else:raise ValueError(f"Unsupported source column type: {dtype}")
            identifier='"'+name.replace('"','""')+'"'
            expressions.append(f"CAST({identifier} AS INTEGER) AS {identifier}" if dtype in {"SMALLINT","TINYINT"} else identifier)
            schema.append({"name":name,"type_name":uc[0],"type_text":uc[1],"type_json":json.dumps({"name":name,"type":uc[2],"nullable":True,"metadata":{}}),"position":pos,"nullable":True})
        c.execute("COPY (SELECT "+",".join(expressions)+" FROM input_data) TO ? (FORMAT PARQUET)",[str(out)])
        print(json.dumps({"columns":schema,"row_count":row_count}))
if __name__=="__main__":
    try:main()
    except ValueError as e:print(json.dumps({"error":str(e)[:500]}))
    except Exception:print(json.dumps({"error":"Dataset conversion failed or exceeded limits"}))
