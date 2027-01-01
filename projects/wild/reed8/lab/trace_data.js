/* Portable embedded sample trace for Reed 8 offline lab.
 * Generated directly from reed8/examples/rtc.bin (1000 bytes @ 500 kHz).
 * SHA-256: 844982c9250f1f9ae65a6d75beeb358448054f28ead486e1265c9e245b1a8b5e
 *
 * Build-script / verified UART replay override hook:
 *   Define globalThis.REED8_TRACE_DATA before app.js runs, or replace this file:
 *   globalThis.REED8_TRACE_DATA = {
 *     name: "verified_uart_replay.bin",
 *     rateHz: 500000,
 *     bytes: new Uint8Array([...]),   // or bytesBase64: "..."
 *     isShippedRtc: false,            // set true only for the shipped DS1307 capture
 *     verifiedReplay: true,
 *     sourceNote: "来自离线 RTL 串口回放验证"
 *   };
 */
(function (root) {
    "use strict";
    var embedded = {
        name: "examples/rtc.bin",
        rateHz: 500000,
        length: 1000,
        sha256: "844982c9250f1f9ae65a6d75beeb358448054f28ead486e1265c9e245b1a8b5e",
        isShippedRtc: true,
        verifiedReplay: false,
        sourceNote: "上游 sigrok-dumps DS1307 500 kHz 公开采集样本（D0=SCL, D1=SDA, D2-D7 恒高）",
        bytesBase64:
        "//////////////39/Pz8/v7///7+/v///vz8/f38/v7///78/P39/Pz8/f38/Pz9/fz8/P39/Pz8" +
        "/f38/v78/Pz9/fz8/P39/Pz8/f38/Pz9/fz8/P39/Pz8/f38/Pz9/fz8/P39/Pz8/f38/P7+/v//" +
        "/f39/v7+///+/v7///78/P39/P7+///+/Pz9/fz8/P39/Pz8/f38/v7///78/P39/Pz8/Pz9/f3+" +
        "/v////z8/f39/Pz9/f38/P39/fz8/f39/Pz9/f3+/v////z8/f39/Pz8/Pz9/fz8/P39/P7+///+" +
        "/v7///7+/v///vz8/f38/Pz9/fz+/v///vz8/f38/Pz8/Pz9/fz+/v///v7+///8/Pz9/fz+/v//" +
        "/Pz8/f38/Pz9/fz8/P39/Pz8/f38/Pz8/P39/fz8/f39/Pz9/f38/P39/fz8/f39/v7////+/v//" +
        "//z8/f39/Pz9/f38/Pz8/P39/fz8/f39/Pz9/f38/P39/fz8/f39/Pz9/f3+/v////z8/f39/Pz9" +
        "/f38/Pz8/P39/fz8/f39/Pz9/f38/P39/fz8/f39/Pz9/f3+/v////z8/f39/Pz9/f38/Pz8/P39" +
        "/Pz8/f38/Pz9/fz+/v///v7+///+/Pz9/fz8/P39/P7+///+/Pz9/fz8/Pz8/f39/Pz9/f38/P39" +
        "/fz8/f39/Pz9/f38/P39/f7+/////v7////+/v////7+/vz8/f39////////////////////////" +
        "////////////////////////////////////////////////////////////////////////////" +
        "////////////////////////////////////////////////////////////////////////////" +
        "////////////////////////////////////////////////////////////////////////////" +
        "////////////////////////////////////////////////////////////////////////////" +
        "////////////////////////////////////////////////////////////////////////////" +
        "////////////////////////////////////////////////////////////////////////////" +
        "////////////////////////////////////////////////////////////////////////////" +
        "/////////////////////////////////////////w=="
    };
    if (typeof module !== "undefined" && module.exports) {
        module.exports = embedded;
    }
    if (root) {
        root.REED8_EMBEDDED_TRACE = embedded;
    }
})(typeof globalThis !== "undefined" ? globalThis : (typeof window !== "undefined" ? window : this));
