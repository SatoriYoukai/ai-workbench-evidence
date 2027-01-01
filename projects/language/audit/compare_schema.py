"""Compare UI descriptions by operation in three public OpenAPI documents. No API operations are executed."""
import argparse, datetime, hashlib, json, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = 'https://hosted.weblate.org/api/schema/?format=json&lang='
def load_document(lang):
    url = SCHEMA + lang
    req = urllib.request.Request(url, headers={
        'Accept':'application/vnd.oai.openapi+json', 'Accept-Language': lang
    })
    with urllib.request.urlopen(req, timeout=75) as response:
        data = response.read(20000001)
        if len(data)>20000000:
            raise ValueError('document too large')
        document = json.loads(data)
        meta = dict(locale=lang, url=url, sha256=hashlib.sha256(data).hexdigest(),
                    observed=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    server_date=response.headers.get('Date'))
    terms = {}
    for path, obj in document['paths'].items():
        for method, operation in obj.items():
            if not isinstance(operation, dict):
                continue
            for p in operation.get('parameters',[]):
                key=p.get('name')
                if key in ('timestamp_after','timestamp_before'):
                    terms[path,method,key] = p.get('description','')
            for code, desc in operation.get('responses',{}).items():
                if code in ('201','204','403','406','415'):
                    terms[path,method,code] = desc.get('description','')
    return terms,meta

def main(out):
    rows={e['id']:e for e in json.loads((ROOT/'manifest.json').read_text(encoding='utf8'))['edits']}
    docs, meta = {}, {}
    for lang in ['en','zh-hans','sq']:
        docs[lang], meta[lang] = load_document(lang)
    report=[]
    for key, lang, field in [('P13601','zh-hans','timestamp_before'),('WU89','sq','201'),
                             ('WU84','sq','406'),('WU91','sq','403'),('WU92','sq','415')]:
        item=rows[key]
        shared=[k for k,v in docs['en'].items() if k[2]==field and v==item['source'] and k in docs[lang]]
        matched=[k for k in shared if docs[lang][k]==item['target']]
        description=dict(id=key,locale=lang,field=field,
                         source=item['source'],target=item['target'],
                         exact_source_occurrences_with_counterpart=len(shared),exact_pairs=len(matched),
                         unique_paths=len({k[0] for k in matched}),
                         examples=[dict(path=k[0],method=k[1]) for k in matched[:2]])
        if field=='timestamp_before':
            controls=[(path,method,'timestamp_after')for path,method,_ in matched]
            description['opposite_parameter_same_translation']=sum(
                docs['en'].get(k)=='List changes at or after this ISO 8601 timestamp.'
                and docs[lang].get(k)==item['target'] for k in controls)
        print(key,field,len(matched),'matched in',len(shared),'positions')
        report.append(description)
    # Negative control. A catalog key need not be used by the generated document.
    controls=[k for k in docs['en'] if k in docs['sq'] and k[2]=='204']
    excluded=dict(field='204',locale='sq',shared_operations=len(controls),
                  both_no_response_body=sum(docs['sq'][k]==docs['en'][k]=='No response body' for k in controls),
                  target_hits=sum(docs['sq'][k]=='Lënda e përgjigjes prej shërbyesit marrës.' for k in controls))
    data=dict(documents=meta,records=report,excluded_control=excluded)
    with out.open('x',encoding='utf8') as fp:
        json.dump(data,fp,indent=2,ensure_ascii=False)
        fp.write('\n')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('new_report',type=Path)
    options=parser.parse_args()
    main(options.new_report)

