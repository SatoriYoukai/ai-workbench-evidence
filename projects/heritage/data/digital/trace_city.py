"""Reproduce the 142-row comparison from public chapter responses.

Inputs: transcribed printed headings in printed.py and the row-number anchors below.
No complete paragraphs or HTML are emitted. Only Python stdlib and curl (--online).
"""
import argparse, csv, hashlib, json, re, subprocess, sys, unicodedata
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from printed import printed

ROOT=Path(__file__).resolve().parent
EDITIONS={
    'hy':('HY4719','1kslc4wlhrjf7',24,28,'hz-ql6.html',273),
    'cadal':('CADAL02086000','1lct1f416anm1',17,32,'cad-6.html',356)
}
# For one printed label l+r denotes the lines with its first and last characters.
# A single l means both characters are on l. Determine internal boundaries below.
MARKERS={
'hy':"""
10 12 14+16 19 19 19 22 24 26 29 31 34 34 34 37 39 41 44 47 48
51 53 56 58 60 63 63 63 65 67 70 70 72+73 75 78 78 78 78 81 81 81 84 84 86 88 89 91
95 97 100 100 100 103 103 103 105 106 108 110 113 113 116 118 119 121 121 121
125 125 128 130 131 133 136 139 141
145 147 149 149 151 151 153 157 159 162 163+165 167 169 171 172 174+175 177 179 181 183 183 185 186 186 188 190 191 193 193 195+197 199
202 204 206 209 211 213
217+218 218 218 220 220 223 225 229 230 231 231 233 233 235 237 240
243 246 246 249 252 254 256 259 261 264 264 267 270""",
'cadal':"""
10 12 14+19 22+24 24 24 27 29 31+33 36 38+40 43+45 45 45 49+50 50 50+51 54+56 59+61 63
67 69+71 74 76 77+78 81 81 81 82 84 87 87 89+91 93+95 98 100 100 100 103 103 103 106 106 108 110 112+114 117
121 123+125 128 128 128 131+133 133 133 135 136 138 140 143 145 148 150+152 154 156+157 157 158
162 162 165 167+169 171 173+174 177+179 182 184
187 189+191 193 193 195 195 196 199 201+203 206 207+210 212 214+216 219 221 223+224 226+228 230 233 235 235 236+238 239 239 241+243 245 246 248 248 250+252 254+256
259 261+263 265 268+270 272 274+276
280+281 281 281 283 283 285+286 288+290 294 296 299+301 301 304 304 306 308 311+313
318 321+323 323 326+328 331 333 335 338 339+340 343 343 346+348 351+353"""
}
NORMAL={'郞':'郎','淸':'清','黒':'黑','宫':'宮','横':'橫','靑':'青','寳':'寶'}
# Different recognized characters are noted explicitly, not silently normalized.
ALTERNATES={('cadal',97):'澗板',('cadal',131):'白連花'}
SPECIAL={
    3:'樓在1a，店務在1b。CADAL主行16插入橋梁。',
    12:'CADAL主行47又收此名，属小注。',
    13:'CADAL主行47又收此名，属小注。',
    14:'CADAL主行47又收此名，属小注。',
    16:'CADAL第50行是标题位置，第51行同形词位于如意小注。',
    20:'国图此字不清，据哈佛及CADAL补。小注另称三橋子。',
    29:'CADAL第82行三个标题字间混入注字。',
    30:'CADAL第84行石、灰之间夹「名」字。',
    35:'黑与左藏庫之间有空格。参校2b清湖至紀家八桥。',
    36:'HY第78行左藏庫后多一日字。',
    40:'長生老人四字为一名。2b小注明记清湖至紀家八桥。',
    49:'上方倉橋二字属安和小注。',
    50:'嵇接骨三字为一名。州下注另有嵇接骨橋。',
    51:'黑、州分列，相邻小注独称黑橋。',
    52:'州与黑分列。',
    59:'CADAL第140行柴与垜之间多一橋字。',
    72:'東独立列名，前一鷺鷥的俗名为吉慶。',
    73:'CADAL第173行田后有家，第174行又有一大字位家。首字不在主行。',
    87:'日新同栏，樓接下栏。两章的日均在前注所在行。',
    95:'HY第181行首个觀为标题，后一个觀在注内。',
    96:'CADAL第235行寶、帶被注字隔开。',
    97:'CADAL第235行作澗板。只记录字形差异。',
    106:'永在3b，新在4a。',
    109:'保安閘、保安两处各有说明。',
    110:'另列于保安閘之后。',
    114:'原图作平安一。按原序去标点，另两条同。',
    119:'CADAL淳在第285行，佑在第286行。',
    122:'HY第230行土字承前注。',
    123:'HY第231行两见萬安，取两界注后的第二处。',
    124:'HY第231行菜市与萬安相接。段题中的菜市不计。',
    127:'小注分见HY第236行和CADAL第307行。',
    131:'与紅蓮花共用一注。CADAL第321行作連。',
    132:'注称兩橋俱旱橋。',
    133:'4b有旧县治前注，区别于5a的同名县目。',
    139:'与金洞共注。',
    140:'注称兩橋相望。',
    142:'东抵駱駝橋为小注末句。两章后两行的駝橋均排除。'
}
def normalize(s):
    return ''.join(NORMAL.get(x,x) for x in s)
