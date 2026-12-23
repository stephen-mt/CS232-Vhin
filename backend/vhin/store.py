"""App-owned metadata and artifacts only; never stores sessions or ontology."""
from __future__ import annotations
import json, re, uuid, os
from pathlib import Path

ID = re.compile(r"^[a-f0-9]{32}$")
def new_id(): return uuid.uuid4().hex

def validate_id(key: str):
    if not ID.fullmatch(key): raise ValueError("Invalid identifier")
    return key

def write(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + "." + new_id() + ".tmp")
    fd = os.open(temp, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as out:
            json.dump(value,out,ensure_ascii=False,allow_nan=False)
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)

def read(folder: Path, key: str):
    path=folder/(validate_id(key)+".json")
    if not path.is_file(): raise KeyError(key)
    return json.loads(path.read_text())

def records(folder: Path):
    return [json.loads(p.read_text()) for p in sorted(folder.glob("*.json")) if ID.fullmatch(p.stem)]
