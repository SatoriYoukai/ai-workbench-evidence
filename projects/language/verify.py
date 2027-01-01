"""Rebuild evidence from immutable public sources. No target package is installed or imported."""
import argparse
import gettext
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import urllib.parse
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
# Also works from python -I when the package is outside the current directory.
sys.path.insert(0, str(ROOT))
from check_catalogs import ensure, readmsg, verify
import behavior
import indico_case

def digest(data):
    return hashlib.sha256(data).hexdigest()

def file_hash(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()

def safe(name):
    p = PurePosixPath(name)
    ensure(name and p.parts and not p.is_absolute() and '..' not in p.parts and
           ':' not in name and '\\' not in name and str(p) == name, ('invalid relative path',name))
    return p

def receipts():
    lines = (ROOT/'SHA256SUMS').read_text('utf8').splitlines()
    names = set()
    for text in lines:
        sha, name = text.split('  ', 1)
        path = ROOT/safe(name)
        ensure(name not in names and not path.is_symlink(), ('duplicate or linked file',name))
        ensure(file_hash(path) == sha, ('package integrity check failed',name))
        names.add(name)
    ensure({'manifest.json','verify.py','check_catalogs.py'} <= names,'incomplete package manifest')
    return names

def material(path, meta, fetch):
    if not path.exists() and fetch:
        url = urllib.parse.urlparse(meta['url'])
        ensure(url.scheme=='https' and url.netloc in ('files.pythonhosted.org','codeload.github.com'),
               'unsupported source host')
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name+'.part')
        with urllib.request.urlopen(meta['url'],timeout=100) as response, tmp.open('xb') as target:
            for block in iter(lambda:response.read(1 << 20), b''):
                target.write(block)
                ensure(target.tell() <= 400 * (1 << 20), 'oversized source archive')
        ensure(file_hash(tmp)==meta['sha256'],('download hash mismatch',path.name))
        tmp.rename(path)
    ensure(path.is_file(),f'Missing {path}. Supply local archives or allow --fetch.')
    ensure(file_hash(path)==meta['sha256'],('source archive hash mismatch',path.name))

def documents(archive,names):
    blobs={}
    # Do not extract archives. Keep only exact requested regular-file names.
    with tarfile.open(archive,'r|gz') as tar:
        for info in tar:
            _, _, name = info.name.partition('/')
            if name not in names:
                continue
            ensure(info.isfile() and info.size < 20000000 and name not in blobs,('unexpected member',name))
            blobs[name] = tar.extractfile(info).read()
    ensure(set(blobs)==names,('missing upstream material',sorted(names-set(blobs))))
    return blobs

def load_wheel(z, row):
    data = z.read(str(safe(row['mo'])))
    ensure(digest(data)==row['binary'],('MO hash mismatch',row['mo']))
    return gettext.GNUTranslations(io.BytesIO(data))

