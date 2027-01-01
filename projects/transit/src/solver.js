/* Deterministic first-boardable interval solver for the local case explorer.
   Input rows [first arrival, next arrival, destination arrival, movement | null, trip ID].
   All clocks are seconds after local midnight, aligned with the Python source. */
"use strict";
function firstBoardable(rows, t, transfer, mode = "interval", horizon = 1800) {
  const ready = t + transfer;
  const eligible = [];
  let deadline = Infinity;
  for (let i=0;i<rows.length;i++) {
    const [a, b, c, m, id] = rows[i];
    if (mode === "recorded" && m === null) continue;
    const timed = mode !== "hidden" && m !== null;
    const lo = timed ? m : a;
    let hi = timed ? m : b;
    if(mode==="platform" && m===null && i+1<rows.length && rows[i+1][0]>a) {
      hi=Math.min(hi,rows[i+1][0]-1);
    }
    if (hi < ready) continue;
    if (lo >= ready) deadline = Math.min(deadline, hi);
    eligible.push({a, b, c, m, id, lo, hi});
  }
  const trains = eligible.filter(x => x.lo <= deadline);
  const costs = trains.map(x => Math.min(horizon, x.c - t));
  const mayMiss = !Number.isFinite(deadline);
  if (mayMiss) costs.push(horizon);
  return { ready, low: Math.min(...costs), high: Math.max(...costs), trains, mayMiss };
}
if (typeof module !== "undefined") module.exports = {firstBoardable};

