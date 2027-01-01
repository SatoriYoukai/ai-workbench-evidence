"""Validate the separate Indico UI finding from shipped sources, without running Indico."""
from pathlib import Path
import hashlib
import json
import os
import subprocess
from check_catalogs import ensure

HERE=Path(__file__).resolve().parent/'indico-ui'
REPORT=json.loads((HERE/'verification.json').read_text('utf8'))
PATH='indico/modules/events/client/js/creation.js'

def names():
    return {r['path'] for r in REPORT['source_matches']}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def verify(z,blobs,work):
    entry=REPORT['release_browser_file']
    declared=json.loads(z.read(entry['manifest']))[entry['entry']]
    ensure(entry['bundle']=='indico/web/static'+declared,'release bundle')
    bundle=z.read(entry['bundle'])
    ensure(sha(bundle)==entry['sha256'],'browser file digest')
    ensure(sha(z.read(entry['bundle']+'.map'))==entry['source_map_sha256'],'source map digest')
    start,end=entry['columns_one_based_inclusive']
    piece=bundle.decode('utf8').splitlines()[entry['line']-1][start-1:end]
    ensure(piece=='rbExcludedCategories.some((e=>parseInt(e.id,10)===t))','bundle position')
    references=0
    originals={'main snapshot':blobs[PATH]}
    for item in REPORT['source_matches']:
        ref=item['wheel']
        data=z.read(ref['member'])
        if 'sourcesContent_index' in ref:
            data=json.loads(data)['sourcesContent'][ref['sourcesContent_index']].encode('utf8')
        local=blobs[item['path']]
        ensure(sha(data)==item['wheel_source_sha256'] and sha(local)==item['main_source_sha256'],
               ('source hash',item['path']))
        for i,j in item['matching_lines_in_both']:
            ensure(1<=i<=j<=len(local.splitlines()) and local.splitlines()[i-1:j]==data.splitlines()[i-1:j],
                   ('source range',item['path'],i,j))
            references+=1
        if item['path']==PATH:
            originals['3.3.15 map source']=data
    patch=HERE/'respect-excluded-category-ids.patch'
    ensure(sha(patch.read_bytes())==REPORT['patch']['sha256'],'UI patch')
    ensure(sha((HERE/'examples.mjs').read_bytes())==REPORT['synthetic_examples']['sha256'],'fixture digest')

    for idx,r in enumerate(REPORT['patch']['checks']):
        checkout=work/'ui'/str(idx)
        p=checkout/PATH
        p.parent.mkdir(parents=True,exist_ok=True)
        p.write_bytes(originals[r['target']])
        ensure(sha(p.read_bytes())==r['original_sha256'],'UI original')
        env=dict(os.environ,GIT_CEILING_DIRECTORIES=str(checkout.parent))
        for args,key in [(['--check'],'original_sha256'),([],'patched_sha256'),(['-R'],'original_sha256')]:
            subprocess.run(['git','-c','core.autocrlf=false','apply',*args,str(patch)],cwd=checkout,env=env,check=True)
            ensure(sha(p.read_bytes())==r[key],('UI patch application',idx,args))
    return dict(verified_paths=len(names()),verified_ranges=references,verified_diffs=len(originals),
                scope='Release bundle position and source map, matching source ranges, both patch directions.')

