"""Deterministic evaluation with just Python's standard library. This does not send any prompts."""
from bench import *
import math, collections, subprocess, tempfile
def equal(a,b):
    if isinstance(a,(float,int))and isinstance(b,(float,int)):
        if not math.isfinite(a)or not math.isfinite(b):return False
        if isinstance(b,int)or isinstance(a,int)and b.is_integer():return a==b
        return abs(a-b)<=1e-7
    return a==b
def same(a,b):return len(a)==len(b)and all(equal(x,y)for x,y in zip(a,b))
def canonical(rows):
    return sorted(rows,key=js)
def group(rows,n):
    g=collections.defaultdict(list)
    for row in rows:g[tuple(row[:n])].append(row)
    return g
def evaluate(rows,gold,meta):
    cols=meta['output'];n=meta['key_width']
    groups=group(rows,n);truth=group(gold,n)
    assert len(truth)==len(gold)
    exact=0;h=[0]*len(cols);case=None
    for key,(expected,)in truth.items():
        found=groups.get(key,[])
        if len(found)==1 and len(found[0])==len(cols):
            hits=[int(equal(a,b))for a,b in zip(found[0],expected)]
            for k,v in enumerate(hits):h[k]+=v
            if all(hits):
                exact+=1;continue
        if case is None:case={'expected':expected,'received':found[:2]}
    extra=sum(len(a)for k,a in groups.items()if k not in truth)
    missing=len(truth.keys()-groups.keys())
    duplicate=sum(len(v)-1 for v in groups.values())
    if case is None and extra:case={'expected':None,'received':next(v[:2]for k,v in groups.items()if k not in truth)}
    return {'passed':exact==len(gold)==len(rows),'correct':exact,'expected':len(gold),'received':len(rows),'missing':missing,'extra':extra,'duplicates':duplicate,'row_f1':2*exact/(len(gold)+len(rows)),'matched_by_column':dict(zip(cols,h)),'example':case}
def query(task,part,sql):
    p=BASE/'tasks'/task
    meta=read(p/'spec.json');data=load(p/(part+'.json.gz'))
    if len(sql.encode())>64000:raise ValueError('SQL too long')
    if not re.match(r'(?is)^\s*(?:--[^\n]*\n\s*|/\*.*?\*/\s*)*(?:with|select)\b',sql):raise ValueError('one SELECT or WITH required')
    db=sqlite3.connect(':memory:')
    for name,decl in meta['schema'].items():
        if not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*',name)or not re.fullmatch(r'[A-Za-z0-9_, ]+',decl):raise ValueError('invalid schema')
        db.execute('CREATE TABLE '+name+'('+decl+')')
        db.executemany('INSERT INTO '+name+' VALUES ('+','.join('?'for _ in decl.split(','))+')',data[name])
    db.commit()
    db.execute('PRAGMA temp_store=MEMORY')
    db.execute('PRAGMA trusted_schema=OFF')
    db.execute('PRAGMA query_only=ON')
    db.execute('PRAGMA hard_heap_limit=335544320')
    db.execute("SELECT * FROM json_each('[]')").fetchall();db.execute("SELECT * FROM json_tree('[]')").fetchall()
    blocked={'load_extension','writefile','readfile','edit','fts3_tokenizer','random','randomblob','eval','changes','last_insert_rowid','total_changes'}
    allowed={x.lower()for x in data}|{'json_each','json_tree'}
    def auth(code,a,b,c,d):
        if code in (sqlite3.SQLITE_SELECT,getattr(sqlite3,'SQLITE_RECURSIVE',33)):return sqlite3.SQLITE_OK
        if code==sqlite3.SQLITE_READ and (a or '').lower() in allowed:return sqlite3.SQLITE_OK
        if code==sqlite3.SQLITE_FUNCTION and (b or '').lower()not in blocked:return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    db.set_authorizer(auth)
    steps=0
    def count():
        nonlocal steps
        steps+=10000
        return steps>200000000
    db.set_progress_handler(count,10000)
    result=[];limit=4*meta['counts'][part]['rows']+1000
    cursor=db.execute(sql)
    ncols=len(cursor.description)
    if ncols!=len(meta['output']):raise ValueError('expected %d columns, got %d'%(len(meta['output']),ncols))
    for r in cursor:
        if len(result)>=limit:raise ValueError('too many output rows')
        if any(isinstance(x,bytes)or isinstance(x,str)and len(x)>4000 for x in r):raise ValueError('invalid output type or length')
        result.append(list(r))
    db.close()
    return {'rows':result,'steps_approx':steps}
def sandbox(task,part,sql):
    try:
        res=subprocess.run([sys.executable,'-BS','-X','utf8',str(BASE/'score.py'),'child',task,part],input=sql.encode(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=40,cwd=BASE)
        if res.returncode:return {'error':res.stderr.decode(errors='replace')[-500:]}
        return json.loads(res.stdout)
    except subprocess.TimeoutExpired:return {'error':'40s timeout'}
def score(task,part,rows):
    p=BASE/'tasks'/task
    return evaluate(rows,load(p/(part+'.gold.json.gz')),read(p/'spec.json'))
def judge(task,sql):
    out={}
    for part in ('public','hidden'):
        row=sandbox(task,part,sql)
        out[part]={**row,**score(task,part,row.get('rows',[]))}
    out['pass']=all(out[part]['passed']for part in ('public','hidden'))
    return out
if __name__=='__main__':
    if sys.argv[1]=='child':
        try:print(js(query(sys.argv[2],sys.argv[3],sys.stdin.buffer.read().decode())))
        except Exception as exc:print(js({'error':str(exc)}))
    elif sys.argv[1]=='file':
        d=judge(sys.argv[2],Path(sys.argv[3]).read_text(encoding='utf-8-sig'))
        for part in ('public','hidden'):d[part].pop('rows',None)
        print(json.dumps(d,ensure_ascii=False,indent=2))
