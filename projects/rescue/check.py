"""Read the four inputs embedded in the browser replay, using only the standard library."""
from pathlib import Path
import argparse, base64, hashlib, json, struct

HTML = Path(__file__).resolve().parents[2] / "docs" / "mariner9.html"
expected = {
    "mme_019.003": "15fa7d929801aec3e562acf477a2140ab0c25b6174b4b7517bcbb2386b73da22",
    "copy_log.003": "eaf3bccdbfa5c1b64946a72e154f635d6ff9b0c0f5ef58bf4b3cd2f9704e6bcc",
    "08259834.img": "6e6e9b159075b647242f76d12027208691ee430543392be5a559b376be49ac5f",
    "08259834.lbl": "be5633e1e1876c631791fdf17630acbbaf77b726c50deb0f7a48bedb7010438a",
}
if not __debug__:
    raise SystemExit("Run with assertions enabled.")
payload = HTML.read_text(encoding="utf-8").split('id="sources" type="application/json">', 1)[1].split("</script>", 1)[0]
files = {}
for name, digest, raw in json.loads(payload):
    blob = base64.b64decode(raw, validate=True)
    assert name not in files and hashlib.sha256(blob).hexdigest() == digest == expected[name], name
    files[name] = blob
assert files.keys() == expected.keys()
tape, img = files["mme_019.003"], files["08259834.img"]
assert len(tape) == 21 * 32008 and len(img) == 701 * 968
assert files["copy_log.003"].lower().count(b"read error in record") == 2
ordered = b"".join(img[i+136:i+968] + img[i:i+136] for i in range(968, len(img), 968))
common = next(i for i, chars in enumerate(zip(tape, ordered)) if chars[0] != chars[1])
assert common == 672032
logical = bytearray()
for block in range(21):
    raw = tape[block*32008:(block+1)*32008]
    for i in range(16):
        j = 2046*i
        size, flag = struct.unpack_from("<HH", raw, j)
        assert size == (1316 if i == 15 else 2044)
        assert flag == (1 if i == 0 else 2 if i == 15 else 0)
        logical.extend(raw[j+4:j+size+2])
assert len(logical) == 21*31944
rows = {}
for i in range(2*968, len(logical), 968):
    row = logical[i:i+968]
    if not any(row):
        continue
    e = row[832:]
    assert e[:2] == bytes([19, 33]) and max(e[:66]) < 64
    bits = "".join(format(v, "06b") for v in e[:66])
    number = int(bits[378:396], 2) - 131072
    clock, sub = int(bits[150:175], 2), int(bits[175:180], 2)
    assert number not in rows and 1 <= number <= 700
    assert sub < 20 and 20*(clock - 8259834) + sub == number - 1
    rows[number] = row[:832]
assert sorted(set(range(1, 701)) - rows.keys()) == list(range(131, 164))
pixels = b"".join(rows.get(y, bytes(832)) for y in range(1, 701))
digest = hashlib.sha256(pixels).hexdigest()
assert digest == "a23854e5a606bdac99e120e0df7196da5b9700c75314c7cac78f93148b45c502"
print(f"Mariner 9 | DAS 08259834 | {len(rows)}/700 rows | missing 131-163 | common prefix {common} bytes")
print("Pixel SHA-256", digest)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--extract", type=Path, help="Write the four inputs to a new directory")
args = parser.parse_args()
if args.extract:
    args.extract.mkdir()
    for name, raw in files.items():
        (args.extract / name).write_bytes(raw)
