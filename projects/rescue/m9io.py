"""Mariner 9 VSFEDR archival decoding. Data citation: DOI 10.17189/1520252.
Public United States mission imaging data. Image credit Courtesy NASA/JPL-Caltech.
A display sample is the archived byte, without synthetic interpolation or calibration.
"""
from __future__ import annotations
from dataclasses import dataclass
from collections import Counter
from pathlib import Path
import csv, hashlib, io, json, re, struct, zlib
import numpy as np
from PIL import Image, PngImagePlugin

HEIGHT, WIDTH, RECORD, LABEL = 700, 832, 968, 1936
BYTES = 702768
PDS_BYTES = 678568
CREDIT = 'Courtesy NASA/JPL-Caltech.'
SIGNATURE = b'M9SIDE1\n'
WRAPPED = b'M9SIDE2\n'
BLOCK = 31944
HEADERS = 136
PRESENT, CLOCK, LINE, NONZERO, MARKER, PATTERN = 1,2,4,8,16,32
FLAG_BYTES = b'\xff\xff\x00\x00\xff\xff'+b'\0'*(WIDTH-6)

def wrap(logical,layout):
    """Invert only the precisely observed envelope patterns, without guessing bytes."""
    if layout=='plain':
        return logical
    if len(logical)%BLOCK:
        raise ValueError('Incomplete logical blocks')
    blocks=[logical[i:i+BLOCK] for i in range(0,len(logical),BLOCK)]
    if layout=='spaces4':
        return b''.join(b+b'    ' for b in blocks)
    if layout=='segmented16':
        result=bytearray()
        for blk in blocks:
            for i in range(16):
                payload=blk[i*2042:(i+1)*2042]
                result.extend(struct.pack('<HH',len(payload)+2,1 if i==0 else 2 if i==15 else 0))
                result.extend(payload)
        return bytes(result)
    if re.fullmatch(r'repeat:\d+',layout):
        n=int(layout.split(':')[1])
        if not 1<=n<=len(blocks):
            raise ValueError('Invalid repeated block')
        blocks.insert(n,blocks[n-1])
        return b''.join(blocks)
    raise ValueError('Unknown record envelope')

