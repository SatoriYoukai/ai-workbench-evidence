"""Portable scientific outputs. No ground geometry or physical-unit calibration is invented."""
import json,struct,zlib
from m9io import HEIGHT, WIDTH, HEADERS, RECORD, CREDIT, read_pds
import numpy as np

def make_tiff(f):
    note={'archive':'Mariner 9', 'source_sha256':f.info['source_sha256'],
          'clock':f.info['clock_das'],'layout':f.info['mode'],'unit':'archived byte',
          'meaning':'No geometric/radiometric corrections. See row CSV. Unplaced rows displayed as zero.'}
    # Classic little-endian TIFF, one Deflate strip. Explicitly fill every
    # alignment byte. Native-library alignment bytes varied between reruns.
    pixels=zlib.compress(f.pixels.tobytes(),6)
    tags={256:(4,WIDTH),257:(4,HEIGHT),258:(3,8),259:(3,8),262:(3,1),
          270:(2,json.dumps(note,ensure_ascii=True)),273:(4,0),277:(3,1),
          278:(4,HEIGHT),279:(4,len(pixels)),305:(2,'Independent M9 recovery'),315:(2,CREDIT)}
    first=8+2+12*len(tags)+4
    aux=bytearray();strings={}
    for key,(typ,value) in sorted(tags.items()):
        if typ==2:
            b=value.encode('ascii')+b'\0'
            strings[key]=(len(b),first+len(aux))
            aux.extend(b)
            if len(aux)%2:
                aux.append(0)
    tags[273]=(4,first+len(aux))
    out=bytearray(struct.pack('<2sHIH',b'II',42,8,len(tags)))
    for key,(typ,value) in sorted(tags.items()):
        n,v=strings[key] if typ==2 else (1,value)
        out.extend(struct.pack('<HHII',key,typ,n,v))
    out.extend(b'\0'*4);out.extend(aux)
    if len(out)!=tags[273][1]:
        raise ValueError('Invalid TIFF strip offset')
    return bytes(out)+pixels

def make_vicar(f):
    """Reorder the exact stored 136-byte engineering suffix to a VICAR binary prefix.
    The 968-byte ASCII label is new. This is an independent derivative, not a PDS release.
    """
    tags=("LBLSIZE=968             FORMAT='BYTE'  TYPE='IMAGE'  BUFSIZ=23232  DIM=3  EOL=0  "
          "RECSIZE=968  ORG='BSQ'  NL=700  NS=832  NB=1  N1=832  N2=700  N3=1  N4=0  "
          "NBB=136  NLB=0  HOST='X86-LINUX' INTFMT='LOW' REALFMT='RIEEE' "
          "BHOST='IBM-370' BINTFMT='HIGH' BREALFMT='IBM' BLTYPE='M9_ENG_BYTES' "
          "PROPERTY='M9_ARCHIVE' CREDIT='Courtesy NASA/JPL-Caltech.' "
          "NOTE='Independent archival reconstruction. Uncalibrated. See line CSV.' "
          f"MODE='{f.info['mode']}' DAS='{f.info['clock_das']}' "
          f"ORIGINAL_SHA256='{f.info['source_sha256']}' ")
    header=tags.encode('ascii').ljust(RECORD,b' ')
    if len(header)!=RECORD:
        raise ValueError('VICAR label too large')
    data=header+np.concatenate((f.engineering,f.pixels),axis=1).tobytes()
    pix,eng=read_pds(data)
    if not np.array_equal(pix,f.pixels) or not np.array_equal(eng,f.engineering):
        raise ValueError('VICAR roundtrip failed')
    return data
