#!/usr/bin/env node
"use strict";

const assert = require("assert");
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");

const I2C = require("./i2c_decoder.js");
const embeddedTrace = require("./trace_data.js");

const ROOT = path.resolve(__dirname, "..");
const RTC_BIN = path.join(ROOT, "examples", "rtc.bin");
const RTC_SIGROK = path.join(ROOT, "examples", "rtc.sigrok.txt");

let passed = 0;
function test(name, fn) {
    fn();
    passed++;
    console.log("[PASS]", name);
}

// Helper to synthesize clean I2C waveforms (D0=SCL, D1=SDA, D2-D7=1)
function buildI2CSamples(actions, idleHead = 8, idleTail = 8, step = 4) {
    const out = [];
    let scl = 1, sda = 1;
    const emit = (count) => {
        const b = 0xFC | (sda << 1) | scl;
        for (let i = 0; i < count; i++) out.push(b);
    };
    const sendBit = (bit) => {
        scl = 0; emit(1);
        sda = bit ? 1 : 0; emit(Math.max(1, step - 2));
        scl = 1; emit(2);
    };
    emit(idleHead);
    for (const act of actions) {
        if (act.type === "START") {
            scl = 1; sda = 1; emit(2);
            sda = 0; emit(2);
            scl = 0; emit(2);
        } else if (act.type === "SR") {
            scl = 0; emit(1);
            sda = 1; emit(2);
            scl = 1; emit(2);
            sda = 0; emit(2);
            scl = 0; emit(2);
        } else if (act.type === "STOP") {
            scl = 0; emit(1);
            sda = 0; emit(2);
            scl = 1; emit(2);
            sda = 1; emit(2);
        } else if (act.type === "BYTE") {
            for (let b = 7; b >= 0; b--) sendBit((act.value >> b) & 1);
            sendBit(act.ack ? 0 : 1);
        }
    }
    emit(idleTail);
    return new Uint8Array(out);
}

// 1. Embedded trace_data.js must match examples/rtc.bin byte-for-byte
test("trace_data.js embedded fallback matches examples/rtc.bin exactly", () => {
    const diskBytes = new Uint8Array(fs.readFileSync(RTC_BIN));
    const embBytes = I2C.base64ToUint8Array(embeddedTrace.bytesBase64);
    assert.strictEqual(embBytes.length, 1000);
    assert.strictEqual(diskBytes.length, 1000);
    assert.strictEqual(embeddedTrace.rateHz, 500000);
    assert.strictEqual(embeddedTrace.isShippedRtc, true);
    for (let i = 0; i < 1000; i++) {
        assert.strictEqual(embBytes[i], diskBytes[i], `Byte mismatch at ${i}`);
        assert.strictEqual(embBytes[i] >> 2, 0x3F, `Upper channels D2..D7 not high at ${i}`);
    }
    const sha = crypto.createHash("sha256").update(embBytes).digest("hex");
    assert.strictEqual(sha, embeddedTrace.sha256);
});