def unwrap(data):
    """Return normalized bytes + a verified reversible layout descriptor."""
    layout='plain'
    b=data
    if len(data) in (32008,672168) and data[:4]==b'\xfc\x07\x01\x00':
        i=0
        logical=bytearray()
        for _ in range(len(data)//32008):
            for j in range(16):
                size,flag=struct.unpack_from('<HH',data,i)
                if (size,flag)!=(1316 if j==15 else 2044,1 if j==0 else 2 if j==15 else 0):
                    raise ValueError('Unexpected segment envelope')
                logical.extend(data[i+4:i+2+size])
                i+=2+size
        layout='segmented16'
        b=bytes(logical)
    elif len(data)==670908 and all(data[i+BLOCK:i+BLOCK+4]==b'    ' for i in range(0,len(data),BLOCK+4)):
        layout='spaces4'
        b=b''.join(data[i:i+BLOCK] for i in range(0,len(data),BLOCK+4))
    elif len(data)==23*BLOCK:
        dup=[j for j in range(1,23) if data[(j-1)*BLOCK:j*BLOCK]==data[j*BLOCK:(j+1)*BLOCK]]
        if len(dup)==1:
            n=dup[0]
            layout=f'repeat:{n}'
            b=data[:n*BLOCK]+data[(n+1)*BLOCK:]
    if layout!='plain' and wrap(b,layout)!=data:
        raise ValueError('Envelope did not reproduce original bytes')
    return b,layout

def sha(data):
    return hashlib.sha256(data).hexdigest()

def source_id(path):
    stem=Path(path).name.lower()
    if not re.fullmatch(r'mme_\d{3}\.\d{3}',stem):
        raise ValueError('Use original MME_ddd.ddd filename for a tape record')
    return stem.replace('.','_')

def pds_id(path):
    p=Path(path)
    if not re.fullmatch(r'mr9iss_\d{4}',p.parts[-3].lower()) or not re.fullmatch(r'\d{8}',p.stem):
        raise ValueError('Expected volume/cdddxxxx/12345678.img')
    return p.parts[-3].lower()+'_'+p.stem

def read_pds(data):
    """Validate actual attached VICAR2 label, independent of any detached PDS label."""
    if len(data)!=PDS_BYTES:
        raise ValueError('Unexpected IMG size')
    tag=data[:RECORD].split(b'\0',1)[0].decode('ascii')
    header=dict(re.findall(r"(\w+)\s*=\s*('[^']*'|\d+)",tag))
    expect={'LBLSIZE':'968','RECSIZE':'968','FORMAT':"'BYTE'",'NBB':'136',
            'NLB':'0','NS':'832','NL':'700','NB':'1','ORG':"'BSQ'"}
    if not all(header.get(k)==v for k,v in expect.items()):
        raise ValueError(f'Unsupported PDS/VICAR layout: {tag!r}')
    records=np.frombuffer(data,dtype='u1',offset=RECORD).reshape(HEIGHT,RECORD)
    return np.ascontiguousarray(records[:,HEADERS:]), np.ascontiguousarray(records[:,:HEADERS])

def label_info(d):
    """Retain label text. Its date is typically reception time, not exposure time."""
    if len(d)<LABEL or d[72:81]!='MARINER 9'.encode('cp037'):
        return {'label_das':'','tape_utc':'','camera':'','labels':'','truncated9':False,'picture_code':''}
    # Five EBCDIC cards are reserved at the head of each label record.
    lines=[d[i:i+72].decode('cp037').rstrip('\x00 ') for i in [0,72,144,216,288,968,1040,1112,1184,1256]]
    def find(expr):
        x=re.search(expr,lines[1])
        return x[1] if x else ''
    dt=find(r'YR\s*(\d{2}\s+DAY\s+\d+\s+GMT\s+\d{6})')
    pic=re.search(r'PICTURE NUMBER\s+\**(\d+)',lines[2])
    return dict(label_das=find(r'DAS TIME\s*(\d{8})'),tape_utc=dt,
                camera=find(r'MARINER 9\s+.{3}([AB])'),labels='\n'.join(lines),
                picture_code=int(pic[1]) if pic else '',
                truncated9='NINE BIT HALFWORD DATA TRUNCATED TO 8 BIT BYTE DATA' in lines[8])

def counters(e):
    """Decode only the individually tested items in the unpacked six-bit streams.

    PICT logical bits 151:175, 176:180 and 379:396 (1-based, inclusive).
    The last word has one validity bit and a right-justified count.
    We never treat the entire engineering region as a packed 900-bit bitstream.
    """
    u=e[:,:66].astype('int32')
    das=(u[:,25]<<19)+(u[:,26]<<13)+(u[:,27]<<7)+(u[:,28]<<1)+(u[:,29]>>5)
    sub=u[:,29]&31
    line=(u[:,63]<<12)+(u[:,64]<<6)+u[:,65]
    marker=(u[:,0]==19)&(u[:,1]==33)&(u[:,25:30].max(axis=1)<64)&(u[:,63:66].max(axis=1)<64)
    return das,sub,line,marker

def consensus(e):
    das,sub,word,mark=counters(e)
    line=word-131072
    good=mark&(line>=1)&(line<=HEIGHT)&(sub<20)
    s=20*das+sub-(line-1)
    good &= (s%20==0)&(s>0)
    candidate=Counter((s[good]//20).tolist()).most_common(2)
    # At least three independent rows and an absolute majority of eligible votes.
    if not candidate or candidate[0][1]<3 or candidate[0][1]*2<=int(good.sum()):
        return None,0,good & False
    ref,votes=candidate[0]
    return ref,votes,good&(s==20*ref)

def locate_damaged(data,has_label):
    """Find unique, clock-consistent row payloads without assuming block spacing.
    Unknown, duplicate and overlapping candidates remain unplaced in the sidecar.
    """
    payload=np.frombuffer(data,'u1')
    ix=np.flatnonzero((payload[:-66]==19)&(payload[1:-65]==33)&
                      (payload[63:-3]==32)&(payload[64:-2]<11)&(payload[65:-1]<64))
    ix=ix[(ix>=WIDTH+(LABEL if has_label else 0))&(ix+HEADERS<=len(payload))]
    headers=payload[ix[:,None]+np.arange(HEADERS)]
    _,_,votes=consensus(headers)
    _,_,word,_=counters(headers)
    # Some placeholder records copy the next line's subheader. Never include these
    # exact four-bright-byte sentinels (or all-zero rows) in candidate placements.
    for i in np.flatnonzero(votes):
        row=data[int(ix[i])-WIDTH:int(ix[i])]
        if row==FLAG_BYTES or not any(row):
            votes[i]=False
    slots=word[votes]-131073
    starts=ix[votes]-WIDTH
    # Unique rows, in physical order, with no component bytes used twice.
    multiplicity=np.bincount(slots,minlength=HEIGHT)
    valid=multiplicity[slots]==1
    if len(starts)>1:
        conflicts=(np.diff(starts)<RECORD)|(np.diff(slots)<=0)
        valid[:-1]&=~conflicts
        valid[1:]&=~conflicts
    offsets=np.full(HEIGHT,-1,dtype='<i4')
    offsets[slots[valid]]=starts[valid]
    return offsets

@dataclass
class Frame:
    pixels: np.ndarray
    engineering: np.ndarray
    offsets: np.ndarray
    mask: np.ndarray
    info: dict

    @property
    def hard(self):
        return self.mask==31

    def records(self):
        return np.concatenate((self.pixels,self.engineering),axis=1)

def decode(data):
    if not isinstance(data,bytes) or not RECORD<=len(data)<=1024*1024:
        raise ValueError('Expected a single binary VSFEDR image file')
    original=data
    data,layout=unwrap(data)
    fields=label_info(data)
    ordinary=len(data)==BYTES and bool(fields['labels'])
    if ordinary:
        offsets=np.arange(HEIGHT,dtype='<i4')*RECORD+LABEL
        a=np.frombuffer(data,'u1',count=HEIGHT*RECORD,offset=LABEL).reshape(HEIGHT,RECORD)
        mode='physical'
    else:
        offsets=locate_damaged(data,bool(fields['labels']))
        if not fields['labels'] and (offsets>=0).sum()<3:
            raise ValueError('No recognized VSFEDR label or reliable scan-line sequence')
        a=np.zeros((HEIGHT,RECORD),dtype='u1')
        for row in np.flatnonzero(offsets>=0):
            a[row]=np.frombuffer(data,'u1',count=RECORD,offset=int(offsets[row]))
        mode='partial' if np.any(offsets>=0) else 'metadata-only'
    pix=np.ascontiguousarray(a[:,:WIDTH])
    eng=np.ascontiguousarray(a[:,WIDTH:])
    das,sub,word,marker=counters(eng)
    ref,votes,_=consensus(eng)
    indices=np.arange(HEIGHT)
    line=word==131073+indices
    match=(das==((ref or 0)+indices//20))&(sub==indices%20)&(ref is not None)
    sentinel=(pix==np.frombuffer(FLAG_BYTES,dtype='u1')).all(axis=1)
    mask=((offsets>=0)*PRESENT+match*CLOCK+line*LINE+np.any(pix!=0,axis=1)*NONZERO+marker*MARKER+sentinel*PATTERN).astype('u1')
    stamp=f'{ref:08d}' if ref is not None else ''
    fields.update(mode=mode,storage=layout,source_sha256=sha(original),bytes=len(original),
                  logical_bytes=len(data),clock_das=stamp,votes=votes,
                  placed=int((offsets>=0).sum()),nonzero=int(np.any(pix!=0,axis=1).sum()),sentinels=int(sentinel.sum()),
                  line_ok=int(line.sum()),clock_ok=int(match.sum()),checked=int((mask==31).sum()),
                  top_nonzero=int(np.any(pix[:24]!=0,axis=1).sum()),top_checked=int((mask[:24]==31).sum()),
                  pixel_sha256=sha(pix),top_sha256=sha(pix[:24]),record_sha256=sha(a),
                  tail_sha256=sha(a[24:]),tail_pixels_sha256=sha(pix[24:]),
                  zero_pad=int(ordinary and not any(data[702*RECORD:])),pixel_sum=int(pix.sum()),
                  label_conflict=int(bool(stamp and fields['label_das'] and stamp!=fields['label_das'])))
    return Frame(pix,eng,offsets,mask,fields)

def encode_png(image,caption='Archived samples',level=3):
    fp=io.BytesIO()
    info=PngImagePlugin.PngInfo()
    info.add_text('Credit',CREDIT)
    info.add_text('Source','USGS PDS Imaging Node / Mariner 9 / DOI 10.17189/1520252')
    info.add_text('Description',caption)
    Image.fromarray(image).save(fp,format='PNG',pnginfo=info,compress_level=level)
    return fp.getvalue()

def read_png(blob):
    with Image.open(io.BytesIO(blob),formats=['PNG']) as im:
        if im.mode!='L' or im.size!=(WIDTH,HEIGHT):
            raise ValueError('Expected 832 by 700 single-channel grayscale')
        return np.array(im,dtype='u1')

def split_bytes(data,frame=None):
    """Store each placed image byte exactly once. Everything else is kept as residual."""
    if frame is None:
        frame=decode(data)
    raw=data
    data,layout=unwrap(raw)
    caption='Original archived scan bytes. '+('Physical row order.' if frame.info['mode']=='physical' else
            'Partial recovery. Missing rows shown as zeros. Check row map before use.')
    png=encode_png(frame.pixels,caption)
    side=bytearray()
    previous=0
    for value in frame.offsets:
        start=int(value)
        if start<0:
            continue
        if start<previous or start+WIDTH>len(data):
            raise ValueError('Unsafe row offsets')
        side.extend(data[previous:start]);previous=start+WIDTH
    side.extend(data[previous:])
    # Fixed-size header, with SHA-256 values for the source and the displayed bytes.
    header=(WRAPPED+struct.pack('<I',len(data))+hashlib.sha256(raw).digest()+
            hashlib.sha256(frame.pixels).digest()+frame.offsets.astype('<i4').tobytes())
    return png,header+layout.encode('ascii').ljust(16,b'\0')+zlib.compress(side,4)

def reassemble(png,side):
    if not side.startswith((SIGNATURE,WRAPPED)):
        raise ValueError('Unknown sidecar format')
    n=struct.unpack_from('<I',side,8)[0]
    if not RECORD<=n<=1024*1024:
        raise ValueError('Unexpected source size')
    pix=read_png(png)
    if hashlib.sha256(pix).digest()!=side[44:76]:
        raise ValueError('Pixel digest mismatch')
    offsets=np.frombuffer(side,dtype='<i4',count=HEIGHT,offset=76)
    dc=zlib.decompressobj()
    start=76+HEIGHT*4
    layout='plain'
    if side.startswith(WRAPPED):
        layout=side[start:start+16].rstrip(b'\0').decode('ascii')
        start+=16
    residual=dc.decompress(side[start:],n+1)
    if not dc.eof or dc.unused_data or dc.unconsumed_tail or len(residual)+WIDTH*int((offsets>=0).sum())!=n:
        raise ValueError('Residual length or end marker invalid')
    out=bytearray()
    cursor=0
    for row,value in enumerate(offsets):
        start=int(value)
        if start==-1:
            continue
        if start<len(out) or start+WIDTH>n:
            raise ValueError('Invalid pixel offsets')
        next_cursor=cursor+start-len(out)
        out.extend(residual[cursor:next_cursor]);out.extend(pix[row].tobytes())
        cursor=next_cursor
    out.extend(residual[cursor:])
    original=wrap(bytes(out),layout)
    if len(out)!=n or hashlib.sha256(original).digest()!=side[12:44]:
        raise ValueError('Reconstructed source digest mismatch')
    return original

def row_table(frame):
    das,sub,word,marker=counters(frame.engineering)
    stream=io.StringIO(newline='')
    w=csv.writer(stream)
    w.writerow(['row_1based','logical_offset_0based','das_raw','subtime_raw','line_word_raw','line_flag',
                'line_value','header_marker','clock_ok','line_ok','nonzero','flag_pattern','all_checks'])
    for i,m in enumerate(frame.mask.tolist()):
        w.writerow([i+1,int(frame.offsets[i]),int(das[i]),int(sub[i]),int(word[i]),int(word[i]>>17),
                    int(word[i]&131071),int(marker[i]),int(bool(m&CLOCK)),int(bool(m&LINE)),
                    int(bool(m&NONZERO)),int(bool(m&PATTERN)),int(m==31)])
    return stream.getvalue()

def compare(frame,data):
    """Compare all available pixels AND line metadata. No fuzzy equality."""
    pix,eng=read_pds(data)
    pds=np.concatenate((pix,eng),axis=1)
    orig=frame.records()
    eq=(orig[24:]==pds[:676]).all(axis=1)
    peq=(frame.pixels[24:]==pix[:676]).all(axis=1)
    das,sub,word,marker=counters(eng)
    return dict(pds_sha256=sha(data),pds_pixels_sha256=sha(pix),pds_pixel_sum=int(pix.sum()),
                pds_first_line=int(word[0]-131072) if marker[0] and word[0]>=131072 else None,
                pds_last24_all_zero=bool(not np.any(pds[676:])),
                identical_physical=bool(np.array_equal(orig,pds)),
                offset24_record_matches=int(eq.sum()),offset24_pixel_matches=int(peq.sum()),
                offset24_exact=bool(frame.info['mode']=='physical' and eq.all() and not np.any(pds[676:]) and frame.info['zero_pad'] and not np.array_equal(orig,pds)),
                first24_sum=int(frame.pixels[:24].sum()),first24_nonzero_bytes=int(np.count_nonzero(frame.pixels[:24])))