def write_new(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open('xb') as stream:
        stream.write(data)

def run(args):
    checked=receipts()
    work=args.work.resolve()
    work.mkdir(parents=True, exist_ok=False)
    archive_dir=args.snapshots or work/'archives'
    wheel_dir=args.wheels or work/'wheels'
    manifest_raw=(ROOT/'manifest.json').read_bytes()
    m=json.loads(manifest_raw)
    write_new(work/'manifest.json',manifest_raw)
    edits={e['id']:e for e in m['edits']}
    ensure(len(edits)==len(m['edits']),'duplicate edit ID')
    required={row['patch'] for row in m['patches']}
    ensure(required=={p.relative_to(ROOT).as_posix() for p in (ROOT/'patches').rglob('*.patch')}
           and required <= checked, 'extra or missing patch files')
    seen=set()
    refs=set()
    tests={}
    votes=json.loads((ROOT/'tests'/'review.json').read_text('utf8'))['votes']
    ensure(set(votes)==set(edits),'review scope')
    for key,e in edits.items():
        v=votes[key]
        ensure(v['selection']==v['proposed_side'] and v['selection'] in ('A','B') and
               v['old_sha256']==digest(e['target'].encode('utf8')) and
               v['proposed_sha256']==digest(e['fix'].encode('utf8')),('changed after review',key))
    for proj, pair in m['upstream'].items():
        safe(proj)
        git=pair['git']
        whl=pair['wheel']
        print('Input',proj,whl['version'],git['sha'],flush=True)
        archive=archive_dir/safe(proj+'-'+git['sha']+'.tar.gz')
        wheel=wheel_dir/safe(whl['filename'])
        material(archive,git,args.fetch)
        material(wheel,whl,args.fetch)
        catalogs=[c for c in m['catalogs'] if c['project']==proj]
        wanted={c['po'] for c in catalogs}
        wanted.update(r['path'] for e in edits.values() if e['project']==proj for r in e['refs'])
        if proj=='indico':
            wanted.update(indico_case.names())
        blobs=documents(archive,wanted|{'LICENSE'})
        ensure(blobs['LICENSE']==(ROOT/'licenses'/proj/'LICENSE').read_bytes(),('license mismatch',proj))
        with zipfile.ZipFile(wheel) as z:
            behavior.check(proj,blobs,z,edits,tests)
            if proj=='indico':
                tests['indico_case']=indico_case.verify(z,blobs,work)
            for row in catalogs:
                po=safe(row['po'])
                raw=blobs[row['po']]
                ensure(digest(raw)==row['old'],('PO mismatch',po))
                binary=load_wheel(z,row)
                for key in row['ids']:
                    e=edits[key]
                    ensure(key not in seen and all(e[k]==row[k] for k in ['project','locale','po','mo']),
                           ('wrong or duplicate mapping',key))
                    if e.get('runtime')=='react':
                        raw_json=z.read(str(safe(e['react'])))
                        ensure(proj=='indico' and not e['context'] and digest(raw_json)==e['react_sha256'],
                               ('React catalog',key))
                        exact=json.loads(raw_json)['messages'].get(e['source'])==[e['target']]
                    else:
                        exact=readmsg(binary,e)==e['target']
                    ensure(exact and e['target']!=e['source'],
                           ('released lookup missing',key))
                    seen.add(key)
                    ensure(e['refs'],('no source references',key))
                    for ref in e['refs']:
                        code=blobs[ref['path']]
                        ensure(digest(code)==ref['sha256'] and
                               1 <= ref['first'] <= ref['last'] <= len(code.decode('utf8').splitlines()),
                               ('failed source check',key,ref['path']))
                        refs.add((proj,ref['path']))
                for stage in ['original','applied']:
                    write_new(work/stage/proj/po, raw)
        repo=work/'applied'/proj
        env=dict(os.environ,GIT_CEILING_DIRECTORIES=str(repo.parent))
        for patch in m['patches']:
            if patch['project']!=proj:
                continue
            p=ROOT/safe(patch['patch'])
            ensure(file_hash(p)==patch['sha256'],('patch mismatch',p))
            for mode in [['--check'],[]]:
                subprocess.run(['git','-c','core.autocrlf=false','apply','--whitespace=nowarn',*mode,str(p)],
                               cwd=repo, env=env, check=True)
        ensure({p.relative_to(repo).as_posix() for p in repo.rglob('*') if p.is_file()}==
               {c['po'] for c in catalogs}, 'unexpected changed file')
        for row in catalogs:
            ensure(file_hash(repo/row['po'])==row['new'],('result mismatch',row['po']))
    write_new(work/'behavior.json',(json.dumps(tests,indent=2,ensure_ascii=False)+'\n').encode('utf8'))
    ensure(set(edits)==seen, 'unmapped edit IDs')
    print('Verified',len(seen),'release lookups,',len(refs),'source files,',len(required),'patches',flush=True)
    if not args.stage_only:
        verify(work,args.msgfmt)
    else:
        print('Staged. Run check_catalogs.py on this workspace to finish GNU checks.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work',required=True,type=Path,help='A new directory for test output')
    parser.add_argument('--snapshots',type=Path,help='Directory of project-SHA.tar.gz GitHub archives')
    parser.add_argument('--wheels',type=Path,help='Directory of original PyPI wheels')
    parser.add_argument('--fetch',action='store_true',help='Download missing pinned archives from GitHub and PyPI')
    parser.add_argument('--stage-only',action='store_true',help='Leave GNU compilation to check_catalogs.py')
    parser.add_argument('--msgfmt',default='msgfmt',help='GNU msgfmt executable')
    run(parser.parse_args())