def useful(ch):
    return not (ch.isspace() or unicodedata.category(ch).startswith('P'))
def digest(raw):
    return hashlib.sha256(raw).hexdigest()
def load(prefix,folder,online):
    ident,chapter,version,last,filename,end=EDITIONS[prefix]
    url=f'https://www.shidianguji.com/zh/book/{ident}/chapter/{chapter}'
    if online:
        blob=subprocess.check_output(['curl.exe' if sys.platform=='win32' else 'curl','-fsSL','--max-time','60',url])
        when=datetime.now(timezone.utc)
    else:
        path=folder/filename
        blob=path.read_bytes()
        when=datetime.fromtimestamp(path.stat().st_mtime,tz=timezone.utc)
    text=blob.decode('utf-8-sig')
    articles,lines={},{}
    boundary=False
    scan=json.JSONDecoder()
    for match in re.finditer(r'\{"paragraphId":"\d+","paragraphType"',text):
        obj,_=scan.raw_decode(text,match.start())
        if obj['chapterId']!=chapter:continue
        order=obj['inChapterOrder']
        if order>last+1:continue
        if obj['volumeVersion']!=version:raise RuntimeError(f'Inspect new version of {ident} before using the alignment')
        if order==last+1:
            if not any('錢塘縣' in r['content'] for r in json.loads(obj['content'])['lines']):raise ValueError('unexpected end of city section')
            boundary=True
            continue
        if order in articles:raise RuntimeError(f'Duplicate paragraph, {ident} #{order}')
        articles[order]=obj['paragraphId']
        for r in json.loads(obj['content'])['lines']:
            n=int(r['lineId'])
            if n in lines:raise RuntimeError('duplicate line')
            lines[n]=(order,int(r['lineType']),r['content'])
    if list(articles)!=list(range(1,last+1)) or list(lines)!=list(range(1,end+1)) or not boundary:raise ValueError(f'Unexpected paragraph coverage: {ident}')
    stable=json.dumps([(n,t,s) for n,(_,t,s) in lines.items()],ensure_ascii=False,separators=(',',':')).encode('utf8')
    return lines,dict(edition=ident,chapter=chapter,volumeVersion=version,url=url,retrieved_utc=when.isoformat(timespec='seconds'),
                      html_sha256=digest(blob),ordered_lines_sha256=digest(stable),line_ids=[1,end],paragraph_ids=articles,
                      line_types=dict(Counter(v[1] for v in lines.values())))
EXPECTED_HASH={'hy':'549c721a1658d00f7dc62439f0c5bdf04b3d0f0a1a94dd2e6d492418fa40193b',
               'cadal':'43b290ea25ebf9ac48e8eff2a7e02ef46440423a44545f59dfba5d49ff0b71ba'}
# Strictly inside each printed section: remove captions and numbers before
# searching for accidental homonyms. Compare separately with a whole-area query.
SECTIONS={
    'hy':[(10,93,'四十七'),(95,142,''),(145,200,'十一'),(202,216,''),(217,242,'一十六'),(243,273,'附記')],
    'cadal':[(10,119,'四十七'),(121,185,''),(187,257,'十一'),(259,279,''),(280,316,'一十六'),(318,356,'附記')]
}
def main_areas(prefix,lines):
    def selected(a,b):
        return [(normalize(ch),n,k+1) for n in range(a,b+1) if lines[n][1]==1
                for k,ch in enumerate(lines[n][2]) if useful(ch)]
    def content(chars):
        return ''.join(x[0] for x in chars)
    groups=[]
    for a,b,caption in SECTIONS[prefix]:
        out=selected(a,b)
        if caption:out=out[content(out).index(caption)+len(caption):]
        groups.append(out)
    return groups,selected(8,max(lines))
def string_positions(area,name):
    flat=''.join(x[0] for x in area)
    k=flat.find(name)
    return ' '.join(f'{n}.{p}' for _,n,p in area[k:k+len(name)]) if k>=0 else ''
