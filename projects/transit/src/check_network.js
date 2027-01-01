/* Check the actual embedded records against recomputed daily alarms and totals.
   Compare script text with the packaged file before using the same local code. */
"use strict";
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const {globalAlerts,summaries,readStats}=require("./network.js");
const [page,folder]=process.argv.slice(2);
const html=fs.readFileSync(page,"utf8").replace(/\r\n/g,"\n");
const code=fs.readFileSync(path.join(__dirname,"network.js"),"utf8").replace(/^\uFEFF/,"").replace(/\r\n/g,"\n");
assert(html.includes("<script>"+code+"</script>"));
const d=JSON.parse(html.split('id="records">')[1].split("</script>")[0]);
const ref=JSON.parse(fs.readFileSync(path.join(folder,"monitor.json"),"utf8"));
const sum=xs=>xs.reduce((a,b)=>a+b,0), v=Object.values;
assert.equal(d.state.filter(s=>s===0).length,ref.empty_files.length);
assert.equal(d.state.filter(s=>s!==-1).length,ref.files);
assert.equal(sum(v(d.pairs).map(r=>summaries("pair",r,20).total)),sum(v(ref.totals).map(r=>r.eligible)));
assert.equal(sum(v(d.pairs).map(r=>summaries("pair",r,20).missing)),sum(v(ref.totals).map(r=>r.missing)));
assert.equal(sum(v(d.raw).map(r=>summaries("stop",r,20).total)),sum(v(ref.totals).map(r=>r.raw_rows)));
const counts={};
for (const limit of [10,20,30,50]){
  const events=globalAlerts(d,limit),rows=ref.sensitivity.filter(s=>s.min_rows===limit);
  counts[limit]=sum(events.map(e=>e.ids.length));
  assert.equal(counts[limit],sum(rows.map(r=>r.streak)));
  assert.equal(sum(events.map(e=>e.unique.length)),sum(rows.map(r=>r.streak-r.both)));
  assert.equal(sum(v(d.pairs).map(r=>summaries("pair",r,limit).ratioFlags)),sum(rows.map(r=>r.day95)));
}
for(const r of d.flags){
  const key=[r.route_id,Number(r.direction_id==="True"),r.prev_id,r.stop_id].join("|");
  const index=d.dates.indexOf(r.service_date);
  assert.deepEqual(readStats("pair",d.pairs[key][index]),[+r.eligible,+r.missing,+r.longest]);
}
const out={directions_and_pairs:v(d.pairs).length,pair_days:sum(v(d.pairs).map(r=>v(r).length)),
           directions_and_stops:v(d.raw).length,station_days:sum(v(d.raw).map(r=>v(r).length)),
           streak_alerts:counts,dates:d.dates.length,verified_default_alerts:d.flags.length};
console.log(JSON.stringify(out));

