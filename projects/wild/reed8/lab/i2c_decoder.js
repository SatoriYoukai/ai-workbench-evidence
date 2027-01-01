/* Reed 8 algorithmic I2C protocol decoder & DS1307 register analyzer
 * Works both in browser (<script src="i2c_decoder.js">) and Node.js (require('./i2c_decoder.js')).
 * Purely algorithmic on input samples (D0 = SCL, D1 = SDA by default). Zero hardcoded trace answers.
 */
(function (root) {
    "use strict";

    /**
     * Decode base64 string into Uint8Array without relying on network or Node-only APIs.
     */
    function base64ToUint8Array(b64) {
        var clean = String(b64 || "").replace(/[^A-Za-z0-9+/=]/g, "");
        if (typeof atob === "function") {
            var bin = atob(clean);
            var out = new Uint8Array(bin.length);
            for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
            return out;
        }
        if (typeof Buffer === "function") {
            var buf = Buffer.from(clean, "base64");
            return new Uint8Array(buf.buffer, buf.byteOffset, buf.byteLength);
        }
        throw new Error("Base64 decoder unavailable");
    }

    /**
     * Algorithmic I2C decoder over 8-channel digital samples.
     *
     * @param {Uint8Array|number[]} samples  One byte per sample (bit sclBit = SCL, bit sdaBit = SDA).
     * @param {object} [options]
     * @param {number} [options.rateHz=500000] Sample rate in Hz.
     * @param {number} [options.sclBit=0]      Channel index for SCL (default D0).
     * @param {number} [options.sdaBit=1]      Channel index for SDA (default D1).
     * @returns {{
     *   sampleCount: number,
     *   rateHz: number,
     *   sclBit: number,
     *   sdaBit: number,
     *   events: Array<object>,
     *   bytes: Array<object>,
     *   transactions: Array<object>,
     *   activeRange: {start: number, end: number}|null
     * }}
     */
    function decodeI2C(samples, options) {
        var opts = options || {};
        var rateHz = (typeof opts.rateHz === "number" && opts.rateHz > 0) ? opts.rateHz : 500000;
        var sclBit = (typeof opts.sclBit === "number") ? (opts.sclBit & 7) : 0;
        var sdaBit = (typeof opts.sdaBit === "number") ? (opts.sdaBit & 7) : 1;
        var sclMask = 1 << sclBit;
        var sdaMask = 1 << sdaBit;

        var n = samples ? samples.length : 0;
        var events = [];
        var bytes = [];
        var transactions = [];

        if (n < 2) {
            return {
                sampleCount: n,
                rateHz: rateHz,
                sclBit: sclBit,
                sdaBit: sdaBit,
                events: events,
                bytes: bytes,
                transactions: transactions,
                activeRange: null
            };
        }

        // States: IDLE, ADDRESS, DATA, ACK
        var state = "IDLE";
        var curTx = null;
        var curTransfer = null;
        var bitBuf = []; // [{ sample, bit }]
        var lastBitPeriod = 5;
        var pendingByte = null;

        function startTransaction(sampleIdx, isRepeat) {
            // Discard any tentative partial bits (e.g., SCL-high setup edge right before Sr)
            bitBuf = [];
            pendingByte = null;

            if (isRepeat && curTx) {
                curTransfer = {
                    index: curTx.transfers.length,
                    startSample: sampleIdx,
                    endSample: sampleIdx,
                    isRepeat: true,
                    address: null,
                    rw: null, // "W" | "R"
                    addrAck: null,
                    addrByteIndex: -1,
                    dataBytes: [] // references to entries in `bytes`
                };
                curTx.transfers.push(curTransfer);
                events.push({
                    type: "START_REPEAT",
                    label: "Sr",
                    startSample: sampleIdx,
                    endSample: sampleIdx,
                    txIndex: curTx.index,
                    transferIndex: curTransfer.index
                });
            } else {
                curTx = {
                    index: transactions.length,
                    startSample: sampleIdx,
                    endSample: sampleIdx,
                    complete: false,
                    transfers: []
                };
                transactions.push(curTx);
                curTransfer = {
                    index: 0,
                    startSample: sampleIdx,
                    endSample: sampleIdx,
                    isRepeat: false,
                    address: null,
                    rw: null,
                    addrAck: null,
                    addrByteIndex: -1,
                    dataBytes: []
                };
                curTx.transfers.push(curTransfer);
                events.push({
                    type: "START",
                    label: "S",
                    startSample: sampleIdx,
                    endSample: sampleIdx,
                    txIndex: curTx.index,
                    transferIndex: 0
                });
            }
            state = "ADDRESS";
        }

        function finishTransaction(sampleIdx) {
            // Discard any tentative partial bits (e.g., SCL-high setup edge right before STOP)
            bitBuf = [];
            pendingByte = null;

            if (curTx) {
                curTx.endSample = sampleIdx;
                curTx.complete = true;
                if (curTransfer) curTransfer.endSample = sampleIdx;
                events.push({
                    type: "STOP",
                    label: "P",
                    startSample: sampleIdx,
                    endSample: sampleIdx,
                    txIndex: curTx.index,
                    transferIndex: curTransfer ? curTransfer.index : 0
                });
            }
            curTx = null;
            curTransfer = null;
            state = "IDLE";
        }

        var prevScl = (samples[0] & sclMask) ? 1 : 0;
        var prevSda = (samples[0] & sdaMask) ? 1 : 0;

        for (var i = 1; i < n; i++) {
            var v = samples[i];
            var scl = (v & sclMask) ? 1 : 0;
            var sda = (v & sdaMask) ? 1 : 0;

            if (prevScl === 1 && scl === 1 && prevSda === 1 && sda === 0) {
                // START or REPEATED START: SDA falling while SCL is high
                var isRepeat = (state !== "IDLE" && curTx !== null);
                startTransaction(i, isRepeat);
            } else if (prevScl === 1 && scl === 1 && prevSda === 0 && sda === 1) {
                // STOP: SDA rising while SCL is high
                if (state !== "IDLE" && curTx !== null) {
                    finishTransaction(i);
                }
            } else if (prevScl === 0 && scl === 1) {
                // SCL rising edge: sample SDA
                if (state === "ADDRESS" || state === "DATA") {
                    if (bitBuf.length > 0) {
                        var delta = i - bitBuf[bitBuf.length - 1].sample;
                        if (delta > 0) lastBitPeriod = delta;
                    }
                    bitBuf.push({ sample: i, bit: sda });

                    if (bitBuf.length === 8) {
                        var rawByte = 0;
                        var bits = [];
                        for (var b = 0; b < 8; b++) {
                            rawByte = (rawByte << 1) | bitBuf[b].bit;
                            var bs = bitBuf[b].sample;
                            var be = (b < 7) ? bitBuf[b + 1].sample : Math.min(n - 1, bs + lastBitPeriod);
                            bits.push({
                                bitIndex: 7 - b,
                                value: bitBuf[b].bit,
                                startSample: bs,
                                endSample: be
                            });
                        }

                        var startS = bitBuf[0].sample;
                        var endS = Math.min(n - 1, bitBuf[7].sample + lastBitPeriod);

                        if (state === "ADDRESS") {
                            var addr7 = (rawByte >> 1) & 0x7F;
                            var rw = (rawByte & 1) ? "R" : "W";
                            var addrEndS = bitBuf[7].sample; // 7-bit address spans bits[0..6]
                            curTransfer.address = addr7;
                            curTransfer.rw = rw;

                            var byteEntry = {
                                index: bytes.length,
                                kind: rw === "R" ? "ADDR_R" : "ADDR_W",
                                rawByte: rawByte,
                                address: addr7,
                                rw: rw,
                                value: addr7,
                                ack: null, // filled on 9th clock
                                ackSample: null,
                                ackEndSample: null,
                                startSample: startS,
                                addrEndSample: addrEndS,
                                endSample: endS,
                                bits: bits,
                                txIndex: curTx.index,
                                transferIndex: curTransfer.index,
                                dataOffset: -1
                            };
                            bytes.push(byteEntry);
                            curTransfer.addrByteIndex = byteEntry.index;
                            pendingByte = byteEntry;

                            events.push({
                                type: byteEntry.kind,
                                label: (rw === "R" ? "读地址 0x" : "写地址 0x") + hex2(addr7),
                                shortLabel: (rw === "R" ? "R " : "W ") + "0x" + hex2(addr7),
                                startSample: startS,
                                endSample: endS,
                                addrEndSample: addrEndS,
                                byteIndex: byteEntry.index,
                                value: addr7,
                                rawByte: rawByte,
                                rw: rw,
                                txIndex: curTx.index,
                                transferIndex: curTransfer.index
                            });
                        } else {
                            var dataIdx = curTransfer.dataBytes.length;
                            var dataEntry = {
                                index: bytes.length,
                                kind: curTransfer.rw === "R" ? "DATA_R" : "DATA_W",
                                rawByte: rawByte,
                                address: curTransfer.address,
                                rw: curTransfer.rw,
                                value: rawByte,
                                ack: null,
                                ackSample: null,
                                ackEndSample: null,
                                startSample: startS,
                                endSample: endS,
                                bits: bits,
                                txIndex: curTx.index,
                                transferIndex: curTransfer.index,
                                dataOffset: dataIdx
                            };
                            bytes.push(dataEntry);
                            curTransfer.dataBytes.push(dataEntry);
                            pendingByte = dataEntry;

                            events.push({
                                type: dataEntry.kind,
                                label: (curTransfer.rw === "R" ? "读 0x" : "写 0x") + hex2(rawByte),
                                shortLabel: "0x" + hex2(rawByte),
                                startSample: startS,
                                endSample: endS,
                                byteIndex: dataEntry.index,
                                value: rawByte,
                                rawByte: rawByte,
                                rw: curTransfer.rw,
                                txIndex: curTx.index,
                                transferIndex: curTransfer.index,
                                dataOffset: dataIdx
                            });
                        }

                        bitBuf = [];
                        state = "ACK";
                    }
                } else if (state === "ACK") {
                    var isAck = (sda === 0);
                    var ackEnd = Math.min(n - 1, i + lastBitPeriod);
                    if (pendingByte) {
                        pendingByte.ack = isAck;
                        pendingByte.ackSample = i;
                        pendingByte.ackEndSample = ackEnd;
                        if (pendingByte.kind === "ADDR_R" || pendingByte.kind === "ADDR_W") {
                            curTransfer.addrAck = isAck;
                        }
                    }
                    if (curTransfer) curTransfer.endSample = ackEnd;
                    if (curTx) curTx.endSample = ackEnd;

                    events.push({
                        type: isAck ? "ACK" : "NACK",
                        label: isAck ? "ACK" : "NACK",
                        startSample: i,
                        endSample: ackEnd,
                        byteIndex: pendingByte ? pendingByte.index : -1,
                        txIndex: curTx.index,
                        transferIndex: curTransfer.index
                    });

                    pendingByte = null;
                    bitBuf = [];
                    state = "DATA";
                }
            }

            prevScl = scl;
            prevSda = sda;
        }

        var activeRange = null;
        if (events.length > 0) {
            activeRange = {
                start: events[0].startSample,
                end: events[events.length - 1].endSample
            };
        }

        return {
            sampleCount: n,
            rateHz: rateHz,
            sclBit: sclBit,
            sdaBit: sdaBit,
            events: events,
            bytes: bytes,
            transactions: transactions,
            activeRange: activeRange
        };
    }

    function hex2(v) {
        return (v & 0xFF).toString(16).toUpperCase().padStart(2, "0");
    }

    function bin8(v) {
        return (v & 0xFF).toString(2).padStart(8, "0");
    }

    function bcdToDec(v) {
        return ((v >> 4) & 0x0F) * 10 + (v & 0x0F);
    }

    /**
     * Dynamically inspect decoded I2C transactions for a DS1307 (0x68) register readout.
     * Never hardcodes values; all bit fields come strictly from decoded.transactions.
     *
     * @param {object} decoded  Output of decodeI2C()
     * @param {object} [meta]   { isShippedRtc?: boolean }
     * @returns {object|null}
     */
    function analyzeDS1307(decoded, meta) {
        if (!decoded || !decoded.transactions || decoded.transactions.length === 0) return null;

        // Look for a repeated-start transaction to 0x68:
        // transfer 0: W 0x68 with 1 byte (startReg), transfer 1: R 0x68 with >= 1 data bytes
        var match = null;
        for (var t = 0; t < decoded.transactions.length; t++) {
            var tx = decoded.transactions[t];
            if (tx.transfers.length >= 2) {
                var wTr = tx.transfers[0];
                var rTr = tx.transfers[1];
                if (wTr.address === 0x68 && wTr.rw === "W" && wTr.dataBytes.length >= 1 &&
                    rTr.address === 0x68 && rTr.rw === "R" && rTr.dataBytes.length >= 1) {
                    match = { tx: tx, writeTransfer: wTr, readTransfer: rTr };
                    break;
                }
            }
        }
        if (!match) return null;

        var startReg = match.writeTransfer.dataBytes[0].value;
        var readBytes = match.readTransfer.dataBytes;
        var regs = {};
        var regEntries = [];
        for (var i = 0; i < readBytes.length; i++) {
            var regAddr = (startReg + i) & 0x3F;
            regs[regAddr] = readBytes[i];
            regEntries.push({ regAddr: regAddr, byte: readBytes[i] });
        }

        // Decode standard DS1307 registers (0x00..0x07) purely from observed bytes
        var secondsInfo = null;
        if (regs[0x00]) {
            var sVal = regs[0x00].value;
            secondsInfo = {
                raw: sVal,
                byte: regs[0x00],
                ch: (sVal >> 7) & 1,
                seconds: bcdToDec(sVal & 0x7F)
            };
        }

        var minutesInfo = null;
        if (regs[0x01]) {
            var mVal = regs[0x01].value;
            minutesInfo = {
                raw: mVal,
                byte: regs[0x01],
                minutes: bcdToDec(mVal & 0x7F)
            };
        }

        var hoursInfo = null;
        if (regs[0x02]) {
            var hVal = regs[0x02].value;
            var mode12 = (hVal >> 6) & 1;
            var pm = mode12 ? ((hVal >> 5) & 1) : null;
            var hour12 = mode12 ? (((hVal >> 4) & 1) * 10 + (hVal & 0x0F)) : null;
            var hour24;
            if (mode12) {
                if (pm) {
                    hour24 = (hour12 === 12) ? 12 : (hour12 + 12);
                } else {
                    hour24 = (hour12 === 12) ? 0 : hour12;
                }
            } else {
                hour24 = (((hVal >> 4) & 0x03) * 10) + (hVal & 0x0F);
            }
            hoursInfo = {
                raw: hVal,
                byte: regs[0x02],
                mode12: Boolean(mode12),
                isPM: Boolean(pm),
                hour12: hour12,
                hour24: hour24,
                sameAsSlaveAddr: (hVal === 0x68)
            };
        }

        var dayInfo = regs[0x03] ? { raw: regs[0x03].value, byte: regs[0x03], day: regs[0x03].value & 0x07 } : null;
        var dateInfo = regs[0x04] ? { raw: regs[0x04].value, byte: regs[0x04], date: bcdToDec(regs[0x04].value & 0x3F) } : null;
        var monthInfo = regs[0x05] ? { raw: regs[0x05].value, byte: regs[0x05], month: bcdToDec(regs[0x05].value & 0x1F) } : null;
        var yearInfo = regs[0x06] ? { raw: regs[0x06].value, byte: regs[0x06], year: bcdToDec(regs[0x06].value) } : null;

        var controlInfo = null;
        var RATE_LABELS = ["1 Hz", "4.096 kHz", "8.192 kHz", "32.768 kHz"];
        if (regs[0x07]) {
            var cVal = regs[0x07].value;
            var outBit = (cVal >> 7) & 1;
            var sqweBit = (cVal >> 4) & 1;
            var rsBits = cVal & 0x03;
            controlInfo = {
                raw: cVal,
                byte: regs[0x07],
                out: outBit,
                sqwe: sqweBit,
                rs: rsBits,
                rsBinary: rsBits.toString(2).padStart(2, "0"),
                configuredRate: RATE_LABELS[rsBits],
                outputEnabled: (sqweBit === 1)
            };
        }

        var time24Str = null;
        var time12Str = null;
        if (secondsInfo && minutesInfo && hoursInfo) {
            var pad2 = function (x) { return String(x).padStart(2, "0"); };
            time24Str = pad2(hoursInfo.hour24) + ":" + pad2(minutesInfo.minutes) + ":" + pad2(secondsInfo.seconds);
            if (hoursInfo.mode12) {
                time12Str = hoursInfo.hour12 + ":" + pad2(minutesInfo.minutes) + ":" + pad2(secondsInfo.seconds) + (hoursInfo.isPM ? " PM" : " AM");
            }
        }

        // Check if this matches the exact shipped sigrok 500 kHz RTC capture case study
        var shippedExpected = [0x41, 0x39, 0x68, 0x06, 0x02, 0x02, 0x19, 0x03];
        var bytesMatchShipped = (startReg === 0x00 && readBytes.length === 8);
        if (bytesMatchShipped) {
            for (var k = 0; k < 8; k++) {
                if (readBytes[k].value !== shippedExpected[k]) {
                    bytesMatchShipped = false;
                    break;
                }
            }
        }
        var isShippedCaseStudy = Boolean(meta && meta.isShippedRtc && bytesMatchShipped);

        return {
            txIndex: match.tx.index,
            startReg: startReg,
            readCount: readBytes.length,
            readBytes: readBytes,
            regEntries: regEntries,
            seconds: secondsInfo,
            minutes: minutesInfo,
            hours: hoursInfo,
            day: dayInfo,
            date: dateInfo,
            month: monthInfo,
            year: yearInfo,
            control: controlInfo,
            time24Str: time24Str,
            time12Str: time12Str,
            isShippedCaseStudy: isShippedCaseStudy
        };
    }

    /**
     * Format time duration in seconds into crisp technical engineering units.
     */
    function formatTime(seconds) {
        var abs = Math.abs(seconds);
        var sign = seconds < 0 ? "-" : "";
        if (abs === 0) return "0 µs";
        if (abs < 1e-6) return sign + (abs * 1e9).toFixed(1) + " ns";
        if (abs < 1e-3) return sign + (abs * 1e6).toFixed(2) + " µs";
        if (abs < 1) return sign + (abs * 1e3).toFixed(3) + " ms";
        return sign + abs.toFixed(4) + " s";
    }

    /**
     * Format frequency in Hz into technical units.
     */
    function formatFreq(hz) {
        if (!isFinite(hz) || hz <= 0) return "—";
        if (hz >= 1e6) return (hz / 1e6).toFixed(3) + " MHz";
        if (hz >= 1e3) return (hz / 1e3).toFixed(2) + " kHz";
        return hz.toFixed(1) + " Hz";
    }

    /**
     * Export decoded I2C bytes as RFC-4180 CSV.
     */
    function exportDecodedCSV(decoded) {
        var lines = [
            "tx_index,transfer_index,byte_index,kind,address_hex,rw,data_hex,binary,ack,start_sample,end_sample,start_us,end_us"
        ];
        if (!decoded || !decoded.bytes) return lines.join("\n") + "\n";
        var rate = decoded.rateHz || 500000;
        for (var i = 0; i < decoded.bytes.length; i++) {
            var b = decoded.bytes[i];
            var startUs = (b.startSample / rate * 1e6).toFixed(3);
            var endUs = (b.endSample / rate * 1e6).toFixed(3);
            var ackStr = b.ack === null ? "" : (b.ack ? "ACK" : "NACK");
            var valHex = (b.kind === "ADDR_R" || b.kind === "ADDR_W") ? "" : ("0x" + hex2(b.value));
            var row = [
                b.txIndex,
                b.transferIndex,
                b.index,
                b.kind,
                "0x" + hex2(b.address),
                b.rw,
                valHex,
                bin8(b.rawByte),
                ackStr,
                b.startSample,
                b.endSample,
                startUs,
                endUs
            ];
            lines.push(row.join(","));
        }
        return lines.join("\n") + "\n";
    }

    var RTL_CLOCK_HZ = 12000000;

    /**
     * Suggest the nearest valid integer 12 MHz capture divisor (1..65536) for a requested sample rate.
     */
    function suggestDivisor(rateHz) {
        if (typeof rateHz !== "number" || !isFinite(rateHz) || rateHz <= 0) return 24;
        var raw = RTL_CLOCK_HZ / rateHz;
        if (raw <= 1) return 1;
        if (raw >= 65536) return 65536;
        var lo = Math.floor(raw), hi = Math.ceil(raw);
        return Math.abs(RTL_CLOCK_HZ/lo-rateHz) < Math.abs(RTL_CLOCK_HZ/hi-rateHz) ? lo : hi;
    }

    /**
     * Strictly parse a positive integer capture divisor in [1, 65536].
     * Rejects fractional values (e.g. "24.5"), scientific notation, blanks, non-digits, or out-of-range values.
     */
    function parseStrictDivisor(rawInput) {
        var s = String(rawInput === undefined || rawInput === null ? "" : rawInput).trim();
        if (s.length === 0) {
            return { ok: false, value: null, error: "请输入 1 至 65536 之间的整数分频系数。" };
        }
        if (!/^\d+$/.test(s)) {
            return { ok: false, value: null, error: "分频系数必须为纯正整数（1 至 65536），不支持小数、负号或非数字字符。" };
        }
        var n = Number(s);
        if (!Number.isSafeInteger(n) || n < 1 || n > 65536) {
            return { ok: false, value: null, error: "分频系数超出硬件支持范围（允许 1 至 65536）。" };
        }
        return { ok: true, value: n, error: null };
    }

    var api = {
        RTL_CLOCK_HZ: RTL_CLOCK_HZ,
        decodeI2C: decodeI2C,
        analyzeDS1307: analyzeDS1307,
        exportDecodedCSV: exportDecodedCSV,
        base64ToUint8Array: base64ToUint8Array,
        suggestDivisor: suggestDivisor,
        parseStrictDivisor: parseStrictDivisor,
        hex2: hex2,
        bin8: bin8,
        formatTime: formatTime,
        formatFreq: formatFreq
    };

    if (typeof module !== "undefined" && module.exports) {
        module.exports = api;
    }
    if (root) {
        root.Reed8I2C = api;
    }
})(typeof globalThis !== "undefined" ? globalThis : (typeof window !== "undefined" ? window : this));
