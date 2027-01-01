/* Verify what is embedded in the offline viewer, never execute extracted markup. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const {firstBoardable} = require("./solver.js");
const html = fs.readFileSync(process.argv[2],"utf8");
for(const file of ["solver.js","viewer.js"]) {
  const expected = fs.readFileSync(path.join(__dirname,file),"utf8").replace(/^\uFEFF/,"").replace(/\r\n/g,"\n").trim();
  if(!html.replace(/\r\n/g,"\n").includes(expected)) throw Error("Outdated embedded "+file);
}
const start = '<script type="application/json" id="payload">';
const n = html.indexOf(start)+start.length;
const source = JSON.parse(html.slice(n,html.indexOf("</script>",n)));
const options = [["interval",0],["recorded",0],["hidden",0],["interval",15],["interval",60],["interval",-90],["platform",0]];
for(const [day,data] of Object.entries(source.days)){
  let out="";
  for(const [t,line,id] of data.g){
    const fields=[day,t,line,id];
    for(const [mode,offset] of options) {
      for(const [candidate,walk] of [[data.p,133],[data.d,322]]){
        const result=firstBoardable(candidate,t,walk+offset,mode);
        fields.push(result.low,result.high);
      }
    }
    out+=fields.join("\t")+"\n";
  }
  process.stdout.write(out);
}

