"""Compile complete original and patched gettext files and compare every runtime key."""
import collections,gettext,hashlib,io,json,os,re,subprocess,sys
from pathlib import Path

def ensure(condition,detail):
    if not condition:
        raise ValueError(detail)

def tokens(t):
    return sorted(re.findall(r'%(?:\d+\$|\([^)]+\))?[-+ 0#]*(?:\d+|\*)?(?:\.[\d*]+)?[diouxXeEfFgGcrsa%]|\{[^{}]+\}|<[^>]+>',t))

LEGACY = {'WR1':['%s'],'WR2':['%(date)s'],'WR3':['%(date)s'],
          'WR4':['{unpushed_branches}','{unpushed_commits}'],'WR5':['%1$s','%2$s']}

def assert_format(x):
    source=tokens(x['source'])
    target=tokens(x['target'])
    fix=tokens(x['fix'])
    ensure(source==fix,('new placeholder mismatch',x['id']))
    # These exact old static warnings contain unrelated stale placeholders.
    if x['id'] in LEGACY:
        ensure(x['project']=='weblate' and x['locale']=='sq' and source==[] and
               target==LEGACY[x['id']],('changed original evidence',x['id']))
    else:
        ensure(source==target,('unexpected existing format mismatch',x['id']))

def readmsg(m,x):
    return m.pgettext(x['context'],x['source']) if x['context'] else m.gettext(x['source'])

def compile_po(path,program):
    data=path.read_bytes()
    out=subprocess.run([program,'-c','-o','-','-'],input=data,capture_output=True,env=dict(os.environ,LC_ALL='C'))
    diagnostics=out.stderr.decode('utf8','replace').replace(str(program)+':','msgfmt:').strip().splitlines()
    rc=out.returncode
    if rc:
        out=subprocess.run([program,'-o','-','-'],input=data,capture_output=True)
        ensure(out.returncode==0, (path,out.stderr.decode('utf8','replace')))
    return gettext.GNUTranslations(io.BytesIO(out.stdout)),dict(check_exit=rc,diagnostics=diagnostics,
           mo_sha256=hashlib.sha256(out.stdout).hexdigest(),po_sha256=hashlib.sha256(data).hexdigest())

def isolate(edits,ids,column,program):
    """Check the edited messages with explicit Python format flags in a minimal UTF-8 PO."""
    header=("Project-Id-Version: localized-catalog-review 1\n"
            "PO-Revision-Date: 2027-01-01 00:00+0000\n"
            "Last-Translator: QA fixture\nLanguage-Team: QA fixture\n"
            "Language: en\nMIME-Version: 1.0\n"
            "Content-Type: text/plain; charset=UTF-8\n"
            "Content-Transfer-Encoding: 8bit\n")
    quote=lambda s:json.dumps(s,ensure_ascii=False)
    lines=['msgid ""','msgstr '+quote(header),'']
    for k in ids:
        x=edits[k]
        flags=[]
        if '%' in x['source'] and any(t.startswith('%') for t in tokens(x['source'])):
            flags.append('python-format')
        if '{' in x['source']:
            flags.append('python-brace-format')
        if flags:
            lines.append('#, '+', '.join(flags))
        if x['context']:
            lines.append('msgctxt '+quote(x['context']))
        lines+=['msgid '+quote(x['source']),'msgstr '+quote(x[column]),'']
    data=('\n'.join(lines)+'\n').encode('utf8')
    result=subprocess.run([program,'-c','-o','-','-'],input=data,capture_output=True,env=dict(os.environ,LC_ALL='C'))
    ensure(result.returncode==0,('focused msgfmt',ids,result.stderr.decode('utf8','replace')))
    binary=gettext.GNUTranslations(io.BytesIO(result.stdout))
    for k in ids:
        ensure(readmsg(binary,edits[k])==edits[k][column],('focused lookup',k))
    return True

def normalized(ev):
    return sorted(re.sub(r'^<stdin>:\d+:','<stdin>:',str(d)) for d in ev['diagnostics'])

def verify(root,program='msgfmt'):
    manifest=json.loads((root/'manifest.json').read_text(encoding='utf8'))
    edits={x['id']:x for x in manifest['edits']}
    ensure(len(edits)==len(manifest['edits']),'duplicate edit IDs')
    tool=subprocess.check_output([program,'--version']).decode().splitlines()[0]
    evidence=[];seen=set()
    for r in manifest['catalogs']:
        q=Path(r['project'])/r['po']
        a,base=compile_po(root/'original'/q,program)
        b,after=compile_po(root/'applied'/q,program)
        ensure(base['po_sha256']==r['old'] and after['po_sha256']==r['new'],('PO hash',q))
        left=a._catalog;right=b._catalog
        ensure(left.keys()==right.keys(),('lookup keys changed',q))
        changed={k for k in left if left[k]!=right[k]}
        expected=set()
        for k in r['ids']:
            ensure(k not in seen,('duplicate claim',k))
            seen.add(k)
            x=edits[k]
            key=(x['context']+'\x04' if x['context'] else '')+x['source']
            expected.add(key)
            ensure(readmsg(a,x)==x['target'] and readmsg(b,x)==x['fix'],('gettext mismatch',k))
            assert_format(x)
        ensure(expected==changed,(q,'unexpected differences',changed^expected))
        ensure(base['check_exit']==after['check_exit'] and normalized(base)==normalized(after),('diagnostics changed',q))
        focused=all(isolate(edits,r['ids'],column,program) for column in ('target','fix'))
        ev=dict(focused=focused,diagnostics_equal=True,project=r['project'],po=r['po'],original=base,patched=after,
                runtime_keys=len(left),unchanged=len(left)-len(changed),changed_ids=r['ids'])
        evidence.append(ev)
        print(q,len(left),len(changed),base['check_exit'],after['check_exit'],flush=True)
    ensure(seen==set(edits),'edit unaccounted for')
    result=dict(tool=tool,logs=evidence,edits=len(edits),catalogs=len(evidence),
                strict_checks_passed=sum(row['original']['check_exit']==row['patched']['check_exit']==0 for row in evidence),
                unchanged=sum(r['unchanged'] for r in evidence),
                removed_stale_tokens={k:v for k,v in LEGACY.items() if k in seen})
    (root/'results.json').write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf8')
    print({k:v for k,v in result.items() if k!='logs'})
    return result
if __name__=='__main__':
    verify(Path(sys.argv[1]),*sys.argv[2:])