// 2. Algorithmic decoder matches sigrok-cli reference output on examples/rtc.bin
test("decodeI2C matches examples/rtc.sigrok.txt sample-for-sample", () => {
    const diskBytes = new Uint8Array(fs.readFileSync(RTC_BIN));
    const dec = I2C.decodeI2C(diskBytes, { rateHz: 500000 });

    assert.strictEqual(dec.transactions.length, 1);
    const tx = dec.transactions[0];
    assert.strictEqual(tx.complete, true);
    assert.strictEqual(tx.startSample, 10);
    assert.strictEqual(tx.endSample, 552);
    assert.strictEqual(tx.transfers.length, 2);

    // Transfer 0: Address write 0x68 (ACK), Data write 0x00 (ACK)
    assert.strictEqual(tx.transfers[0].address, 0x68);
    assert.strictEqual(tx.transfers[0].rw, "W");
    assert.strictEqual(tx.transfers[0].addrAck, true);
    assert.deepStrictEqual(tx.transfers[0].dataBytes.map(b => b.value), [0x00]);
    assert.strictEqual(tx.transfers[0].dataBytes[0].ack, true);

    // Transfer 1: Repeated Start @ 114, Address read 0x68 (ACK), 8 data bytes ending with NACK
    assert.strictEqual(tx.transfers[1].isRepeat, true);
    assert.strictEqual(tx.transfers[1].startSample, 114);
    assert.strictEqual(tx.transfers[1].address, 0x68);
    assert.strictEqual(tx.transfers[1].rw, "R");
    assert.strictEqual(tx.transfers[1].addrAck, true);
    const expectedBytes = [0x41, 0x39, 0x68, 0x06, 0x02, 0x02, 0x19, 0x03];
    assert.deepStrictEqual(tx.transfers[1].dataBytes.map(b => b.value), expectedBytes);
    assert.deepStrictEqual(
        tx.transfers[1].dataBytes.map(b => b.ack),
        [true, true, true, true, true, true, true, false]
    );

    // Compare against parsed sigrok reference file!
    const sigrokLines = fs.readFileSync(RTC_SIGROK, "utf8").trim().split(/\r?\n/);
    const sigrokStarts = sigrokLines.filter(l => l.endsWith(": Start")).map(l => parseInt(l, 10));
    const sigrokRepeats = sigrokLines.filter(l => l.endsWith(": Start repeat")).map(l => parseInt(l, 10));
    const sigrokStops = sigrokLines.filter(l => l.endsWith(": Stop")).map(l => parseInt(l, 10));
    const sigrokDataReads = sigrokLines
        .filter(l => l.includes(": Data read: "))
        .map(l => {
            const m = l.match(/^(\d+)-(\d+) i2c-1: Data read: ([0-9a-fA-F]{2})$/);
            return { start: +m[1], end: +m[2], val: parseInt(m[3], 16) };
        });

    assert.deepStrictEqual(sigrokStarts, [10]);
    assert.deepStrictEqual(sigrokRepeats, [114]);
    assert.deepStrictEqual(sigrokStops, [552]);
    assert.strictEqual(sigrokDataReads.length, 8);
    for (let i = 0; i < 8; i++) {
        const b = tx.transfers[1].dataBytes[i];
        assert.strictEqual(b.value, sigrokDataReads[i].val);
        assert.strictEqual(b.startSample, sigrokDataReads[i].start);
        assert.strictEqual(b.endSample, sigrokDataReads[i].end);
    }
    // Verify last byte (0x03) NACK interval matches sigrok 541-546
    const lastByte = tx.transfers[1].dataBytes[7];
    assert.strictEqual(lastByte.ack, false);
    assert.strictEqual(lastByte.ackSample, 541);
    assert.strictEqual(lastByte.ackEndSample, 546);
});

// 3. DS1307 analyzer on shipped trace
test("analyzeDS1307 decodes 20:39:41 (8 PM) and Control 0x03 (RS=11, SQWE=0) on shipped trace", () => {
    const diskBytes = new Uint8Array(fs.readFileSync(RTC_BIN));
    const dec = I2C.decodeI2C(diskBytes, { rateHz: 500000 });
    const ds = I2C.analyzeDS1307(dec, { isShippedRtc: true });

    assert.ok(ds);
    assert.strictEqual(ds.isShippedCaseStudy, true);
    assert.strictEqual(ds.startReg, 0x00);
    assert.strictEqual(ds.readCount, 8);
    assert.strictEqual(ds.hours.raw, 0x68);
    assert.strictEqual(ds.hours.mode12, true);
    assert.strictEqual(ds.hours.isPM, true);
    assert.strictEqual(ds.hours.hour12, 8);
    assert.strictEqual(ds.hours.hour24, 20);
    assert.strictEqual(ds.hours.sameAsSlaveAddr, true);
    assert.strictEqual(ds.time12Str, "8:39:41 PM");
    assert.strictEqual(ds.time24Str, "20:39:41");
    assert.strictEqual(ds.control.raw, 0x03);
    assert.strictEqual(ds.control.rs, 3);
    assert.strictEqual(ds.control.rsBinary, "11");
    assert.strictEqual(ds.control.configuredRate, "32.768 kHz");
    assert.strictEqual(ds.control.sqwe, 0);
    assert.strictEqual(ds.control.outputEnabled, false);
});

