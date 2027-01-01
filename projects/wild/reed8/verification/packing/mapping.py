"""Bind the Reed 8 RAM read lanes to IceStorm's unpacked UP5K EBR rows."""

from dataclasses import dataclass
import re


def require(ok, message):
    if not ok:
        raise ValueError(message)


@dataclass(frozen=True)
class Block:
    name: str
    site: tuple[int, int]
    addr: tuple[int, ...]       # logical word bit at each physical RADDR pin
    lanes: tuple[int, int]      # ram_rdata bit driven by pins 3 and 11
    netlist_init: tuple[int, ...]

    def location(self, word, group):
        address = sum(((word >> src) & 1) << pin for pin, src in enumerate(self.addr))
        # In mode 3 the row is RADDR[7:0]. RADDR[10:8] selects one
        # bit from each group of eight. The low group drives RDATA[3].
        offset = 16 * (address & 255) + 8 * group + (address >> 8)
        return divmod(offset, 256)


def init_rows(cell):
    rows = [cell["parameters"][f"INIT_{i:X}"] for i in range(16)]
    require(all(re.fullmatch("[01]{256}", x) for x in rows), "unknown or malformed RAM INIT")
    return tuple(int(x, 2) for x in rows)


def map_blocks(synth, route):
    """Follow the actual net aliases, independent of lexical cell ordering."""
    s = synth["modules"]["reed_top"]
    r = route["modules"]["top"]
    require(r["settings"]["arch.type"] == "up5k", "expected a UP5K route")
    cpu_addr = s["netnames"]["cpu.mem_addr"]["bits"][2:13]
    store = s["netnames"]["cpu.mem_wdata"]["bits"]
    output = s["netnames"]["ram_rdata"]["bits"]
    for bundle, width in ((cpu_addr, 11), (store, 32), (output, 32)):
        require(len(bundle) == len(set(bundle)) == width and all(isinstance(x, int) for x in bundle),
                "unexpected memory bus geometry")

    # nextpnr may retain a different alias of a named Yosys bit. Resolve the
    # scalar name it retained back to the original synthesis net number.
    alias = {}
    for name, desc in s["netnames"].items():
        bits = desc["bits"]
        if len(bits) == 1:
            alias[name] = bits[0]
        for i, net in enumerate(bits):
            subscript = desc.get("offset", 0) + (len(bits)-1-i if desc.get("upto") else i)
            alias[f"{name}[{subscript}]"] = net
    routed_ids = {}
    for name, desc in r["netnames"].items():
        if name in alias and len(desc["bits"]) == 1:
            routed_ids.setdefault(desc["bits"][0], set()).add(alias[name])

    placements = {}
    blocks = []
    linked_pins = 0
    for name, packed in r["cells"].items():
        if packed["type"] != "ICESTORM_RAM":
            continue
        match = re.fullmatch(r"X(\d+)/Y(\d+)/ram", packed["attributes"]["NEXTPNR_BEL"])
        require(match and name.endswith("_RAM"), f"unrecognized EBR placement {name}")
        site = tuple(map(int, match.groups()))
        require(site not in placements, f"duplicate EBR at {site}")
        logical = name.removesuffix("_RAM")
        cell = s["cells"][logical]
        require(cell["type"] == "SB_RAM40_4K", f"unexpected RAM type {logical}")
        mode = tuple(packed["parameters"][key] for key in ("READ_MODE", "WRITE_MODE"))
        require(mode == tuple(cell["parameters"][key] for key in ("READ_MODE", "WRITE_MODE")),
                f"mode disagreement across netlists for {logical}")
        placements[site] = mode
        pins = cell["connections"]
        if set(output).isdisjoint(pins["RDATA"]):
            continue
        require(mode == ("11", "11"), f"{logical} is not a 2048 x 2 block")
        require(pins["WADDR"] == pins["RADDR"] and sorted(pins["RADDR"]) == sorted(cpu_addr),
                f"{logical} does not address all 2048 words symmetrically")
        order = tuple(cpu_addr.index(n) for n in pins["RADDR"])
        lanes = tuple(output.index(pins["RDATA"][pin]) for pin in (3, 11))
        require(all(pins["WDATA"][pin] == store[lane] for pin, lane in zip((3, 11), lanes)),
                f"{logical} read/write bit lanes disagree")
        for port, positions in (("RADDR", range(11)), ("WADDR", range(11)),
                                ("RDATA", (3, 11)), ("WDATA", (3, 11))):
            for pin in positions:
                wire, = packed["connections"][f"{port}_{pin}"]
                require(routed_ids.get(wire) == {pins[port][pin]},
                        f"{logical} {port}[{pin}] routed net differs from synthesis")
                linked_pins += 1
        init = init_rows(cell)
        require(init == init_rows(packed), f"{logical} INIT differs across netlists")
        blocks.append(Block(logical, site, order, lanes, init))
    require(len(blocks) == 16 and sorted(b for ebr in blocks for b in ebr.lanes) == list(range(32)),
            "expected exactly one driver for each of the 32 RAM output bits")
    return sorted(blocks, key=lambda b: b.lanes), placements, linked_pins


