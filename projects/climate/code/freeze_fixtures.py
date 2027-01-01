"""Initial download for the standalone reproducer. Refuse to overwrite evidence."""
from pathlib import Path
import sys,datetime as dt,hashlib,json,time,requests
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'maintainer'))
from reproduce import HERE,CASES,links
def main():
    directory=HERE/'fixtures'
    directory.mkdir(exist_ok=True)
    target=directory/'sources.json'
    if target.exists():raise FileExistsError('An archive is already frozen.')
    source={}
    for case in CASES:
        for name,url in links(case):
            r=requests.get(url,timeout=55);r.raise_for_status()
            data=r.content
            if b"Error:" in data or b'"error"' in data:raise ValueError(data[:320])
            source[name]=dict(utc=dt.datetime.now(dt.timezone.utc).isoformat(),url=url,
                              sha256=hashlib.sha256(data).hexdigest(),bytes=len(data))
            (directory/name).write_bytes(data)
            print(name,len(data),flush=True)
            time.sleep(1)
    target.write_text(json.dumps(source,indent=2),encoding='utf8')
if __name__=='__main__':main()
