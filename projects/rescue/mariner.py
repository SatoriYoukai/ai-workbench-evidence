"""Decode and verify one public Mariner 9 tape record. No network access required."""
import json, argparse
from pathlib import Path
from m9io import decode, split_bytes, reassemble, compare, row_table, source_id
from formats import make_tiff, make_vicar

def write_new(file,data):
    if file.exists():
        if file.read_bytes()!=data:
            raise FileExistsError(f'Will not replace a different file at {file}')
        return
    file.parent.mkdir(exist_ok=True,parents=True)
    with file.open('xb') as fp:
        fp.write(data)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    split=sub.add_parser('decode',help='Decode MME, write PNG, residual, line flags, checks and optional comparison')
    split.add_argument('input',type=Path)
    split.add_argument('out',type=Path)
    split.add_argument('--pds',type=Path,help='Candidate PDS/VICAR .img file to compare byte for byte')
    merge=sub.add_parser('rebuild',help='Reconstruct the exact source tape file from PNG and residual')
    merge.add_argument('image',type=Path)
    merge.add_argument('sidecar',type=Path)
    merge.add_argument('out',type=Path)
    args=parser.parse_args()
    if args.action=='decode':
        data=args.input.read_bytes()
        f=decode(data)
        png,side=split_bytes(data,f)
        if reassemble(png,side)!=data:
            raise RuntimeError('Round-trip verification failed')
        stats=dict(f.info,roundtrip=True)
        if args.pds:
            stats['comparison']=compare(f,args.pds.read_bytes())
        name=source_id(args.input)
        notes=json.dumps(stats,indent=2,ensure_ascii=False)
        for suffix,payload in (('.png',png),('.m9z',side),('.json',(notes+'\n').encode()),
                               ('.csv',row_table(f).encode()),('.tif',make_tiff(f)),('.vic',make_vicar(f))):
            write_new(args.out/(name+suffix),payload)
        print(notes)
    else:
        data=reassemble(args.image.read_bytes(),args.sidecar.read_bytes())
        write_new(args.out,data)
        print(f'{len(data)} bytes written; SHA-256 verified')