class Image:
    """An iceunpack ASC file for this project's 5k device."""

    def __init__(self, path):
        self.lines = path.read_text(encoding="ascii").splitlines()
        self.positions = {}
        self.data = {}
        self.modes = {}
        require([x for x in self.lines if x.startswith(".device ")] == [".device 5k"],
                "expected an iCE40 5k image")
        for i, line in enumerate(self.lines):
            match = re.fullmatch(r"\.(ram_data|ramb_tile|ramt_tile) (\d+) (\d+)", line)
            if not match:
                continue
            kind = match[1]
            site = (int(match[2]), int(match[3]))
            require((kind, site) not in self.positions, f"duplicate {kind} at {site}")
            self.positions[kind, site] = i + 1
            rows = self.lines[i+1:i+17]
            pattern = r"[0-9a-fA-F]{64}" if kind == "ram_data" else r"[01]{42}"
            require(len(rows) == 16 and all(re.fullmatch(pattern, row) for row in rows),
                    f"malformed {kind} at {site}")
            if kind == "ram_data":
                self.data[site] = tuple(int(row, 16) for row in rows)
        require(len(self.data) == 30, "expected the 30 physical UP5K EBR data sites")
        for site in self.data:
            x, y = site
            lower = self.positions["ramb_tile", site]
            upper = self.positions["ramt_tile", (x, y + 1)]
            # IceStorm RamConfig PowerUp and CBIT_3..0 for UP5K.
            if self.lines[lower + 1][7] == "1":
                self.modes[site] = (self.lines[upper+2][7] + self.lines[upper+3][7],
                                    self.lines[upper][7] + self.lines[upper+1][7])

    def check_modes(self, placements):
        for site in set(self.modes) | set(placements):
            require(self.modes.get(site) == placements.get(site),
                    f"power/mode mismatch at {site}: image {self.modes.get(site)}, "
                    f"route {placements.get(site)}")

    def recover(self, blocks):
        """Read only the physical ASC data and the address/data pin maps."""
        words = [0] * 2048
        for block in blocks:
            actual = self.data[block.site]
            visited = set()
            for word in range(2048):
                for group, lane in enumerate(block.lanes):
                    row, bit = block.location(word, group)
                    visited.add((row, bit))
                    words[word] |= ((actual[row] >> bit) & 1) << lane
            require(len(visited) == 4096, f"incomplete bit coverage for {block.name}")
        return words

    def compare(self, blocks, words, firmware):
        differences = []
        for block in blocks:
            for i, (a, b) in enumerate(zip(self.data[block.site], block.netlist_init)):
                if a != b:
                    differences.append((block.name, i, a ^ b))
        bad_words = [(i, x ^ y) for i, (x, y) in enumerate(zip(words, firmware)) if x != y]
        return differences, bad_words

    def write_control(self, output, site, row, bit):
        lines = self.lines.copy()
        if row is None:
            x, y = site
            i = self.positions["ramt_tile", (x, y + 1)] + 3
            line = lines[i]
            lines[i] = line[:7] + str(1 - int(line[7])) + line[8:]
        else:
            i = self.positions["ram_data", site] + row
            lines[i] = f"{int(lines[i], 16) ^ (1 << bit):064x}"
        output.write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