// 4. Non-hardcoding test: modified DS1307 trace (SQWE=1, 0x13, 12h AM 0x48, different seconds)
test("analyzeDS1307 computes live values on synthetic DS1307 trace (SQWE=1, 08:15:22 AM) and disables shipped case study", () => {
    const synth = buildI2CSamples([
        { type: "START" },
        { type: "BYTE", value: (0x68 << 1) | 0, ack: true },
        { type: "BYTE", value: 0x00, ack: true },
        { type: "SR" },
        { type: "BYTE", value: (0x68 << 1) | 1, ack: true },
        { type: "BYTE", value: 0x22, ack: true },  // 22s
        { type: "BYTE", value: 0x15, ack: true },  // 15m
        { type: "BYTE", value: 0x48, ack: true },  // 12h mode, AM, 8 -> 08:15:22
        { type: "BYTE", value: 0x03, ack: true },
        { type: "BYTE", value: 0x14, ack: true },
        { type: "BYTE", value: 0x07, ack: true },
        { type: "BYTE", value: 0x24, ack: true },
        { type: "BYTE", value: 0x13, ack: false }, // SQWE=1, RS=11 (32.768 kHz ENABLED!)
        { type: "STOP" }
    ]);
    const dec = I2C.decodeI2C(synth, { rateHz: 1000000 });
    const ds = I2C.analyzeDS1307(dec, { isShippedRtc: false });
    assert.ok(ds);
    assert.strictEqual(ds.isShippedCaseStudy, false);
    assert.strictEqual(ds.time24Str, "08:15:22");
    assert.strictEqual(ds.hours.isPM, false);
    assert.strictEqual(ds.control.raw, 0x13);
    assert.strictEqual(ds.control.sqwe, 1);
    assert.strictEqual(ds.control.outputEnabled, true);
    assert.strictEqual(ds.control.configuredRate, "32.768 kHz");

    // Even if someone mistakenly passes isShippedRtc:true with different bytes, case study must NOT trigger!
    const dsFlagged = I2C.analyzeDS1307(dec, { isShippedRtc: true });
    assert.strictEqual(dsFlagged.isShippedCaseStudy, false);
});

// 5. Non-DS1307 multi-transaction synthetic I2C traffic (different addresses, NACK on address, idle bus)
test("decodeI2C handles arbitrary multi-transaction I2C, address NACK, and idle waveforms", () => {
    const synth = buildI2CSamples([
        { type: "START" },
        { type: "BYTE", value: (0x50 << 1) | 0, ack: true },
        { type: "BYTE", value: 0xAB, ack: true },
        { type: "BYTE", value: 0xCD, ack: false },
        { type: "STOP" },
        { type: "START" },
        { type: "BYTE", value: (0x3C << 1) | 1, ack: false },
        { type: "STOP" }
    ]);
    const dec = I2C.decodeI2C(synth, { rateHz: 250000 });
    assert.strictEqual(dec.transactions.length, 2);
    assert.strictEqual(dec.transactions[0].transfers[0].address, 0x50);
    assert.deepStrictEqual(dec.transactions[0].transfers[0].dataBytes.map(b => b.value), [0xAB, 0xCD]);
    assert.deepStrictEqual(dec.transactions[0].transfers[0].dataBytes.map(b => b.ack), [true, false]);
    assert.strictEqual(dec.transactions[1].transfers[0].address, 0x3C);
    assert.strictEqual(dec.transactions[1].transfers[0].rw, "R");
    assert.strictEqual(dec.transactions[1].transfers[0].addrAck, false);
    assert.strictEqual(I2C.analyzeDS1307(dec, { isShippedRtc: false }), null);

    // Idle-only bus produces zero transactions
    const idle = new Uint8Array(64).fill(0xFF);
    const decIdle = I2C.decodeI2C(idle, { rateHz: 500000 });
    assert.strictEqual(decIdle.transactions.length, 0);
    assert.strictEqual(decIdle.bytes.length, 0);
    assert.strictEqual(decIdle.activeRange, null);
});

