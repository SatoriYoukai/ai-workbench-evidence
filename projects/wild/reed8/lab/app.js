/* Reed 8 Offline Interactive Logic Analyzer & I2C Inspector UI
 * Works directly via file:// without server, build step, or network.
 */
(function () {
    "use strict";

    var I2C = globalThis.Reed8I2C;
    if (!I2C) {
        console.error("Reed8I2C decoder not loaded.");
        return;
    }

    var RTL_CLOCK_HZ = I2C.RTL_CLOCK_HZ || 12000000;

    // -------------------------------------------------------------------------
    // Application State
    // -------------------------------------------------------------------------
    var state = {
        name: "examples/rtc.bin",
        sourceNote: "",
        verifiedReplay: false,
        isShippedRtc: false,
        rateHz: 500000, // requested / file sample rate
        sourceSamples: new Uint8Array(0),
        samples: new Uint8Array(0), // active displayed samples (source or rtl roundtrip)
        showingRtlData: false,
        decoded: null,
        ds1307: null,

        // Viewport in fractional sample coordinates [viewStart, viewEnd]
        viewStart: 0,
        viewEnd: 1000,

        // Cursors & selection
        cursorA: 10,
        cursorB: 552,
        activeCursorMode: "A", // "A" or "B"
        hoverSample: null,
        selectedByteIndex: -1,
        selectedTxIndex: 0,
        auxCompact: (typeof window !== "undefined" && window.innerWidth <= 640),

        // Canvas interaction
        isDragging: false,
        dragMoved: false,
        dragStartX: 0,
        dragStartViewStart: 0,
        dragStartViewEnd: 0,
        hitBoxes: [], // clickable protocol capsules on canvas

        // Optional WebAssembly RTL replay state
        rtlAvailable: false,
        rtlRunning: false,
        rtlRunSeq: 0,
        rtlResult: null
    };

    // -------------------------------------------------------------------------
    // DOM References (all existing IDs preserved)
    // -------------------------------------------------------------------------
    var el = {
        traceMeta: document.getElementById("trace-meta"),
        fileInput: document.getElementById("file-input"),
        btnImport: document.getElementById("btn-import"),
        rateSelect: document.getElementById("rate-select"),
        rateCustom: document.getElementById("rate-custom"),
        btnResetShipped: document.getElementById("btn-reset-shipped"),
        btnExportCsv: document.getElementById("btn-export-csv"),

        rtlPanel: document.getElementById("rtl-panel"),
        rtlSub: document.getElementById("rtl-sub"),
        rtlRateNote: document.getElementById("rtl-rate-note"),
        rtlDivisor: document.getElementById("rtl-divisor"),
        btnRtlRun: document.getElementById("btn-rtl-run"),
        btnRtlToggleView: document.getElementById("btn-rtl-toggle-view"),
        btnRtlJumpTrig: document.getElementById("btn-rtl-jump-trig"),
        rtlProgressWrap: document.getElementById("rtl-progress-wrap"),
        rtlProgressFill: document.getElementById("rtl-progress-fill"),
        rtlStageText: document.getElementById("rtl-stage-text"),
        rtlError: document.getElementById("rtl-error"),
        rtlResults: document.getElementById("rtl-results"),
        rtlResMatch: document.getElementById("rtl-res-match"),
        rtlResCycles: document.getElementById("rtl-res-cycles"),
        rtlResUart: document.getElementById("rtl-res-uart"),
        rtlResTrigger: document.getElementById("rtl-res-trigger"),
        rtlResId: document.getElementById("rtl-res-id"),

        scopeBay: document.getElementById("scope-bay"),
        canvasWrap: document.getElementById("canvas-wrap"),
        canvas: document.getElementById("wave-canvas"),
        readoutA: document.getElementById("readout-a"),
        readoutB: document.getElementById("readout-b"),
        readoutDelta: document.getElementById("readout-delta"),
        readoutHover: document.getElementById("readout-hover"),
        bitPills: document.getElementById("bit-pills"),
        viewRangeText: document.getElementById("view-range-text"),

        btnZoomIn: document.getElementById("btn-zoom-in"),
        btnZoomOut: document.getElementById("btn-zoom-out"),
        btnPanLeft: document.getElementById("btn-pan-left"),
        btnPanRight: document.getElementById("btn-pan-right"),
        btnFitActive: document.getElementById("btn-fit-active"),
        btnResetView: document.getElementById("btn-reset-view"),
        btnPrevTx: document.getElementById("btn-prev-tx"),
        btnNextTx: document.getElementById("btn-next-tx"),
        btnPrevByte: document.getElementById("btn-prev-byte"),
        btnNextByte: document.getElementById("btn-next-byte"),
        btnCursorA: document.getElementById("btn-cursor-a"),
        btnCursorB: document.getElementById("btn-cursor-b"),
        btnToggleAux: document.getElementById("btn-toggle-aux"),

        decodeSummary: document.getElementById("decode-summary"),
        txBar: document.getElementById("tx-bar"),
        byteDetail: document.getElementById("byte-detail"),
        byteDetailTitle: document.getElementById("byte-detail-title"),
        byteBitGrid: document.getElementById("byte-bit-grid"),
        btnZoomSelected: document.getElementById("btn-zoom-selected"),
        decodeTbody: document.getElementById("decode-tbody"),

        caseStudyCard: document.getElementById("case-study-card"),
        studyOctets: document.getElementById("study-octets"),
        studyCtrlBits: document.getElementById("study-ctrl-bits"),
        studyHourBits: document.getElementById("study-hour-bits"),
        btnInspectCtrl: document.getElementById("btn-inspect-ctrl"),
        btnInspectHour: document.getElementById("btn-inspect-hour"),

        ds1307LiveCard: document.getElementById("ds1307-live-card"),
        ds1307LiveTime: document.getElementById("ds1307-live-time"),
        ds1307RegTbody: document.getElementById("ds1307-reg-tbody"),
        emptyDecodeCard: document.getElementById("empty-decode-card")
    };

    var ctx = el.canvas.getContext("2d");
    var RULER_H = 28;
    var PROTO_H = 30;

    function getGutterWidth(canvasWidth) {
        return canvasWidth <= 520 ? 64 : 86;
    }

    function getDisplayRateHz() {
        if (state.showingRtlData && state.rtlResult && state.rtlResult.simRateHz > 0) {
            return state.rtlResult.simRateHz;
        }
        return state.rateHz;
    }

    function ratesDiffer(a, b) {
        return Math.abs(a - b) > Math.max(1e-6, Math.max(a, b) * 1e-6);
    }

    function syncAuxToggleButton() {
        el.btnToggleAux.classList.toggle("btn-active", state.auxCompact);
        el.btnToggleAux.textContent = state.auxCompact ? "D2–D7 展开" : "D2–D7 紧凑";
    }

    // -------------------------------------------------------------------------
    // Trace Loading & Decoding
    // -------------------------------------------------------------------------
    function resolveInitialTrace() {
        var src = globalThis.REED8_TRACE_DATA || globalThis.REED8_EMBEDDED_TRACE;
        if (!src) {
            return {
                name: "空波形",
                rateHz: 500000,
                bytes: new Uint8Array(0),
                isShippedRtc: false,
                verifiedReplay: false,
                sourceNote: "未找到嵌入式样本，请导入本地 .bin 文件"
            };
        }
        var bytes;
        if (src.bytes instanceof Uint8Array) {
            bytes = new Uint8Array(src.bytes);
        } else if (Array.isArray(src.bytes)) {
            bytes = new Uint8Array(src.bytes);
        } else if (typeof src.bytesBase64 === "string") {
            bytes = I2C.base64ToUint8Array(src.bytesBase64);
        } else {
            bytes = new Uint8Array(0);
        }
        return {
            name: src.name || "embedded.bin",
            rateHz: (typeof src.rateHz === "number" && src.rateHz > 0) ? src.rateHz : 500000,
            bytes: bytes,
            isShippedRtc: Boolean(src.isShippedRtc),
            verifiedReplay: Boolean(src.verifiedReplay),
            sourceNote: src.sourceNote || ""
        };
    }

    function decodeEdges() {
        const incoming=state.incoming, k=incoming.kind;
        const list=document.getElementById("event-list");
        list.replaceChildren();
        const result={events:[],transactions:[],bytes:[],activeRange:null};
        const title=document.getElementById("event-title");
        const notes=document.getElementById("event-notes");
        title.textContent=k==="lcd"?"液晶写入 · 4 位接口":"SPI · ADXL345";
        let view;
        try { view=incoming.decode(k,state.samples); }
        catch(e){notes.textContent="当前回读无法解码。"+e.message;return result;}
        title.textContent+="   "+view.result;
        notes.textContent=(k==="lcd"?"跳过前四次初始化锁存。点击指令或数据，A、B 分别定位高低半字节。":
            "读取命令和返回数据使用不同的线。点击字节，A、B 分别定位首末采样沿。")+
            (incoming.fullSegment?"以下数字为回读点号。":"# 后为快速回读点号，括号内为源片段点号。");
        function entry(a,b,tag,short,value,write){
            const btn=document.createElement("button");
            btn.type="button";
            btn.className="btn mono";
            btn.setAttribute("aria-pressed","false");
            btn.textContent=tag+"   #"+a+" – "+b+
                (incoming.fullSegment?"":" ("+incoming.sourceIndices[a]+" – "+incoming.sourceIndices[b]+")");
            btn.onclick=()=>{
                for(const other of list.children)other.setAttribute("aria-pressed",String(other===btn));
                state.cursorA=a; state.cursorB=b;
                focusRange(a,b,0.35);
                el.scopeBay.scrollIntoView({block:"nearest"});
            };
            list.append(btn);
            result.events.push({startSample:a,endSample:b+1,label:short,shortLabel:short,
                                value,type:write?"DATA_W":"DATA_R"});
        }
        if(k==="lcd"){
            const all=view.writes.concat(view.commands).sort((a,b)=>a.hi.i-b.hi.i);
            for(const w of all){
                const data=Boolean(w.hi.rs);
                const print=data && w.code>=32 && w.code<=126?" · "+String.fromCharCode(w.code):"";
                const code="0x"+I2C.hex2(w.code);
                entry(w.hi.i,w.lo.i,(data?"数据 ":"指令 ")+code+print,code+print,w.code,true);
            }
        } else {
            view.frames.forEach((f,i)=>{
                for(let j=0;j<7;j++){
                    const v=j===0?f.mosi[0]:f.miso[j],code="0x"+I2C.hex2(v);
                    const label=["MOSI","X lo","X hi","Y lo","Y hi","Z lo","Z hi"][j];
                    entry(f.edges[j*8],f.edges[j*8+7],"帧 "+(i+1)+" · "+label+" "+code,code,v,j===0);
                }
            });
        }
        result.activeRange={start:Math.max(0,view.low),end:Math.min(view.high,state.samples.length-1)};
        return result;
    }

    let imported=null;
    function saveRaw(data,tag) {
        const a=document.createElement("a");
        const url=URL.createObjectURL(new Blob([data],{type:"application/octet-stream"}));
        a.href=url;
        a.download="reed8-"+tag+".bin";
        document.body.append(a);
        a.click();
        a.remove();
        setTimeout(()=>URL.revokeObjectURL(url),10000);
    }
    const note=document.getElementById("trace-note");
    const restore=document.getElementById("btn-restore-import");
    const saveUart=document.getElementById("btn-save-uart");

    function canSwitch(){
        if(!state.rtlRunning)return true;
        note.textContent="波形台还在运行。请等回放完成后再点一次载入。";
        return false;
    }

    globalThis.Reed8Lab=Object.freeze({
        openOriginal(){
            if(!canSwitch())return false;
            loadTrace(resolveInitialTrace());
            return true;
        },
        openReplay(data,report,decode){
            if(!canSwitch())return false;
            const {kind,sourceIndices,fullSegment,modified,divisor}=report;
            const title={rtc:"时钟",lcd:"液晶",spi:"加速度计"}[kind];
            const name=title+(modified?" · 已修改":"")+(fullSegment?" · 完整":" · 快速");
            loadTrace({name,bytes:Uint8Array.from(data),rateHz:RTL_CLOCK_HZ/divisor,verifiedReplay:true,
                incoming:{kind,decode,sourceIndices,fullSegment,divisor},isShippedRtc:false});
            return true;
        }
    });

    function loadTrace(traceObj) {
        state.rtlRunSeq++;
        state.incoming=traceObj.incoming || null;
        state.edgeMode=!!state.incoming && state.incoming.kind!=="rtc";
        state.custom=traceObj===imported;
        restore.hidden=!imported || state.custom;
        note.textContent=state.custom?
            "原始 .bin 不含采样率。请按录制条件设置时间标尺，初次打开默认为 500 kHz。解码器按 D0=SCL、D1=SDA 尝试识别 I²C。":
            state.incoming ? "信号实验的本次串口回读由 12 MHz ÷ "+state.incoming.divisor+" 采样产生。上方时间标尺可调整。"+(state.edgeMode?
            "仿真间隔不能用于推断原始总线速度。点击下方解码结果可定位到波形。":"可直接核对小时与控制寄存器。"):
            "可拖入自己的 .bin，每个字节代表八根信号线的一次采样。文件不含采样率，请在导入后设置时间标尺。";
        state.name = traceObj.name || "custom.bin";
        state.rateHz = (traceObj.rateHz && traceObj.rateHz > 0) ? traceObj.rateHz : state.rateHz;
        state.isShippedRtc = Boolean(traceObj.isShippedRtc);
        state.verifiedReplay = Boolean(traceObj.verifiedReplay);
        state.sourceNote = traceObj.sourceNote || "";
        state.sourceSamples = traceObj.bytes instanceof Uint8Array ? traceObj.bytes : new Uint8Array(traceObj.bytes || []);
        state.samples = state.sourceSamples;
        state.showingRtlData = false;
        state.selectedByteIndex = -1;
        state.selectedTxIndex = 0;

        clearRtlResultUI(false);
        syncRateControls(state.rateHz);
        // Auto-suggest nearest 12 MHz / divisor (24 for 500 kHz shipped sample & reset)
        el.rtlDivisor.value = String(I2C.suggestDivisor(state.rateHz));
        updateRtlRateNote();

        recomputeDecode(true);
    }

    function recomputeDecode(resetView) {
        var activeRate = getDisplayRateHz();
        const other=state.edgeMode;
        state.decoded=other?decodeEdges():I2C.decodeI2C(state.samples,{rateHz:activeRate,sclBit:0,sdaBit:1});
        state.ds1307=other?null:I2C.analyzeDS1307(state.decoded,{isShippedRtc:state.isShippedRtc});
        document.getElementById("event-deck").hidden=!other;
        document.getElementById("i2c-deck").hidden=other;
        el.btnPrevTx.parentElement.hidden=other;
        el.btnFitActive.textContent=other?"聚焦示例字节":"聚焦 I²C";
        el.btnFitActive.title=other?"放大到信号实验所示的字节":"缩放到 I²C 活动区间";
        el.btnToggleAux.hidden=other;
        el.btnExportCsv.hidden=other;
        el.btnExportCsv.disabled=state.decoded.bytes.length===0;
        el.btnExportCsv.title=state.decoded.bytes.length?"保存解码后的 I²C 字节与位置":"未解出 I²C 字节，可保存八线原始波形";

        var n = state.samples.length;
        if (resetView) {
            if (state.decoded.activeRange && n > 0) {
                var pad = Math.max(12, Math.round((state.decoded.activeRange.end - state.decoded.activeRange.start) * 0.06));
                state.viewStart = Math.max(0, state.decoded.activeRange.start - pad);
                state.viewEnd = Math.min(n, state.decoded.activeRange.end + pad);
                state.cursorA = state.decoded.activeRange.start;
                state.cursorB = state.decoded.activeRange.end;
            } else {
                state.viewStart = 0;
                state.viewEnd = Math.max(1, n);
                state.cursorA = 0;
                state.cursorB = Math.max(0, n - 1);
            }
        } else {
            clampView();
            state.cursorA = clampSample(state.cursorA);
            state.cursorB = clampSample(state.cursorB);
        }

        if (state.selectedByteIndex >= state.decoded.bytes.length) {
            state.selectedByteIndex = -1;
        }

        updateHeaderMeta();
        if(!other){
            renderDecodeTable();
            renderSelectedByteDetail();
            renderDS1307Panels();
        }
        updateReadouts();
        drawWave();
    }

    function syncRateControls(rateHz) {
        var found = false;
        for (var i = 0; i < el.rateSelect.options.length; i++) {
            if (Number(el.rateSelect.options[i].value) === rateHz) {
                el.rateSelect.selectedIndex = i;
                found = true;
                break;
            }
        }
        if (found) {
            el.rateCustom.hidden = true;
        } else {
            el.rateSelect.value = "custom";
            el.rateCustom.hidden = false;
            el.rateCustom.value = String(rateHz);
        }
    }

    function updateHeaderMeta() {
        var n = state.samples.length;
        var activeRate = getDisplayRateHz();
        var dur = n / activeRate;
        var tag;
        var rateText = I2C.formatFreq(activeRate);

        if (state.showingRtlData && state.rtlResult) {
            tag = "RTL 仿真回放输出";
            if (ratesDiffer(state.rateHz, state.rtlResult.simRateHz)) {
                rateText = "仿真 " + I2C.formatFreq(state.rtlResult.simRateHz) +
                    "（12 MHz ÷ " + state.rtlResult.divisor + "，设定标尺 " + I2C.formatFreq(state.rateHz) + "）";
            } else {
                rateText = "仿真 " + I2C.formatFreq(state.rtlResult.simRateHz) + "（12 MHz ÷ " + state.rtlResult.divisor + "）";
            }
        } else if (state.verifiedReplay) {
            tag = state.incoming?"信号实验 · 仿真回读":"已替换串口回放样本";
        } else if (state.isShippedRtc) {
            tag = "内置上游样本";
        } else {
            tag = "本地导入样本";
        }

        el.traceMeta.textContent =
            state.name + " · " + tag + " · " +
            n.toLocaleString("zh-CN") + " 采样 · " +
            rateText + " · 总时长 " + I2C.formatTime(dur);
    }

    function updateRtlRateNote() {
        if (!el.rtlRateNote) return;
        var parsed = I2C.parseStrictDivisor(el.rtlDivisor.value);
        if (!parsed.ok) {
            el.rtlRateNote.className = "rtl-rate-note mono mismatch";
            el.rtlRateNote.textContent = "分频输入无效：" + parsed.error;
            return;
        }
        var d = parsed.value;
        var simRate = RTL_CLOCK_HZ / d;
        var suggested = I2C.suggestDivisor(state.rateHz);
        if (ratesDiffer(state.rateHz, simRate)) {
            el.rtlRateNote.className = "rtl-rate-note mono mismatch";
            el.rtlRateNote.textContent =
                "设定标尺 " + I2C.formatFreq(state.rateHz) +
                " ≠ 仿真采样率 " + I2C.formatFreq(simRate) +
                "（12 MHz ÷ " + d + "；最接近建议分频：" + suggested + "）";
        } else {
            el.rtlRateNote.className = "rtl-rate-note mono";
            el.rtlRateNote.textContent =
                "仿真采样率为 12 MHz ÷ " + d + " = " + I2C.formatFreq(simRate) + "（与当前设定标尺一致）";
        }
    }

    // -------------------------------------------------------------------------
    // Viewport Math & Helpers
    // -------------------------------------------------------------------------
    function clampSample(idx) {
        var n = state.samples.length;
        if (n <= 0) return 0;
        return Math.max(0, Math.min(n - 1, Math.round(idx)));
    }

    function clampView() {
        var n = Math.max(1, state.samples.length);
        var minSpan = Math.min(n, 8);
        var span = state.viewEnd - state.viewStart;
        if (span < minSpan) span = minSpan;
        if (span > n) span = n;
        if (state.viewStart < 0) {
            state.viewStart = 0;
            state.viewEnd = span;
        }
        if (state.viewEnd > n) {
            state.viewEnd = n;
            state.viewStart = Math.max(0, n - span);
        }
    }

    function zoomAround(factor, anchorSample) {
        var n = Math.max(1, state.samples.length);
        var oldSpan = state.viewEnd - state.viewStart;
        var newSpan = Math.max(Math.min(n, 8), Math.min(n, oldSpan * factor));
        var ratio = (oldSpan > 0) ? ((anchorSample - state.viewStart) / oldSpan) : 0.5;
        ratio = Math.max(0, Math.min(1, ratio));
        state.viewStart = anchorSample - ratio * newSpan;
        state.viewEnd = state.viewStart + newSpan;
        clampView();
        updateReadouts();
        drawWave();
    }

    function panByFraction(frac) {
        var span = state.viewEnd - state.viewStart;
        var delta = span * frac;
        state.viewStart += delta;
        state.viewEnd += delta;
        clampView();
        updateReadouts();
        drawWave();
    }

    function focusRange(startS, endS, padRatio) {
        var n = Math.max(1, state.samples.length);
        var span = Math.max(8, endS - startS);
        var pad = Math.max(4, span * (padRatio !== undefined ? padRatio : 0.25));
        state.viewStart = Math.max(0, startS - pad);
        state.viewEnd = Math.min(n, endS + pad);
        clampView();
        updateReadouts();
        drawWave();
    }

    function selectByte(byteIdx, shouldZoom, includeStopAfter) {
        if (!state.decoded || byteIdx < 0 || byteIdx >= state.decoded.bytes.length) return;
        state.selectedByteIndex = byteIdx;
        var b = state.decoded.bytes[byteIdx];
        state.selectedTxIndex = b.txIndex;
        state.cursorA = b.startSample;
        state.cursorB = (b.ackEndSample !== null) ? b.ackEndSample : b.endSample;

        if (shouldZoom) {
            var zEnd = (b.ackEndSample !== null) ? b.ackEndSample : b.endSample;
            if (includeStopAfter) {
                var tx = state.decoded.transactions[b.txIndex];
                if (tx && tx.complete && tx.endSample > zEnd && (tx.endSample - zEnd) <= 30) {
                    zEnd = tx.endSample + 4;
                }
            }
            focusRange(b.startSample, zEnd, 0.22);
        }

        highlightTableRow(byteIdx);
        renderSelectedByteDetail();
        updateReadouts();
        drawWave();
    }

    function selectTransaction(txIdx) {
        if (!state.decoded || state.decoded.transactions.length === 0) return;
        var len = state.decoded.transactions.length;
        txIdx = ((txIdx % len) + len) % len;
        state.selectedTxIndex = txIdx;
        var tx = state.decoded.transactions[txIdx];
        state.cursorA = tx.startSample;
        state.cursorB = tx.endSample;
        focusRange(tx.startSample, tx.endSample, 0.08);
    }

    // -------------------------------------------------------------------------
    // High-DPI Waveform Canvas Renderer
    // -------------------------------------------------------------------------
    function resizeCanvas() {
        var rect = el.canvas.getBoundingClientRect();
        var dpr = Math.max(1, Math.min(3, window.devicePixelRatio || 1));
        var w = Math.max(280, Math.round(rect.width));
        var h = Math.max(260, Math.round(rect.height));
        if (el.canvas.width !== Math.round(w * dpr) || el.canvas.height !== Math.round(h * dpr)) {
            el.canvas.width = Math.round(w * dpr);
            el.canvas.height = Math.round(h * dpr);
        }
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        return { w: w, h: h };
    }

    function sampleToX(sampleIdx, plotX, plotW) {
        var span = state.viewEnd - state.viewStart;
        if (span <= 0) return plotX;
        return plotX + ((sampleIdx - state.viewStart) / span) * plotW;
    }

    function xToSample(px, plotX, plotW) {
        var span = state.viewEnd - state.viewStart;
        return state.viewStart + ((px - plotX) / Math.max(1, plotW)) * span;
    }

    function computeRowLayout(totalH, isNarrow) {
        var topY = RULER_H + PROTO_H;
        var avail = Math.max(160, totalH - topY - 6);
        var rows = [];
        // Keep D0/D1 clearly readable and never compressed on 390x844 mobile or desktop
        var d01Weight = state.auxCompact ? 2.6 : 1.75;
        var auxWeight = state.auxCompact ? 0.52 : 0.78;
        if(state.edgeMode)d01Weight=auxWeight=1;
        var sumW = 2 * d01Weight + 6 * auxWeight;
        var y = topY;
        var names=state.edgeMode?(state.incoming.kind==="lcd"?
            ["D0","D1 RS","D2 R/W","D3 E","D4","D5","D6","D7"]:
            ["D0 CLK","D1 MOSI","D2 MISO","D3 CS#","D4","D5","D6","D7"]):
            ["D0 SCL","D1 SDA","D2","D3","D4","D5","D6","D7"];
        for (var ch = 0; ch < 8; ch++) {
            var h = avail * ((ch < 2 ? d01Weight : auxWeight) / sumW);
            rows.push({
                ch: ch,
                label: names[ch],
                y: y,
                h: h,
                color: state.edgeMode?["#f5b83d","#38d9f5","#85d9a4","#cbaffc","#f7aab8","#86e6e1","#ffd699","#abbdff"][ch]:
                    ch === 0 ? "#f5b83d" : (ch === 1 ? "#38d9f5" : "#637994")
            });
            y += h;
        }
        return rows;
    }

    function chooseNiceStep(spanSeconds, targetTicks) {
        var raw = spanSeconds / Math.max(2, targetTicks);
        var pow10 = Math.pow(10, Math.floor(Math.log10(raw)));
        var mults = [1, 2, 2.5, 5, 10];
        for (var i = 0; i < mults.length; i++) {
            if (mults[i] * pow10 >= raw) return mults[i] * pow10;
        }
        return 10 * pow10;
    }

    function drawWave() {
        var dims = resizeCanvas();
        var W = dims.w;
        var H = dims.h;
        var gutterW = getGutterWidth(W);
        var isNarrow = W <= 520;
        var plotX = gutterW;
        var plotW = Math.max(60, W - gutterW - 8);
        var n = state.samples.length;
        var activeRate = getDisplayRateHz();
        state.hitBoxes = [];

        // Background
        ctx.fillStyle = "#0b0f16";
        ctx.fillRect(0, 0, W, H);

        // Gutter background
        ctx.fillStyle = "#111722";
        ctx.fillRect(0, 0, gutterW, H);

        // Ruler & Protocol lane headers
        ctx.fillStyle = "#141c29";
        ctx.fillRect(plotX, 0, plotW + 8, RULER_H);
        ctx.fillStyle = "#0f1520";
        ctx.fillRect(plotX, RULER_H, plotW + 8, PROTO_H);

        var rows = computeRowLayout(H, isNarrow);

        // Subtle alternating row bands
        for (var r = 0; r < rows.length; r++) {
            if (r < 2) {
                ctx.fillStyle = r === 0 ? "#0f1520" : "#0c111a";
            } else {
                ctx.fillStyle = (r % 2 === 0) ? "#0b0f16" : "#0d121a";
            }
            ctx.fillRect(plotX, rows[r].y, plotW + 8, rows[r].h);
        }

        // Time grid & Ruler ticks (using active display rate!)
        var viewSpan = state.viewEnd - state.viewStart;
        if (n > 0 && viewSpan > 0) {
            var spanSec = viewSpan / activeRate;
            var targetTicks = Math.max(3, Math.floor(plotW / (isNarrow ? 88 : 112)));
            var stepSec = chooseNiceStep(spanSec, targetTicks);
            var startSec = state.viewStart / activeRate;
            var firstTick = Math.ceil(startSec / stepSec) * stepSec;

            ctx.font = (isNarrow ? "10.5px " : "11px ") + "JetBrains Mono, SF Mono, Consolas, monospace";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";

            for (var tSec = firstTick; tSec <= (state.viewEnd / activeRate) + stepSec * 0.001; tSec += stepSec) {
                var smp = tSec * activeRate;
                var x = Math.round(sampleToX(smp, plotX, plotW)) + 0.5;
                if (x < plotX || x > plotX + plotW) continue;

                ctx.strokeStyle = "#1a2333";
                ctx.lineWidth = 1;
                ctx.beginPath();
                ctx.moveTo(x, RULER_H);
                ctx.lineTo(x, H);
                ctx.stroke();

                ctx.strokeStyle = "#485a77";
                ctx.beginPath();
                ctx.moveTo(x, RULER_H - 6);
                ctx.lineTo(x, RULER_H);
                ctx.stroke();

                ctx.fillStyle = "#a8b7cc";
                ctx.fillText(I2C.formatTime(tSec), x, 11);
            }
        }

        // Highlight selected decoded byte interval across the entire scope height
        if (state.decoded && state.selectedByteIndex >= 0 && state.selectedByteIndex < state.decoded.bytes.length) {
            var sb = state.decoded.bytes[state.selectedByteIndex];
            var hx0 = Math.max(plotX, sampleToX(sb.startSample, plotX, plotW));
            var hx1 = Math.min(plotX + plotW, sampleToX(sb.endSample, plotX, plotW));
            if (hx1 > hx0) {
                ctx.fillStyle = "rgba(245, 184, 61, 0.14)";
                ctx.fillRect(hx0, RULER_H, hx1 - hx0, H - RULER_H);
            }
            if (sb.ackSample !== null && sb.ackEndSample !== null) {
                var ax0 = Math.max(plotX, sampleToX(sb.ackSample, plotX, plotW));
                var ax1 = Math.min(plotX + plotW, sampleToX(sb.ackEndSample, plotX, plotW));
                if (ax1 > ax0) {
                    ctx.fillStyle = sb.ack ? "rgba(52, 211, 153, 0.15)" : "rgba(251, 113, 133, 0.24)";
                    ctx.fillRect(ax0, RULER_H, ax1 - ax0, H - RULER_H);
                }
            }
        }

        // Draw RTL trigger marker if present
        if (state.rtlResult && typeof state.rtlResult.trigger === "number") {
            var txX = sampleToX(state.rtlResult.trigger, plotX, plotW);
            if (txX >= plotX && txX <= plotX + plotW) {
                ctx.save();
                ctx.strokeStyle = "rgba(56, 189, 248, 0.75)";
                ctx.setLineDash([2, 3]);
                ctx.beginPath();
                ctx.moveTo(Math.round(txX) + 0.5, RULER_H);
                ctx.lineTo(Math.round(txX) + 0.5, H);
                ctx.stroke();
                ctx.restore();
            }
        }

        // Draw I2C protocol capsules in PROTO lane
        if (state.decoded && state.decoded.events.length > 0) {
            ctx.save();
            ctx.beginPath();
            ctx.rect(plotX, RULER_H, plotW, PROTO_H);
            ctx.clip();

            var evs = state.decoded.events;
            var cy = RULER_H + 4;
            var chH = PROTO_H - 8;
            ctx.font = "600 11px JetBrains Mono, SF Mono, Consolas, monospace";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";

            for (var e = 0; e < evs.length; e++) {
                var ev = evs[e];
                var ex0 = sampleToX(ev.startSample, plotX, plotW);
                var ex1 = sampleToX(ev.endSample, plotX, plotW);
                if (ex1 < plotX - 20 || ex0 > plotX + plotW + 20) continue;

                var isSel = (ev.byteIndex !== undefined && ev.byteIndex >= 0 && ev.byteIndex === state.selectedByteIndex);

                if (ev.type === "START" || ev.type === "START_REPEAT" || ev.type === "STOP") {
                    var isStop = (ev.type === "STOP");
                    var col = isStop ? "#fb7185" : "#34d399";
                    var mx = Math.round(ex0) + 0.5;
                    ctx.strokeStyle = col;
                    ctx.lineWidth = 1.5;
                    ctx.beginPath();
                    ctx.moveTo(mx, RULER_H + 2);
                    ctx.lineTo(mx, RULER_H + PROTO_H - 2);
                    ctx.stroke();

                    var bw = ev.type === "START_REPEAT" ? 18 : 14;
                    ctx.fillStyle = isStop ? "#3b1520" : "#113327";
                    ctx.strokeStyle = col;
                    ctx.lineWidth = 1;
                    ctx.fillRect(mx - bw / 2, cy, bw, chH);
                    ctx.strokeRect(mx - bw / 2, cy, bw, chH);
                    ctx.fillStyle = col;
                    ctx.fillText(ev.label, mx, cy + chH / 2 + 0.5);
                } else {
                    var w = Math.max(4, ex1 - ex0);
                    var fill = "#1c2436", stroke = "#4b5e80", txt = "#e7eef8";
                    if (ev.type === "ADDR_W" || ev.type === "ADDR_R") {
                        fill = isSel ? "#25406b" : "#142742";
                        stroke = isSel ? "#f5b83d" : "#60a5fa";
                        txt = "#bfdbfe";
                    } else if (ev.type === "DATA_W" || ev.type === "DATA_R") {
                        fill = isSel ? "#3b2f16" : "#1e1b33";
                        stroke = isSel ? "#f5b83d" : "#8b7cd6";
                        txt = isSel ? "#fde68a" : "#ddd6fe";
                    } else if (ev.type === "ACK") {
                        fill = "#112e24";
                        stroke = "#34d399";
                        txt = "#6ee7b7";
                    } else if (ev.type === "NACK") {
                        fill = "#3a141f";
                        stroke = "#fb7185";
                        txt = "#fda4af";
                    }

                    ctx.fillStyle = fill;
                    ctx.strokeStyle = stroke;
                    ctx.lineWidth = isSel ? 1.8 : 1;
                    ctx.fillRect(ex0 + 0.5, cy + 0.5, Math.max(2, w - 1), chH - 1);
                    ctx.strokeRect(ex0 + 0.5, cy + 0.5, Math.max(2, w - 1), chH - 1);

                    if (ev.byteIndex !== undefined && ev.byteIndex >= 0) {
                        state.hitBoxes.push({
                            x0: ex0, x1: ex0 + w, y0: RULER_H, y1: RULER_H + PROTO_H,
                            byteIndex: ev.byteIndex
                        });
                    }

                    var label = ev.shortLabel || ev.label;
                    if (w >= 46) {
                        ctx.fillStyle = txt;
                        ctx.fillText(label, ex0 + w / 2, cy + chH / 2 + 0.5);
                    } else if (w >= 22 && (ev.type === "DATA_W" || ev.type === "DATA_R")) {
                        ctx.fillStyle = txt;
                        ctx.fillText(I2C.hex2(ev.value), ex0 + w / 2, cy + chH / 2 + 0.5);
                    } else if (w >= 11 && (ev.type === "ACK" || ev.type === "NACK")) {
                        ctx.fillStyle = txt;
                        ctx.fillText(ev.type === "ACK" ? "A" : "N", ex0 + w / 2, cy + chH / 2 + 0.5);
                    }
                }
            }
            ctx.restore();
        }

        // Draw all 8 digital waveforms
        if (n > 0 && viewSpan > 0) {
            ctx.save();
            ctx.beginPath();
            ctx.rect(plotX, RULER_H + PROTO_H, plotW, H - RULER_H - PROTO_H);
            ctx.clip();

            var sStart = Math.max(0, Math.floor(state.viewStart));
            var sEnd = Math.min(n - 1, Math.ceil(state.viewEnd));
            var samplesPerPx = viewSpan / plotW;

            for (var ch = 0; ch < 8; ch++) {
                var row = rows[ch];
                var mask = 1 << ch;
                var padY = ch < 2
                    ? Math.max(6, Math.round(row.h * 0.16))
                    : Math.max(3, Math.round(row.h * 0.22));
                var yHi = Math.round(row.y + padY) + 0.5;
                var yLo = Math.round(row.y + row.h - padY) + 0.5;

                ctx.strokeStyle = "#192130";
                ctx.lineWidth = 1;
                ctx.beginPath();
                ctx.moveTo(plotX, Math.round(row.y) + 0.5);
                ctx.lineTo(plotX + plotW, Math.round(row.y) + 0.5);
                ctx.stroke();

                ctx.strokeStyle = row.color;
                ctx.lineWidth = ch < 2 ? 2.0 : 1.25;
                ctx.beginPath();

                if (samplesPerPx <= 1.5) {
                    var prevBit = (state.samples[sStart] & mask) ? 1 : 0;
                    var x0 = sampleToX(sStart, plotX, plotW);
                    ctx.moveTo(x0, prevBit ? yHi : yLo);
                    for (var s = sStart + 1; s <= sEnd; s++) {
                        var curBit = (state.samples[s] & mask) ? 1 : 0;
                        var sx = sampleToX(s, plotX, plotW);
                        if (curBit !== prevBit) {
                            ctx.lineTo(sx, prevBit ? yHi : yLo);
                            ctx.lineTo(sx, curBit ? yHi : yLo);
                            prevBit = curBit;
                        }
                    }
                    ctx.lineTo(sampleToX(Math.min(n, sEnd + 1), plotX, plotW), prevBit ? yHi : yLo);
                    ctx.stroke();
                } else {
                    var firstPx = true;
                    var prevY = yHi;
                    for (var px = 0; px < plotW; px++) {
                        var a = Math.max(0, Math.floor(state.viewStart + px * samplesPerPx));
                        var b = Math.min(n - 1, Math.floor(state.viewStart + (px + 1) * samplesPerPx));
                        if (a >= n) break;
                        var has0 = false, has1 = false;
                        for (var k = a; k <= b; k++) {
                            if (state.samples[k] & mask) has1 = true; else has0 = true;
                            if (has0 && has1) break;
                        }
                        var drawX = plotX + px + 0.5;
                        if (has0 && has1) {
                            if (!firstPx) ctx.lineTo(drawX, prevY);
                            ctx.moveTo(drawX, yHi);
                            ctx.lineTo(drawX, yLo);
                            prevY = (state.samples[b] & mask) ? yHi : yLo;
                            ctx.moveTo(drawX, prevY);
                            firstPx = false;
                        } else {
                            var yy = has1 ? yHi : yLo;
                            if (firstPx) {
                                ctx.moveTo(drawX, yy);
                                firstPx = false;
                            } else {
                                if (yy !== prevY) ctx.lineTo(drawX, prevY);
                                ctx.lineTo(drawX, yy);
                            }
                            prevY = yy;
                        }
                    }
                    ctx.stroke();
                }
            }

            // When zoomed in enough, draw sampled bit values on D1 SDA at SCL rising edges
            if (samplesPerPx < 0.45 && state.decoded && state.decoded.bytes.length > 0) {
                var sdaRow = rows[1];
                var sclRow = rows[0];
                ctx.font = "700 10.5px JetBrains Mono, SF Mono, Consolas, monospace";
                ctx.textAlign = "center";
                ctx.textBaseline = "middle";
                for (var bi = 0; bi < state.decoded.bytes.length; bi++) {
                    var byt = state.decoded.bytes[bi];
                    if (byt.endSample < sStart - 10 || byt.startSample > sEnd + 10) continue;
                    for (var bk = 0; bk < byt.bits.length; bk++) {
                        var bt = byt.bits[bk];
                        var bx = sampleToX(bt.startSample, plotX, plotW);
                        if (bx < plotX || bx > plotX + plotW) continue;
                        ctx.fillStyle = "#f5b83d";
                        ctx.beginPath();
                        ctx.arc(bx, sclRow.y + sclRow.h / 2, 2.5, 0, Math.PI * 2);
                        ctx.fill();
                        ctx.fillStyle = bt.value ? "#38d9f5" : "#a8b7cc";
                        ctx.fillText(String(bt.value), bx, sdaRow.y + sdaRow.h / 2);
                    }
                    if (byt.ackSample !== null) {
                        var ax = sampleToX(byt.ackSample, plotX, plotW);
                        if (ax >= plotX && ax <= plotX + plotW) {
                            ctx.fillStyle = byt.ack ? "#34d399" : "#fb7185";
                            ctx.fillText(byt.ack ? "A" : "N", ax, sdaRow.y + sdaRow.h / 2);
                        }
                    }
                }
            }
            ctx.restore();
        }

        // Draw Cursors A and B
        drawCursorLine(state.cursorA, "#fbbf24", "A", plotX, plotW, H);
        drawCursorLine(state.cursorB, "#f472b6", "B", plotX, plotW, H);

        // Hover guide
        if (state.hoverSample !== null && n > 0) {
            var hvX = Math.round(sampleToX(state.hoverSample, plotX, plotW)) + 0.5;
            if (hvX >= plotX && hvX <= plotX + plotW) {
                ctx.save();
                ctx.strokeStyle = "rgba(231, 238, 248, 0.25)";
                ctx.lineWidth = 1;
                ctx.beginPath();
                ctx.moveTo(hvX, RULER_H);
                ctx.lineTo(hvX, H);
                ctx.stroke();
                ctx.restore();
            }
        }

        // Gutter labels & borders
        ctx.strokeStyle = "#263348";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(gutterW - 0.5, 0);
        ctx.lineTo(gutterW - 0.5, H);
        ctx.moveTo(0, RULER_H - 0.5);
        ctx.lineTo(W, RULER_H - 0.5);
        ctx.moveTo(0, RULER_H + PROTO_H - 0.5);
        ctx.lineTo(W, RULER_H + PROTO_H - 0.5);
        ctx.stroke();

        ctx.font = (isNarrow ? "600 10.5px " : "600 11px ") + "JetBrains Mono, SF Mono, Consolas, monospace";
        ctx.textAlign = "right";
        ctx.textBaseline = "middle";
        ctx.fillStyle = "#8a9bb5";
        ctx.fillText(isNarrow ? "标尺" : "时间标尺", gutterW - 8, RULER_H / 2);
        ctx.fillStyle = "#a5b4fc";
        ctx.fillText(state.edgeMode?state.incoming.kind.toUpperCase():(isNarrow ? "I²C" : "I²C 解码"), gutterW - 8, RULER_H + PROTO_H / 2);

        for (var c = 0; c < rows.length; c++) {
            ctx.fillStyle = rows[c].color;
            ctx.font = (c < 2 ? (isNarrow ? "600 11.5px " : "600 12px ") : "500 11px ") +
                "JetBrains Mono, SF Mono, Consolas, monospace";
            ctx.fillText(rows[c].label, gutterW - 8, rows[c].y + rows[c].h / 2);
        }
    }

    function drawCursorLine(sampleIdx, color, tag, plotX, plotW, H) {
        if (state.samples.length === 0) return;
        var x = Math.round(sampleToX(sampleIdx, plotX, plotW)) + 0.5;
        if (x < plotX || x > plotX + plotW) return;
        ctx.save();
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.25;
        ctx.setLineDash([4, 3]);
        ctx.beginPath();
        ctx.moveTo(x, RULER_H);
        ctx.lineTo(x, H);
        ctx.stroke();
        ctx.setLineDash([]);

        ctx.fillStyle = color;
        ctx.fillRect(x - 8, 1, 16, 15);
        ctx.fillStyle = "#0a0d12";
        ctx.font = "700 10.5px JetBrains Mono, SF Mono, Consolas, monospace";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(tag, x, 9);
        ctx.restore();
    }

    // -------------------------------------------------------------------------
    // Readout & Table Rendering
    // -------------------------------------------------------------------------
    function updateReadouts() {
        var n = state.samples.length;
        var activeRate = getDisplayRateHz();
        if (n === 0) {
            el.readoutA.textContent = "—";
            el.readoutB.textContent = "—";
            el.readoutDelta.textContent = "—";
            el.viewRangeText.textContent = "视野：无数据";
            return;
        }
        var tA = state.cursorA / activeRate;
        var tB = state.cursorB / activeRate;
        var dSmp = state.cursorB - state.cursorA;
        var dSec = dSmp / activeRate;
        var freq = dSec !== 0 ? I2C.formatFreq(1 / Math.abs(dSec)) : "—";

        el.readoutA.textContent = "#" + state.cursorA + " (" + I2C.formatTime(tA) + ")";
        el.readoutB.textContent = "#" + state.cursorB + " (" + I2C.formatTime(tB) + ")";
        el.readoutDelta.textContent = I2C.formatTime(dSec) + " (" + (dSmp >= 0 ? "+" : "") + dSmp + " 采样 · " + freq + ")";

        var inspectIdx = (state.hoverSample !== null) ? state.hoverSample : state.cursorA;
        inspectIdx = clampSample(inspectIdx);
        var val = state.samples[inspectIdx];
        el.readoutHover.textContent =
            (state.hoverSample !== null ? "悬停 #" : "游标A #") +
            inspectIdx + " @ " + I2C.formatTime(inspectIdx / activeRate) + " = 0x" + I2C.hex2(val);

        var pills = el.bitPills.children;
        for (var ch = 0; ch < 8; ch++) {
            var bit = (val >> ch) & 1;
            pills[ch].textContent = "D" + ch + ":" + bit;
            pills[ch].classList.toggle("hi", bit === 1);
        }

        var rateLabel = state.showingRtlData && state.rtlResult
            ? ("仿真标尺 " + I2C.formatFreq(activeRate))
            : ("设定标尺 " + I2C.formatFreq(activeRate));
        el.viewRangeText.textContent =
            "视野：#" + Math.floor(state.viewStart) + " – #" + Math.ceil(state.viewEnd) +
            " (" + Math.round(state.viewEnd - state.viewStart) + " / " + n + " 采样 · " +
            I2C.formatTime((state.viewEnd - state.viewStart) / activeRate) + " · " + rateLabel + ")";
    }

    function renderDecodeTable() {
        var dec = state.decoded;
        var activeRate = getDisplayRateHz();
        el.txBar.innerHTML = "";
        el.decodeTbody.innerHTML = "";

        if (!dec || dec.transactions.length === 0) {
            el.decodeSummary.textContent = "0 笔事务 · 0 字节";
            var trEmpty = document.createElement("tr");
            trEmpty.innerHTML = '<td colspan="8" style="color:var(--text-muted); padding:14px; text-align:center;">未在 D0(SCL) / D1(SDA) 检测到 I²C 事务</td>';
            el.decodeTbody.appendChild(trEmpty);
            el.emptyDecodeCard.hidden = false;
            return;
        }

        el.emptyDecodeCard.hidden = true;
        el.decodeSummary.textContent = dec.transactions.length + " 笔事务 · " + dec.bytes.length + " 个解码字节";

        for (var t = 0; t < dec.transactions.length; t++) {
            (function (tx) {
                var btn = document.createElement("button");
                btn.type = "button";
                btn.className = "btn btn-sm mono";
                var summary = tx.transfers.map(function (tr) {
                    var addr = tr.address !== null ? ("0x" + I2C.hex2(tr.address)) : "?";
                    return (tr.isRepeat ? "Sr " : "S ") + tr.rw + " " + addr + " (" + tr.dataBytes.length + "B)";
                }).join(" → ") + (tx.complete ? " P" : " …");
                btn.textContent = "TX#" + tx.index + ": " + summary;
                btn.addEventListener("click", function () { selectTransaction(tx.index); });
                el.txBar.appendChild(btn);
            })(dec.transactions[t]);
        }

        for (var i = 0; i < dec.bytes.length; i++) {
            (function (b) {
                var tr = document.createElement("tr");
                tr.dataset.byteIndex = String(b.index);
                tr.tabIndex = 0;
                if (b.index === state.selectedByteIndex) tr.classList.add("selected");

                var kindBadge;
                var valCell;
                if (b.kind === "ADDR_W") {
                    kindBadge = '<span class="badge badge-addr">写地址</span>';
                    valCell = "0x" + I2C.hex2(b.address) + " (W)";
                } else if (b.kind === "ADDR_R") {
                    kindBadge = '<span class="badge badge-addr">读地址</span>';
                    valCell = "0x" + I2C.hex2(b.address) + " (R)";
                } else if (b.kind === "DATA_W") {
                    kindBadge = '<span class="badge badge-data">写数据</span>';
                    valCell = "0x" + I2C.hex2(b.value);
                } else {
                    kindBadge = '<span class="badge badge-data">读数据</span>';
                    valCell = "0x" + I2C.hex2(b.value);
                }

                var ackBadge = b.ack === null
                    ? "—"
                    : (b.ack ? '<span class="badge badge-ack">ACK</span>' : '<span class="badge badge-nack">NACK</span>');

                tr.innerHTML =
                    '<td class="mono">' + b.index + '</td>' +
                    '<td class="mono">TX#' + b.txIndex + '</td>' +
                    '<td>' + kindBadge + '</td>' +
                    '<td class="mono"><strong>' + valCell + '</strong></td>' +
                    '<td class="mono">' + I2C.bin8(b.rawByte) + '</td>' +
                    '<td>' + ackBadge + '</td>' +
                    '<td class="mono">' + b.startSample + '–' + b.endSample + '</td>' +
                    '<td class="mono">' + I2C.formatTime(b.startSample / activeRate) + '</td>';

                tr.addEventListener("click", function () {
                    selectByte(b.index, true, b.ack === false);
                });
                tr.addEventListener("keydown", function (ev) {
                    if (ev.key === "Enter" || ev.key === " ") {
                        ev.preventDefault();
                        selectByte(b.index, true, b.ack === false);
                    }
                });
                el.decodeTbody.appendChild(tr);
            })(dec.bytes[i]);
        }
    }

    function highlightTableRow(byteIdx) {
        var rows = el.decodeTbody.querySelectorAll("tr");
        for (var i = 0; i < rows.length; i++) {
            var match = Number(rows[i].dataset.byteIndex) === byteIdx;
            rows[i].classList.toggle("selected", match);
            if (match) {
                rows[i].scrollIntoView({ block: "nearest" });
            }
        }
    }

    function renderSelectedByteDetail() {
        if (!state.decoded || state.selectedByteIndex < 0 || state.selectedByteIndex >= state.decoded.bytes.length) {
            el.byteDetail.hidden = true;
            return;
        }
        var b = state.decoded.bytes[state.selectedByteIndex];
        el.byteDetail.hidden = false;

        var titlePrefix = (b.kind === "ADDR_W" || b.kind === "ADDR_R")
            ? ((b.rw === "R" ? "读地址 0x" : "写地址 0x") + I2C.hex2(b.address) + " (原始字节 0x" + I2C.hex2(b.rawByte) + ")")
            : ((b.rw === "R" ? "读数据 0x" : "写数据 0x") + I2C.hex2(b.value));

        el.byteDetailTitle.textContent =
            "已选字节 #" + b.index + " · " + titlePrefix +
            " · 采样 " + b.startSample + "–" + (b.ackEndSample !== null ? b.ackEndSample : b.endSample) +
            " (" + (b.ack === null ? "无应答" : (b.ack ? "ACK" : "NACK")) + ")";

        el.byteBitGrid.innerHTML = "";
        for (var k = 0; k < b.bits.length; k++) {
            var bt = b.bits[k];
            var cell = document.createElement("div");
            cell.className = "bit-cell " + (bt.value ? "is-1" : "is-0");
            var name = (b.kind === "ADDR_W" || b.kind === "ADDR_R")
                ? (bt.bitIndex === 0 ? "R/W" : ("A" + (bt.bitIndex - 1)))
                : ("b" + bt.bitIndex);
            cell.innerHTML =
                '<div class="b-name">' + name + '</div>' +
                '<div class="b-val">' + bt.value + '</div>' +
                '<div class="b-smp">#' + bt.startSample + '</div>';
            el.byteBitGrid.appendChild(cell);
        }

        var ackCell = document.createElement("div");
        ackCell.className = "bit-cell " + (b.ack === null ? "" : (b.ack ? "is-ack" : "is-nack"));
        ackCell.innerHTML =
            '<div class="b-name">第9拍</div>' +
            '<div class="b-val">' + (b.ack === null ? "—" : (b.ack ? "ACK" : "NACK")) + '</div>' +
            '<div class="b-smp">' + (b.ackSample !== null ? ("#" + b.ackSample) : "—") + '</div>';
        el.byteBitGrid.appendChild(ackCell);
    }

    // -------------------------------------------------------------------------
    // DS1307 Case Study & Live Register Inspector (Purely Data-Driven!)
    // -------------------------------------------------------------------------
    function renderBitCells(container, defs) {
        container.innerHTML = "";
        for (var i = 0; i < defs.length; i++) {
            var d = defs[i];
            var div = document.createElement("div");
            div.className = "reg-bit " + (d.cls || "");
            div.title = d.title || "";
            div.innerHTML =
                '<span class="rb-lbl">' + d.label + '</span>' +
                '<span class="rb-val">' + d.val + '</span>';
            container.appendChild(div);
        }
    }

    function renderDS1307Panels() {
        var ds = state.ds1307;
        if (!ds) {
            el.caseStudyCard.hidden = true;
            el.ds1307LiveCard.hidden = true;
            return;
        }

        if (ds.isShippedCaseStudy && ds.control && ds.hours) {
            el.caseStudyCard.hidden = false;
            el.studyOctets.textContent = ds.readBytes.map(function (b) { return I2C.hex2(b.value); }).join(" ");

            var cv = ds.control.raw;
            renderBitCells(el.studyCtrlBits, [
                { label: "b7 OUT",  val: (cv >> 7) & 1, title: "SQWE=0 时的输出电平位" },
                { label: "b6 —",    val: (cv >> 6) & 1, title: "保留位" },
                { label: "b5 —",    val: (cv >> 5) & 1, title: "保留位" },
                { label: "b4 SQWE", val: (cv >> 4) & 1, cls: ds.control.sqwe ? "key-on" : "key-off", title: "方波使能位：0=关闭，1=开启" },
                { label: "b3 —",    val: (cv >> 3) & 1, title: "保留位" },
                { label: "b2 —",    val: (cv >> 2) & 1, title: "保留位" },
                { label: "b1 RS1",  val: (cv >> 1) & 1, cls: "key-cfg", title: "速率选择高 bit（RS1:RS0=11 → 32.768 kHz）" },
                { label: "b0 RS0",  val: (cv >> 0) & 1, cls: "key-cfg", title: "速率选择低 bit（RS1:RS0=11 → 32.768 kHz）" }
            ]);

            var hv = ds.hours.raw;
            renderBitCells(el.studyHourBits, [
                { label: "b7 0",     val: (hv >> 7) & 1 },
                { label: "b6 12/24", val: (hv >> 6) & 1, cls: "key-hi", title: "1 表示 12 小时制" },
                { label: "b5 PM",    val: (hv >> 5) & 1, cls: "key-cfg", title: "12 小时制下 1 表示 PM（晚间）" },
                { label: "b4 10H",   val: (hv >> 4) & 1 },
                { label: "b3 H3",    val: (hv >> 3) & 1, cls: "key-hi", title: "小时个位 BCD = 8" },
                { label: "b2 H2",    val: (hv >> 2) & 1 },
                { label: "b1 H1",    val: (hv >> 1) & 1 },
                { label: "b0 H0",    val: (hv >> 0) & 1 }
            ]);
        } else {
            el.caseStudyCard.hidden = true;
        }

        el.ds1307LiveCard.hidden = false;
        el.ds1307LiveTime.textContent = ds.time24Str
            ? (ds.time24Str + (ds.time12Str ? (" (" + ds.time12Str + ")") : ""))
            : ("起始寄存器 0x" + I2C.hex2(ds.startReg));

        el.ds1307RegTbody.innerHTML = "";
        var REG_NAMES = {
            0: "0x00 秒",
            1: "0x01 分",
            2: "0x02 时",
            3: "0x03 星期",
            4: "0x04 日",
            5: "0x05 月",
            6: "0x06 年",
            7: "0x07 控制"
        };

        for (var i = 0; i < ds.regEntries.length; i++) {
            (function (entry) {
                var r = entry.regAddr;
                var b = entry.byte;
                var desc = "";
                if (r === 0 && ds.seconds) {
                    desc = ds.seconds.seconds + " 秒（CH=" + ds.seconds.ch + (ds.seconds.ch ? " 停振" : " 振荡运行") + "）";
                } else if (r === 1 && ds.minutes) {
                    desc = ds.minutes.minutes + " 分";
                } else if (r === 2 && ds.hours) {
                    desc = ds.hours.mode12
                        ? ("12h 制 · " + ds.hours.hour12 + (ds.hours.isPM ? " PM" : " AM") + " → " + String(ds.hours.hour24).padStart(2, "0") + " 时" + (ds.hours.sameAsSlaveAddr ? "（数值同 0x68 地址）" : ""))
                        : ("24h 制 · " + String(ds.hours.hour24).padStart(2, "0") + " 时");
                } else if (r === 3 && ds.day) {
                    desc = "星期字段值 " + ds.day.day;
                } else if (r === 4 && ds.date) {
                    desc = String(ds.date.date).padStart(2, "0") + " 日";
                } else if (r === 5 && ds.month) {
                    desc = String(ds.month.month).padStart(2, "0") + " 月";
                } else if (r === 6 && ds.year) {
                    desc = "BCD 年值 " + String(ds.year.year).padStart(2, "0");
                } else if (r === 7 && ds.control) {
                    desc = "RS=" + ds.control.rsBinary + " (" + ds.control.configuredRate + ") · SQWE=" + ds.control.sqwe +
                           (ds.control.outputEnabled ? "（方波已使能）" : "（方波输出关闭）") +
                           " · OUT=" + ds.control.out;
                } else {
                    desc = "RAM / 扩展寄存器 (" + I2C.bin8(b.value) + ")";
                }

                var tr = document.createElement("tr");
                tr.tabIndex = 0;
                tr.innerHTML =
                    '<td class="mono">' + (REG_NAMES[r] || ("0x" + I2C.hex2(r))) + '</td>' +
                    '<td class="mono"><strong>0x' + I2C.hex2(b.value) + '</strong></td>' +
                    '<td>' + desc + '</td>';
                tr.addEventListener("click", function () {
                    selectByte(b.index, true, b.ack === false);
                });
                tr.addEventListener("keydown", function (ev) {
                    if (ev.key === "Enter" || ev.key === " ") {
                        ev.preventDefault();
                        selectByte(b.index, true, b.ack === false);
                    }
                });
                el.ds1307RegTbody.appendChild(tr);
            })(ds.regEntries[i]);
        }
    }

    // -------------------------------------------------------------------------
    // Optional WebAssembly RTL Replay Integration (globalThis.Reed8RTL?.replay)
    // -------------------------------------------------------------------------
    function initRtlFeature() {
        var avail = Boolean(globalThis.Reed8RTL && typeof globalThis.Reed8RTL.replay === "function");
        state.rtlAvailable = avail;
        el.rtlPanel.hidden = !avail;
    }

    function clearRtlResultUI(preserveError) {
        var wasShowingRtl = state.showingRtlData;
        state.rtlResult = null;
        state.showingRtlData = false;
        state.samples = state.sourceSamples;
        el.rtlResults.hidden = true;
        el.rtlProgressWrap.hidden = true;
        if (!preserveError) {
            el.rtlError.hidden = true;
            el.rtlError.textContent = "";
        }
        el.btnRtlToggleView.hidden = true;
        el.btnRtlJumpTrig.hidden = true;
        saveUart.hidden=true;
        el.btnRtlToggleView.textContent = "切换查看回放数据";
        el.rtlResMatch.textContent = "—";
        el.rtlResCycles.textContent = "—";
        el.rtlResUart.textContent = "—";
        el.rtlResTrigger.textContent = "—";
        el.rtlResId.textContent = "—";
        return wasShowingRtl;
    }

    function setRtlBusy(busy) {
        state.rtlRunning = busy;
        el.btnRtlRun.disabled = busy;
        el.rtlDivisor.disabled = busy;
        el.btnImport.disabled = busy;
        el.btnResetShipped.disabled = busy;
        restore.disabled=busy;
        el.rateSelect.disabled = busy;
        el.rateCustom.disabled = busy;
        el.btnRtlToggleView.disabled = busy;
        el.btnRtlJumpTrig.disabled = busy;
        el.btnRtlRun.textContent = busy ? "硬件仿真运行中…" : "运行硬件仿真回放";
    }

    async function runRtlReplay() {
        if (!state.rtlAvailable || state.rtlRunning) return;

        // Always clear any prior result before validating/running so stale output can never survive
        var wasShowing = clearRtlResultUI(false);
        if (wasShowing) recomputeDecode(false);

        if (!state.sourceSamples || state.sourceSamples.length < 1) {
            el.rtlError.textContent = "当前没有可仿真的采样字节（需要 1 至 65536 字节）。";
            el.rtlError.hidden = false;
            return;
        }

        // Strict integer validation: reject fractional & out-of-range inputs rather than flooring
        var parsedDiv = I2C.parseStrictDivisor(el.rtlDivisor.value);
        if (!parsedDiv.ok) {
            el.rtlError.textContent = parsedDiv.error;
            el.rtlError.hidden = false;
            updateRtlRateNote();
            return;
        }
        var divisor = parsedDiv.value;
        var simRateHz = RTL_CLOCK_HZ / divisor;
        var fileRateAtRun = state.rateHz;

        var inputBytes = state.sourceSamples.length > 65536
            ? state.sourceSamples.slice(0, 65536)
            : new Uint8Array(state.sourceSamples);

        var runToken = ++state.rtlRunSeq;
        setRtlBusy(true);
        el.rtlError.hidden = true;
        el.rtlProgressWrap.hidden = false;
        el.rtlProgressFill.style.width = "0%";
        el.rtlStageText.textContent = "正在启动 RTL 仿真… (0%)";

        try {
            if(typeof WebAssembly!=="object")throw Error("浏览器未启用 WebAssembly，请使用支持该功能的浏览器。");
            var res = await globalThis.Reed8RTL.replay(inputBytes, divisor, function (info) {
                if (runToken !== state.rtlRunSeq) return;
                var prog = (info && typeof info.progress === "number")
                    ? Math.max(0, Math.min(1, info.progress))
                    : 0;
                var stage = (info && info.stage) ? String(info.stage) : "正在仿真";
                el.rtlProgressFill.style.width = (prog * 100).toFixed(1) + "%";
                el.rtlStageText.textContent = stage + " (" + Math.round(prog * 100) + "%)";
            });

            if (runToken !== state.rtlRunSeq) return;

            if (!res || !(res.data instanceof Uint8Array)) {
                throw new Error("RTL 仿真返回数据格式无效（缺少 Uint8Array data 字段）。");
            }

            var localDiff = Math.abs(res.data.length - inputBytes.length);
            var minLen = Math.min(res.data.length, inputBytes.length);
            for (var i = 0; i < minLen; i++) {
                if (res.data[i] !== inputBytes[i]) localDiff++;
            }
            var reportedMismatch = (typeof res.mismatch === "number") ? res.mismatch : localDiff;
            var totalMismatch = Math.max(reportedMismatch, localDiff);

            state.rtlResult = {
                data: res.data,
                cycles: Number(res.cycles) || 0,
                txBytes: Number(res.txBytes) || 0,
                rxBytes: Number(res.rxBytes) || 0,
                mismatch: totalMismatch,
                trigger: Number(res.trigger),
                deviceId: String(res.deviceId || "—"),
                divisor: divisor,
                simRateHz: simRateHz,
                fileRateHz: fileRateAtRun,
                inputLength: inputBytes.length
            };

            el.rtlProgressFill.style.width = "100%";
            el.rtlStageText.textContent = "RTL 仿真回放完成 (100%)";

            var rateNoteSuffix = ratesDiffer(fileRateAtRun, simRateHz)
                ? (" · 仿真率 " + I2C.formatFreq(simRateHz) + " ≠ 设定标尺 " + I2C.formatFreq(fileRateAtRun))
                : (" · 仿真率 " + I2C.formatFreq(simRateHz));

            el.rtlResMatch.textContent = (totalMismatch === 0
                ? ("一致 · " + res.data.length.toLocaleString("zh-CN") + " / " + inputBytes.length.toLocaleString("zh-CN") + " B (0 差异)")
                : ("存在 " + totalMismatch + " 字节差异")) + rateNoteSuffix;
            el.rtlResMatch.className = "rtl-stat-val " + (totalMismatch === 0 ? "ok" : "err");

            var virtTime = state.rtlResult.cycles / RTL_CLOCK_HZ;
            el.rtlResCycles.textContent = state.rtlResult.cycles.toLocaleString("zh-CN") + " cyc（模型折合 " + I2C.formatTime(virtTime) + " @ 12 MHz）";
            el.rtlResUart.textContent =
                "TX " + state.rtlResult.txBytes + " B / RX " + state.rtlResult.rxBytes +
                " B（共 " + (state.rtlResult.txBytes + state.rtlResult.rxBytes) + " B）";
            el.rtlResTrigger.textContent = Number.isFinite(state.rtlResult.trigger)
                ? ("采样 #" + state.rtlResult.trigger + "（仿真时刻 " + I2C.formatTime(state.rtlResult.trigger / simRateHz) + "）")
                : "—";
            el.rtlResId.textContent = state.rtlResult.deviceId;

            el.rtlResults.hidden = false;
            saveUart.hidden=false;
            el.btnRtlToggleView.hidden = false;
            el.btnRtlToggleView.textContent = "切换查看回放数据";
            el.btnRtlJumpTrig.hidden = !Number.isFinite(state.rtlResult.trigger);
            drawWave();
        } catch (err) {
            if (runToken !== state.rtlRunSeq) return;
            clearRtlResultUI(false);
            el.rtlError.textContent = "RTL 仿真失败：" + (err && err.message ? err.message : String(err));
            el.rtlError.hidden = false;
        } finally {
            if (runToken === state.rtlRunSeq) {
                setRtlBusy(false);
            }
        }
    }

    // -------------------------------------------------------------------------
    // Local File Import & CSV Export
    // -------------------------------------------------------------------------
    function handleBinFile(file) {
        if (!file || state.rtlRunning) return;
        if (file.size < 1 || file.size > 65536) {
            el.rtlError.textContent = "请导入 1 至 65,536 字节的原始波形。当前文件和回放结果未更改。";
            el.rtlError.hidden = false;
            return;
        }
        var fileSeq = ++state.rtlRunSeq;
        var reader = new FileReader();
        reader.onerror = function () {
            if (fileSeq !== state.rtlRunSeq) return;
            el.rtlError.textContent = "无法读取本地文件，当前波形未更改。";
            el.rtlError.hidden = false;
        };
        reader.onload = function () {
            if (state.rtlRunning || fileSeq !== state.rtlRunSeq) return;
            var bytes = new Uint8Array(reader.result);
            imported={
                name: file.name,
                rateHz: state.rateHz,
                bytes: bytes,
                isShippedRtc: false,
                verifiedReplay: false,
                sourceNote: "本地导入原始 .bin 文件"
            };
            loadTrace(imported);
        };
        reader.readAsArrayBuffer(file);
    }

    function exportCsv() {
        if (!state.decoded) return;
        var csv = I2C.exportDecodedCSV(state.decoded);
        var blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
        var url = URL.createObjectURL(blob);
        var a = document.createElement("a");
        var base = state.name.replace(/^.*[\\/]/, "").replace(/\.[^.]+$/, "") || "reed8_trace";
        a.href = url;
        a.download = base + (state.showingRtlData ? "_rtl_i2c.csv" : "_i2c.csv");
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    }

    // -------------------------------------------------------------------------
    // Pointer, Wheel, Drag-Drop, and Keyboard Interaction
    // -------------------------------------------------------------------------
    function getCanvasCoords(ev) {
        var rect = el.canvas.getBoundingClientRect();
        var gutterW = getGutterWidth(Math.round(rect.width));
        return {
            x: ev.clientX - rect.left,
            y: ev.clientY - rect.top,
            plotX: gutterW,
            plotW: Math.max(60, rect.width - gutterW - 8)
        };
    }

    el.canvas.addEventListener("wheel", function (ev) {
        ev.preventDefault();
        var c = getCanvasCoords(ev);
        if (ev.shiftKey) {
            panByFraction(ev.deltaY > 0 ? 0.15 : -0.15);
            return;
        }
        var anchor = xToSample(Math.max(c.plotX, Math.min(c.plotX + c.plotW, c.x)), c.plotX, c.plotW);
        var factor = ev.deltaY > 0 ? 1.25 : 0.8;
        zoomAround(factor, anchor);
    }, { passive: false });

    el.canvas.addEventListener("pointerdown", function (ev) {
        if (ev.button !== 0 && ev.button !== 2) return;
        var c = getCanvasCoords(ev);
        if (c.x < c.plotX) return;
        el.canvasWrap.focus();
        state.isDragging = true;
        state.dragMoved = false;
        state.dragStartX = c.x;
        state.dragStartViewStart = state.viewStart;
        state.dragStartViewEnd = state.viewEnd;
        el.canvasWrap.classList.add("panning");
        el.canvas.setPointerCapture(ev.pointerId);
    });

    el.canvas.addEventListener("pointermove", function (ev) {
        var c = getCanvasCoords(ev);
        if (state.isDragging) {
            var dx = c.x - state.dragStartX;
            if (Math.abs(dx) > 4) state.dragMoved = true;
            if (state.dragMoved) {
                var span = state.dragStartViewEnd - state.dragStartViewStart;
                var deltaSamples = -(dx / c.plotW) * span;
                state.viewStart = state.dragStartViewStart + deltaSamples;
                state.viewEnd = state.dragStartViewEnd + deltaSamples;
                clampView();
                updateReadouts();
                drawWave();
                return;
            }
        }
        if (c.x >= c.plotX && c.x <= c.plotX + c.plotW && state.samples.length > 0) {
            state.hoverSample = clampSample(xToSample(c.x, c.plotX, c.plotW));
        } else {
            state.hoverSample = null;
        }
        updateReadouts();
        drawWave();
    });

    el.canvas.addEventListener("pointerup", function (ev) {
        if (!state.isDragging) return;
        var c = getCanvasCoords(ev);
        state.isDragging = false;
        el.canvasWrap.classList.remove("panning");
        if (el.canvas.hasPointerCapture(ev.pointerId)) {
            el.canvas.releasePointerCapture(ev.pointerId);
        }

        if (!state.dragMoved && c.x >= c.plotX) {
            for (var i = 0; i < state.hitBoxes.length; i++) {
                var hb = state.hitBoxes[i];
                if (c.x >= hb.x0 && c.x <= hb.x1 && c.y >= hb.y0 && c.y <= hb.y1) {
                    var b = state.decoded.bytes[hb.byteIndex];
                    selectByte(hb.byteIndex, false, b && b.ack === false);
                    return;
                }
            }
            var smp = clampSample(xToSample(c.x, c.plotX, c.plotW));
            if (ev.shiftKey || ev.button === 2 || state.activeCursorMode === "B") {
                state.cursorB = smp;
            } else {
                state.cursorA = smp;
            }
            updateReadouts();
            drawWave();
        }
    });

    el.canvas.addEventListener("pointerleave", function () {
        if (!state.isDragging) {
            state.hoverSample = null;
            updateReadouts();
            drawWave();
        }
    });

    el.canvas.addEventListener("contextmenu", function (ev) { ev.preventDefault(); });

    el.scopeBay.addEventListener("dragover", function (ev) {
        ev.preventDefault();
        if (!state.rtlRunning) el.scopeBay.classList.add("drag-over");
    });
    el.scopeBay.addEventListener("dragleave", function () {
        el.scopeBay.classList.remove("drag-over");
    });
    el.scopeBay.addEventListener("drop", function (ev) {
        ev.preventDefault();
        el.scopeBay.classList.remove("drag-over");
        if (state.rtlRunning) return;
        if (ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files.length > 0) {
            handleBinFile(ev.dataTransfer.files[0]);
        }
    });

    document.addEventListener("keydown", function (ev) {
        var tag = ev.target && ev.target.tagName;
        if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA") return;

        var mid = (state.viewStart + state.viewEnd) / 2;
        if (ev.key === "+" || ev.key === "=") {
            ev.preventDefault();
            zoomAround(0.65, mid);
        } else if (ev.key === "-" || ev.key === "_") {
            ev.preventDefault();
            zoomAround(1.5, mid);
        } else if (ev.key === "ArrowLeft") {
            ev.preventDefault();
            panByFraction(-0.2);
        } else if (ev.key === "ArrowRight") {
            ev.preventDefault();
            panByFraction(0.2);
        } else if (ev.key === "0") {
            ev.preventDefault();
            state.viewStart = 0;
            state.viewEnd = Math.max(1, state.samples.length);
            updateReadouts();
            drawWave();
        } else if (ev.key === "[") {
            ev.preventDefault();
            stepByte(-1);
        } else if (ev.key === "]") {
            ev.preventDefault();
            stepByte(1);
        }
    });

    function stepByte(dir) {
        if (!state.decoded || state.decoded.bytes.length === 0) return;
        var len = state.decoded.bytes.length;
        var next = state.selectedByteIndex < 0 ? (dir > 0 ? 0 : len - 1) : ((state.selectedByteIndex + dir + len) % len);
        selectByte(next, true, state.decoded.bytes[next].ack === false);
    }

    // -------------------------------------------------------------------------
    // Wire Toolbar & Panel Controls
    // -------------------------------------------------------------------------
    el.btnImport.addEventListener("click", function () {
        if (state.rtlRunning) return;
        el.fileInput.click();
    });
    el.fileInput.addEventListener("change", function () {
        if (state.rtlRunning) return;
        if (el.fileInput.files && el.fileInput.files[0]) {
            handleBinFile(el.fileInput.files[0]);
            el.fileInput.value = "";
        }
    });

    function applyNewSampleRate(newHz) {
        if (state.rtlRunning) return;
        state.rateHz = newHz;
        if(state.custom && imported)imported.rateHz=newHz;
        // Clear stale RTL replay result & auto-suggest nearest divisor for the new sample rate
        state.rtlRunSeq++;
        clearRtlResultUI(false);
        el.rtlDivisor.value = String(I2C.suggestDivisor(state.rateHz));
        updateRtlRateNote();
        recomputeDecode(false);
    }

    el.rateSelect.addEventListener("change", function () {
        if (state.rtlRunning) return;
        if (el.rateSelect.value === "custom") {
            el.rateCustom.hidden = false;
            el.rateCustom.value = String(state.rateHz);
            el.rateCustom.focus();
        } else {
            el.rateCustom.hidden = true;
            var hz = Number(el.rateSelect.value);
            if (Number.isFinite(hz) && hz > 0) applyNewSampleRate(hz);
        }
    });
    el.rateCustom.addEventListener("change", function () {
        if (state.rtlRunning) return;
        var hz = Number(el.rateCustom.value);
        if (Number.isFinite(hz) && hz >= 1 && hz <= 1e12) {
            applyNewSampleRate(hz);
        } else {
            el.rateCustom.value = String(state.rateHz);
        }
    });

    el.rtlDivisor.addEventListener("input", function () {
        if (state.rtlRunning) return;
        var wasShowing = clearRtlResultUI(false);
        updateRtlRateNote();
        if (wasShowing) recomputeDecode(false);
        else drawWave();
    });

    el.btnResetShipped.addEventListener("click", function () {
        if (state.rtlRunning) return;
        loadTrace(resolveInitialTrace());
    });
    el.btnExportCsv.addEventListener("click", exportCsv);
    document.getElementById("btn-export-raw").onclick=()=>saveRaw(state.samples,"trace");
    saveUart.onclick=()=>{if(state.rtlResult)saveRaw(state.rtlResult.data,"uart");};
    restore.onclick=()=>{if(imported && canSwitch())loadTrace(imported);};

    el.btnZoomIn.addEventListener("click", function () { zoomAround(0.6, (state.viewStart + state.viewEnd) / 2); });
    el.btnZoomOut.addEventListener("click", function () { zoomAround(1.65, (state.viewStart + state.viewEnd) / 2); });
    el.btnPanLeft.addEventListener("click", function () { panByFraction(-0.25); });
    el.btnPanRight.addEventListener("click", function () { panByFraction(0.25); });
    el.btnFitActive.addEventListener("click", function () {
        if (state.decoded && state.decoded.activeRange) {
            focusRange(state.decoded.activeRange.start, state.decoded.activeRange.end, 0.06);
        }
    });
    el.btnResetView.addEventListener("click", function () {
        state.viewStart = 0;
        state.viewEnd = Math.max(1, state.samples.length);
        updateReadouts();
        drawWave();
    });

    el.btnPrevTx.addEventListener("click", function () { selectTransaction(state.selectedTxIndex - 1); });
    el.btnNextTx.addEventListener("click", function () { selectTransaction(state.selectedTxIndex + 1); });
    el.btnPrevByte.addEventListener("click", function () { stepByte(-1); });
    el.btnNextByte.addEventListener("click", function () { stepByte(1); });

    el.btnCursorA.addEventListener("click", function () {
        state.activeCursorMode = "A";
        el.btnCursorA.classList.add("btn-active");
        el.btnCursorB.classList.remove("btn-active");
    });
    el.btnCursorB.addEventListener("click", function () {
        state.activeCursorMode = "B";
        el.btnCursorB.classList.add("btn-active");
        el.btnCursorA.classList.remove("btn-active");
    });
    el.btnToggleAux.addEventListener("click", function () {
        state.auxCompact = !state.auxCompact;
        syncAuxToggleButton();
        drawWave();
    });

    el.btnZoomSelected.addEventListener("click", function () {
        if (state.selectedByteIndex >= 0) {
            var b = state.decoded.bytes[state.selectedByteIndex];
            selectByte(state.selectedByteIndex, true, b && b.ack === false);
        }
    });

    el.btnInspectCtrl.addEventListener("click", function () {
        if (state.ds1307 && state.ds1307.control && state.ds1307.control.byte) {
            selectByte(state.ds1307.control.byte.index, true, true);
        }
    });
    el.btnInspectHour.addEventListener("click", function () {
        if (state.ds1307 && state.ds1307.hours && state.ds1307.hours.byte) {
            selectByte(state.ds1307.hours.byte.index, true, false);
        }
    });

    el.btnRtlRun.addEventListener("click", runRtlReplay);
    el.btnRtlToggleView.addEventListener("click", function () {
        if (!state.rtlResult || state.rtlRunning) return;
        state.showingRtlData = !state.showingRtlData;
        state.samples = state.showingRtlData ? state.rtlResult.data : state.sourceSamples;
        el.btnRtlToggleView.textContent = state.showingRtlData ? "切换查看原始输入" : "切换查看回放数据";
        recomputeDecode(false);
    });
    el.btnRtlJumpTrig.addEventListener("click", function () {
        if (!state.rtlResult || state.rtlRunning || !Number.isFinite(state.rtlResult.trigger)) return;
        var trig = clampSample(state.rtlResult.trigger);
        state.cursorA = trig;
        focusRange(Math.max(0, trig - 20), Math.min(state.samples.length, trig + 80), 0.1);
    });

    window.addEventListener("resize", function () { drawWave(); });

    // -------------------------------------------------------------------------
    // Boot
    // -------------------------------------------------------------------------
    syncAuxToggleButton();
    initRtlFeature();
    loadTrace(resolveInitialTrace());
})();