def locate(prefix,index,name,mark,lines,consumed):
    a,*rest=map(int,mark.split('+'))
    b=rest[-1] if rest else a
    nominal=ALTERNATES.get((prefix,index),name)
    lineids=[a]+[b]*(len(nominal)-1)
    if index==131:lineids=[a,a,b]
    if index==87:lineids=[a,a+1,b] # 日、新、樓
    actual=[]
    for ch,n in zip(nominal,lineids):
        seq=normalize(lines[n][2])
        at=seq.find(ch,consumed.get(n,0))
        if prefix=='hy' and index==123 and ch=='萬':at=seq.rfind('萬安')
        if at<0:raise ValueError((prefix,index,name,mark,n,ch))
        consumed[n]=at+1
        actual.append((n,at+1))
    selected=[lines[n][2][k-1] for n,k in actual]
    origin=''.join(selected)
    line_types=[lines[n][1] for n,k in actual]
    projection=[(n,k+1) for n in range(a,b+1) if lines[n][1]==1
        for k,ch in enumerate(lines[n][2]) if useful(ch)]
    contiguous=all(t==1 for t in line_types) and \
        projection[projection.index(actual[0]):][:len(actual)]==actual
    clean=normalize(origin)==name
    good=contiguous and clean
    if all(t==2 for t in line_types):status='note'
    elif 2 in line_types:status='mixed'
    elif not contiguous:status='intrusion'
    elif not clean:status='different'
    elif name==origin:status='exact'
    else:status='glyph'
    assert good==(status in ('glyph','exact'))
    def unique(values):
        return '+'.join(str(x) for x in dict.fromkeys(values))
    return {'order':unique(lines[n][0] for n,k in actual),
            'ids':unique(n for n,k in actual),'status':status,'hit':int(good),
            'positions':' '.join(f'{n}.{k}' for n,k in actual),
            'types':'+'.join(map(str,line_types)),
            'other_chars':' '.join(f'{k}={u}' for k,(u,v) in enumerate(zip(origin,name),1) if u!=v)}
def write_csv(path,rows):
    with path.open('w',encoding='utf-8-sig',newline='')as out:
        writer=csv.DictWriter(out,rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--folder',type=Path,default=ROOT.parent)
    parser.add_argument('--out',type=Path)
    parser.add_argument('--online',action='store_true')
    a=parser.parse_args()
    rows=list(printed())
    report,details={},[]
    for prefix in EDITIONS:
        lines,info=load(prefix,a.folder,a.online)
        if info['ordered_lines_sha256']!=EXPECTED_HASH[prefix]:
            raise ValueError('The transcribed lines have changed. Recheck all affected character positions.')
        groups,whole=main_areas(prefix,lines)
        sections=list(dict.fromkeys(r['section'] for r in rows))
        marks=MARKERS[prefix].split()
        assert len(marks)==len(rows),(prefix,len(marks),len(rows))
        cursor={}
        for i,(r,mark) in enumerate(zip(rows,marks),1):
            one=locate(prefix,i,r['label'],mark,lines,cursor)
            one['section_first']=string_positions(groups[sections.index(r['section'])],r['label'])
            one['city_first']=string_positions(whole,r['label'])
            one['section_hit']=int(bool(one['section_first']))
            one['city_hit']=int(bool(one['city_first']))
            assert one['hit']<=one['section_hit']<=one['city_hit'],r
            for k in ['order','ids','status']:r[prefix+'_'+k]=one[k]
            details.append({'id':r['id'],'label':r['label'],'edition':info['edition'],**one})
        report[prefix]=info
        info['matched']=sum(r['hit'] for r in details if r['edition']==info['edition'])
        for k in ['section_hit','city_hit']:
            other=[r for r in details if r['edition']==info['edition'] and r[k]]
            info[k]=len(other)
            info[k+'_extra']=[r['id'] for r in other if not r['hit']]
            print(k,info[k],info[k+'_extra'])
        info['statuses']=dict(Counter(r[prefix+'_status'] for r in rows))
        info['miss_ids']=[r['id'] for r in rows if r[prefix+'_status'] not in ('exact','glyph')]
        print(prefix,info['ordered_lines_sha256'],info['matched'],info['statuses'])
        print(' '.join(r['id']+r['label']+'='+r[prefix+'_status'] for r in rows if r['id'] in info['miss_ids']))
    for i,r in enumerate(rows,1):r['note']=SPECIAL.get(i,'')
    agg=[]
    for section in [*dict.fromkeys(r['section'] for r in rows),'全部']:
        part=[r for r in rows if r['section']==section or section=='全部']
        both=Counter(tuple(int(r[tag+'_status']in('exact','glyph')) for tag in EDITIONS) for r in part)
        agg.append(dict(section=section,n=len(part),hy=both[1,0]+both[1,1],cadal=both[0,1]+both[1,1],
            both=both[1,1],hy_only=both[1,0],cadal_only=both[0,1],neither=both[0,0]))
    print(agg)
    if a.out:
        a.out.mkdir(parents=True,exist_ok=True)
        write_csv(a.out/'labels.csv',rows)
        write_csv(a.out/'positions.csv',details)
        write_csv(a.out/'counts.csv',agg)
        paths={p.name:digest(p.read_bytes()) for p in (a.out/'labels.csv',a.out/'positions.csv',a.out/'counts.csv')}
        (a.out/'audit.json').write_text(json.dumps({'inputs':report,'tables_sha256':paths,'glyph_table':NORMAL},
            ensure_ascii=False,indent=2)+'\n',encoding='utf8')
if __name__=='__main__':main()

