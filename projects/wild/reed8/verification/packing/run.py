"""Read the actual Reed 8 UP5K firmware initialization using IceStorm."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from mapping import Image, map_blocks, require


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def tool(directory, *command):
    result = subprocess.run(command, cwd=directory, capture_output=True,
                            text=True, errors="replace", timeout=120)
    if result.returncode:
        raise RuntimeError(f"{command[0]} exit {result.returncode}: "
                           f"{result.stdout[-800:]} {result.stderr[-800:]}")


def parse_hex(path):
    words = path.read_text(encoding="ascii").split()
    require(len(words) == 2048 and all(re.fullmatch("[0-9a-fA-F]{8}", word) for word in words),
            f"{path.name} must contain 2048 fully defined 32-bit hex words")
    return [int(word, 16) for word in words]


def read_mapping(args):
    if args.synth is not None:
        return args.synth.read_bytes(), args.routed.read_bytes(), None
    with ZipFile(args.mapped) as archive:
        for name in ("reed_top.json", "routed.json"):
            require(archive.namelist().count(name) == 1, f"expected exactly one {name}")
        asc = archive.read("reed_top.asc") if "reed_top.asc" in archive.namelist() else None
        return archive.read("reed_top.json"), archive.read("routed.json"), asc


def simulate(directory, cells, image, blocks):
    """Use actual physical INIT values, with no firmware input or expected data."""
    lines = ["module read_ebr;", "reg clk=0;", "reg [10:0] word_index;",
             "wire [31:0] result;", "integer j,fd;"]
    for i, block in enumerate(blocks):
        lines.append(f"wire [15:0] q{i};")
        lines.append("SB_RAM40_4K #(.READ_MODE(3),.WRITE_MODE(3),")
        lines.append(",\n".join(f".INIT_{j:X}(256'h{row:064x})"
                                for j, row in enumerate(image.data[block.site])))
        address = ",".join(f"word_index[{bit}]" for bit in reversed(block.addr))
        lines.append(f") b{i} (.RADDR({{{address}}}), .RDATA(q{i}),")
        lines.append(".RCLK(clk), .RCLKE(1'b1), .RE(1'b1), .WCLK(clk), .WCLKE(1'b0),")
        lines.append(".WE(1'b0), .WADDR(11'b0), .MASK(16'b0), .WDATA(16'b0));")
        for port, lane in zip((3, 11), block.lanes):
            lines.append(f"assign result[{lane}]=q{i}[{port}];")
    lines.extend(["initial begin", 'fd=$fopen("model.hex","w");',
                  'if (!fd) $fatal(1,"cannot open model output");',
                  "for(j=0;j<2048;j=j+1) begin",
                  "word_index=j; #2 clk=1; #1;",
                  'if ((^result)===1\'bx) $fatal(1, "unknown byte at word %0d",j);',
                  '$fdisplay(fd,"%08x",result); #2 clk=0;',
                  "end", "$fclose(fd); $finish;", "end", "endmodule"])
    (directory / "read_ebr.v").write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
    tool(directory, "iverilog", "-g2012", "-DNO_ICE40_DEFAULT_ASSIGNMENTS", "-s", "read_ebr",
         "-o", "read_ebr.vvp", "read_ebr.v", str(cells))
    tool(directory, "vvp", "read_ebr.vvp")
    return parse_hex(directory / "model.hex")


def check_data(image, blocks, expected, actual):
    bad_fields, bad_words = image.compare(blocks, actual, expected)
    if not bad_fields and not bad_words:
        return
    messages = []
    if bad_fields:
        name, row, difference = bad_fields[0]
        messages.append(f"{name} INIT_{row:X} differs, first bit {(difference & -difference).bit_length()-1}")
    if bad_words:
        word, difference = bad_words[0]
        messages.append(f"word {word} byte address 0x{word*4:04x} "
                        f"expected {expected[word]:08x} recovered {actual[word]:08x} "
                        f"xor {difference:08x}")
    raise ValueError(", ".join(messages))


def negative_controls(directory, image, blocks, placements, expected, payload_size):
    """Repack and unpack new scratch images before exercising the same checks."""
    control_results = {}
    targets = [("payload", min(0x123, (payload_size - 2) // 4), 13),
               ("padding", 2047, 31), ("read_mode", 0, 0)]
    for name, word, lane in targets:
        block, = [b for b in blocks if lane in b.lanes]
        row, bit = block.location(word, block.lanes.index(lane))
        if name == "read_mode":
            row = bit = None
        image.write_control(directory / f"{name}.asc", block.site, row, bit)
        tool(directory, "icepack", f"{name}.asc", f"{name}.bin")
        tool(directory, "icepack", "-u", f"{name}.bin", f"{name}-unpacked.asc")
        changed = Image(directory / f"{name}-unpacked.asc")
        if name == "read_mode":
            require(changed.data == image.data, "mode control changed RAM data")
            try:
                changed.check_modes(placements)
            except ValueError as error:
                control_results[name] = {"rejected": True, "reason": str(error)}
                continue
            raise ValueError("read mode mutation escaped detection")
        changed.check_modes(placements)
        recovered = changed.recover(blocks)
        differences, words = changed.compare(blocks, recovered, expected)
        require(differences == [(block.name, row, 1 << bit)] and words == [(word, 1 << lane)],
                f"{name} must differ at exactly the selected physical and logical bit")
        try:
            check_data(changed, blocks, expected, recovered)
        except ValueError as error:
            control_results[name] = dict(rejected=True, site=block.site, init=f"INIT_{row:X}",
                                         init_bit=bit, word=word, word_bit=lane, reason=str(error))
            continue
        raise ValueError(f"{name} mutation escaped detection")
    return control_results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, help="private path for the unpacked data and controls")
    parser.add_argument("--bitstream", type=Path, default=ROOT / "artifacts/reed8.bin")
    parser.add_argument("--firmware", type=Path, default=ROOT / "artifacts/firmware.hex")
    parser.add_argument("--payload", type=Path, default=ROOT / "artifacts/firmware.bin")
    parser.add_argument("--mapped", type=Path, default=ROOT / "evidence/mapped.zip")
    parser.add_argument("--synth", type=Path, help="standalone reed_top.json, with --routed")
    parser.add_argument("--routed", type=Path, help="standalone routed.json, with --synth")
    parser.add_argument("--cells", type=Path, help="also sweep the official iCE40 SB_RAM40_4K model")
    args = parser.parse_args()
    if (args.synth is None) != (args.routed is None):
        parser.error("supply both --synth and --routed, or neither")
    work = (args.work or Path(tempfile.mkdtemp(prefix="reed8-init-"))).resolve()
    work.mkdir(exist_ok=True, parents=True)
    print(f"Artifacts in {work}", flush=True)
    report = {"status": "RUNNING", "python": platform.python_version()}
    output = work / "summary.json"

    def save():
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")

    save()
    try:
        synth, routed, asc = read_mapping(args)
        blocks, placements, checked = map_blocks(json.loads(synth), json.loads(routed))
        source = args.bitstream.read_bytes()
        report.update(bitstream_sha256=sha(source), synth_sha256=sha(synth),
                      routed_sha256=sha(routed),
                      checker_sha256={k: sha((HERE / k).read_bytes()) for k in ("mapping.py", "run.py")})
        # Explicit -u also works on systems whose iceunpack executable name
        # is not recognized automatically. Work on a copy throughout.
        (work / "input.bin").write_bytes(source)
        tool(work, "icepack", "-u", "input.bin", "input.asc")
        image = Image(work / "input.asc")
        image.check_modes(placements)
        actual = image.recover(blocks)
        binary = b"".join(word.to_bytes(4, "little") for word in actual)
        (work / "recovered.bin").write_bytes(binary)
        (work / "recovered.hex").write_text("".join(f"{word:08x}\n" for word in actual),
                                            encoding="ascii", newline="\n")
        report.update(ebr_powered=len(placements), firmware_ebrs=len(blocks),
                      netlist_pin_checks=checked, recovered_bytes=len(binary),
                      recovered_sha256=sha(binary), addresses=[list(t) for t in sorted({b.addr for b in blocks})],
                      blocks=[dict(name=b.name, site=b.site, logical_bits=b.lanes) for b in blocks])
        if args.cells:
            model = simulate(work, args.cells.resolve(), image, blocks)
            require(model == actual, "four-state RAM readout differs from Python reconstruction")
            report["model"] = {"words_matched": len(model), "cells_sha256": sha(args.cells.read_bytes())}
        else:
            report["model"] = None

        # First contact with either expected firmware file occurs here.
        expected = parse_hex(args.firmware)
        check_data(image, blocks, expected, actual)
        payload = args.payload.read_bytes()
        require(2 <= len(payload) < len(binary), "expected a nonempty payload and some padding")
        require(binary == payload.ljust(8192, b"\x00"), "payload or trailing zero padding differs")
        report.update(firmware_hex_sha256=sha(args.firmware.read_bytes()),
                      payload_sha256=sha(payload), payload_bytes=len(payload),
                      zero_padding_bytes=len(binary)-len(payload), matched_words=len(actual),
                      matched_init_fields=16*len(blocks), matched_init_bits=4096*len(blocks))
        if asc is not None:
            (work / "placed.asc").write_bytes(asc)
            tool(work, "icepack", "placed.asc", "placed.bin")
            require((work / "placed.bin").read_bytes() == source,
                    "routed ASC did not reproduce this bitstream byte for byte")
            report["archived_asc_repacked_identically"] = True
        else:
            report["archived_asc_repacked_identically"] = None
        save()
        report["negative_controls"] = negative_controls(work, image, blocks, placements,
                                                       expected, len(payload))
        report["status"] = "PASS"
        save()
        print(f"PASS {len(actual)} words, {len(binary)} bytes, {len(blocks)} EBRs, "
              f"{checked} routed pin checks and 3 rejected controls\n{output}")
        return 0
    except Exception as error:
        report.update(status="FAIL", error=f"{type(error).__name__}: {error}")
        save()
        print(f"FAIL {report['error']}\n{output}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
