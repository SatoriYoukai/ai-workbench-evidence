"""Offline generation and verification of the sealed Reed 8 inputs. Python 3.10+."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
LCD = 'source/hd44780-reset-init-hello.sr'
SPI = 'source/adxl345_axis.sr'
ORIGINAL = {
    LCD: '8766d1ac6dfe512c2c13bd66c4d74dd0ba839f990a9b7507afe19aa7637c8c4a',
    SPI: 'd293a89cb2ff076239cf583d73722fe2f94049432dbe636915fa295fc6e14ed8',
}


def digest(data):
    return sha256(data).hexdigest()


def encoded(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False) + '\n').encode('utf-8')


def read_chunks(name):
    assert digest((ROOT / name).read_bytes()) == ORIGINAL[name]
    with ZipFile(ROOT / name) as f:
        assert f.read('version') == b'2'
        meta = f.read('metadata')
        assert b'unitsize=2' in meta and b'total probes=16' in meta
        tags = [n for n in f.namelist() if n.startswith('logic-1-')]
        for i in range(1, len(tags) + 1):
            raw = f.read(f'logic-1-{i}')
            assert len(raw) % 2 == 0
            yield raw[::2]


def lcd_edges(seq):
    # Express E as exactly 0 or 8. Detect the first low sample after each high.
    mask = bytes(x & 8 for x in range(256))
    return [[m.end(), (seq[m.end()] >> 1) & 1, seq[m.end()] >> 4]
            for m in re.finditer(b'\x08+(?=\x00)', seq.translate(mask))]


def lcd_input():
    raw_edges, pos, last = [], 0, b''
    out = bytearray()
    for part in read_chunks(LCD):
        out.extend(part[(-pos) % 512::512])
        for k, rs, data in lcd_edges(last + part):
            raw_edges.append([k - len(last) + pos, rs, data])
        pos += len(part)
        last = part[-1:]
    edges = lcd_edges(out)
    assert len(out) == 30907 and len(edges) == len(raw_edges) == 68
    assert [[(k+511)//512, rs, d] for k, rs, d in raw_edges] == edges
    assert [e[2] for e in edges[:4]] == [3, 3, 3, 2]
    text = bytearray()
    for (_, rs, hi), (_, rs2, lo) in zip(edges[4::2], edges[5::2], strict=True):
        assert rs == rs2
        if rs:
            text.append((hi << 4) | lo)
    assert text.startswith(b'Hello LCDcounter')
    return bytes(out), dict(rawCount=pos, rawEdges=raw_edges, edges=edges, text=text.decode('ascii'))


def spi_input():
    seq = bytes(x & 15 for x in b''.join(read_chunks(SPI))[92000:119000])
    assert len(seq) == 27000
    frames = []
    for m in re.finditer(b'[\x00-\x07]+', seq):
        start, end = m.span()
        edges = [i for i in range(start, end) if seq[i] & 1 and not seq[i-1] & 1]
        assert len(edges) == 56
        def readbits(pin):
            return f"{int(''.join(str((seq[i] >> pin) & 1) for i in edges), 2):014x}"
        frames.append(dict(start=start, end=end, edges=edges, mosi=readbits(1), miso=readbits(2)))
    assert len(frames) == 3 and all(x['mosi'].startswith('f2') for x in frames)
    return seq, frames


def xorshift(n):
    x = 0x17296C81
    for _ in range(n):
        x ^= (x << 13) & 0xffffffff
        x ^= x >> 17
        x ^= (x << 5) & 0xffffffff
        yield x >> 24


def build():
    lcd, lcd_oracle = lcd_input()
    spi, spi_oracle = spi_input()
    run = bytes(xorshift(65536))
    walk = bytes([0] + [1 << i for i in range(8)] + [255] + [255 ^ (1 << i) for i in range(7,-1,-1)] + [0])
    data = {
        'one': bytes([0x80]), 'pair': b'\x00\xff', 'walk': walk,
        'ramp': b'\xd1' + bytes(range(256)) + b'\x43', 'rand': run[4095:8192],
        'reverse': run[4095:8192][::-1], 'lcd': lcd, 'spi': spi, 'full': run,
    }
    runs = [
        ('one', 1, 0), ('pair', 65536, 0), ('walk', 19, 3), ('ramp', 31, 0),
        ('rand', 1, 0), ('reverse', 257, 7), ('lcd', 7, 0), ('spi', 17, 11),
        ('full', 1, 0), ('one', 65536, 13), ('rand', 257, 0), ('one', 1, 0),
    ]
    probes = [('empty', 1), ('one', 0), ('one', 65537), ('one', 1.5)]
    manifest = dict(
        runs=[dict(id=key, divisor=d, offset=off, n=len(data[key])) for key,d,off in runs],
        probes=[dict(id=key, divisor=d) for key,d in probes],
        oracle=dict(lcd=lcd_oracle, spi=spi_oracle)
    )
    files = {f'inputs/{key}.bin': block for key, block in data.items()}
    files['manifest.json'] = encoded(manifest)
    return files


def main():
    if sys.argv[1:] not in ([], ['--freeze']):
        raise SystemExit('Use no arguments for a read-only check, or --freeze exactly once.')
    freeze = bool(sys.argv[1:])
    seal = ROOT / 'commitment.json'
    if freeze and seal.exists():
        raise SystemExit('Existing commitment cannot be overwritten')
    files = build()
    if freeze:
        (ROOT / 'inputs').mkdir(exist_ok=True)
    for path, content in files.items():
        if freeze:
            with (ROOT / path).open('xb') as f:
                f.write(content)
        assert (ROOT / path).read_bytes() == content, path
    hashes = {path: digest((ROOT / path).read_bytes()) for path in ['PLAN.md','prepare.py', *ORIGINAL, *files]}
    if freeze:
        with seal.open('xb') as f:
            f.write(encoded(dict(sealedUTC=datetime.now(timezone.utc).isoformat(), sha256=hashes)))
    assert json.loads(seal.read_bytes())['sha256'] == hashes
    print(digest(seal.read_bytes()), 'commitment.json')
    print('input files and expected measurements verified:', len(hashes))


if __name__ == '__main__':
    main()