// 6. CSV export verification
test("exportDecodedCSV generates valid header and rows matching decoded bytes", () => {
    const diskBytes = new Uint8Array(fs.readFileSync(RTC_BIN));
    const dec = I2C.decodeI2C(diskBytes, { rateHz: 500000 });
    const csv = I2C.exportDecodedCSV(dec);
    const lines = csv.trim().split("\n");
    // 1 header + 11 bytes (AddrW 68, DataW 00, AddrR 68, 8 DataR bytes)
    assert.strictEqual(lines.length, 12);
    assert.ok(lines[0].startsWith("tx_index,transfer_index,byte_index,kind,"));
    assert.ok(lines[lines.length - 1].includes("DATA_R,0x68,R,0x03,00000011,NACK,501,541"));
});

// 7. HTML/JS structural integrity check (offline file:// compatibility, compiled RTL identity, all IDs match)
test("index.html and app.js satisfy offline file:// and DOM contract with the bundled model", () => {
    const html = fs.readFileSync(path.join(__dirname, "index.html"), "utf8");
    const appSrc = fs.readFileSync(path.join(__dirname, "app.js"), "utf8");

    const code = fs.readFileSync(path.join(__dirname,"rtl.js"));
    const model = JSON.parse(fs.readFileSync(path.join(ROOT,"evidence/model.json")));
    assert.strictEqual(crypto.createHash("sha256").update(code).digest("hex"), model.script_sha256);
    assert.ok(html.includes('<script src="rtl.js"></script>'), "Missing optional <script src=\"rtl.js\"></script>");

    // Must NOT use type="module" or remote stylesheets/fonts/CDNs
    assert.ok(!html.includes('type="module"'), "Avoid type=module for file:// compatibility");
    assert.ok(!/https?:\/\/fonts\./i.test(html), "Must not load remote fonts");
    assert.ok(!/<link[^>]+rel=["']stylesheet["']/i.test(html), "Must not load external stylesheets");

    // Must include required authoritative source links
    assert.ok(html.includes("https://www.analog.com/media/en/technical-documentation/data-sheets/DS1307.pdf#page=9"));
    assert.ok(html.includes("https://github.com/sigrokproject/sigrok-dumps/tree/0ad13477abc959d37fc9a5acbd23901c371c9c76/i2c/rtc_dallas_ds1307"));
    assert.ok(html.includes("examples/rtc.bin"));

    // Every getElementById("...") in app.js must exist as id="..." in index.html
    const idMatches = [...appSrc.matchAll(/getElementById\("([^"]+)"\)/g)].map(m => m[1]);
    assert.ok(idMatches.length > 30);
    for (const id of idMatches) {
        assert.ok(html.includes(`id="${id}"`), `Missing DOM id="${id}" in index.html`);
    }
});

test("integer divider and nearest supported frequency", () => {
    for(const v of ["","0","65537","1e3","24.5","-8"]) assert(!I2C.parseStrictDivisor(v).ok);
    for(const v of [1,2,24,65536]) assert.strictEqual(I2C.parseStrictDivisor(String(v)).value,v);
    for(const [rate,d] of [[500000,24],[8500000,2],[10000000,1],[100,65536],[12000000,1]])
        assert.strictEqual(I2C.suggestDivisor(rate),d);
});

async function testModel(){
    require("./rtl.js");
    const input = I2C.base64ToUint8Array(embeddedTrace.bytesBase64), progress=[];
    const res = await Reed8RTL.replay(input,24,ev=>progress.push(ev.progress));
    assert(progress.length>2 && progress[0]===0 && progress.at(-1)===1);
    assert(progress.every((p,i)=>p>=0 && p<=1 && (i===0 || p>=progress[i-1])));
    assert.strictEqual(res.mismatch,0);
    assert.strictEqual(res.trigger,10);
    assert.deepStrictEqual(Buffer.from(res.data),fs.readFileSync(RTC_BIN));
    await assert.rejects(Reed8RTL.replay(input,24.5));
    console.log("[PASS] Compiled WebAssembly full-system RTC replay and invalid-divisor rejection");
    console.log("All "+(passed+1)+" offline instrument checks passed.");
}
testModel().catch(err=>{console.error(err);process.exitCode=1;});
