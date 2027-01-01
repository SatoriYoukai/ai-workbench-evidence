import hashlib, json, csv, gzip, re, io, sqlite3, datetime as dt, sys, secrets, os
from pathlib import Path
BASE=Path(__file__).resolve().parent
def js(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def read(path):return json.loads(path.read_bytes())
def load(path):return json.loads(gzip.decompress(path.read_bytes()))
