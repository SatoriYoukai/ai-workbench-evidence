// Only for the three recordings offered in the UI. The byte stream comes from the downloaded .bin.
// No product routines, test fixtures or browser decode results are used as inputs.
'use strict'
const assert = require('node:assert/strict')
const fromBits = bits => bits.reduce((a,b)=>2*a+b,0)
function clock(data){
 const groups=[]
 let bits=null
 for (let j=1;j<data.length;j++){
  const prev=data[j-1], cur=data[j]
  if ((cur&prev&1) && ((cur^prev)&2)){
   if (bits) groups.push(bits)
   bits=(cur&2)?null:[]
  }
  if (bits && !(prev&1) && (cur&1)) bits.push(Number(!!(cur&2)))
 }
 const wire=groups.map(g=>{
  const array=[]
  // A STOP or repeated START may contribute an extra SCL rise.
  for(let i=0;i+8<g.length;i+=9)array.push([fromBits(g.slice(i,i+8)),g[i+8]])
  return array
 })
 assert.deepEqual(wire[0],[[0xd0,0],[0,0]])
 assert.equal(wire[1].length,9)
 assert.deepEqual(wire[1][0],[0xd1,0])
 assert.deepEqual(wire[1].map(b=>b[1]),[0,0,0,0,0,0,0,0,1])
 const registers=wire[1].slice(1).map(b=>b[0])
 const [s,m,h,,,,,ctrl]=registers
 const bcd=x=>(x>>4)*10+(x&15)
 const hour=h&64?bcd(h&31)%12+((h&32)?12:0):bcd(h&63)
 const time=[hour,bcd(m),bcd(s&127)].map(x=>('0'+x).slice(-2)).join(':')
 return {registers:Buffer.from(registers).toString('hex'),time,sqwe:!!(ctrl&16),rs:ctrl&3}
}
function lcd(data){
 const writes=[]
 for (let j=1;j<data.length;j++) {
  if((data[j-1]&8)&&!(data[j]&8))writes.push([data[j]>>4,!!(data[j]&2)])
 }
 assert.equal(writes.length,68)
 assert.deepEqual(writes.slice(0,4).map(w=>w[0]),[3,3,3,2])
 const text=[]
 for (let i=4;i<writes.length;i+=2){
  assert.equal(writes[i][1],writes[i+1][1])
  if(writes[i][1])text.push(16*writes[i][0]+writes[i+1][0])
 }
 return {latches:writes.length,text:Buffer.from(text).toString('ascii')}
}
function spi(data){
 const groups=[]
 for(let j=1;j<data.length;j++){
  if(data[j]&8)continue
  if(data[j-1]&8)groups.push([])
  if(!(data[j-1]&1) && (data[j]&1))groups.at(-1).push(data[j])
 }
 assert.equal(groups.length,3)
 return groups.map(g=>{
  assert.equal(g.length,56)
  assert.equal(fromBits(g.slice(0,8).map(b=>(b>>1)&1)),0xf2)
  const read=Buffer.alloc(6)
  for(let k=0;k<6;k++) read[k]=fromBits(g.slice(8*k+8,8*k+16).map(b=>(b>>2)&1))
  return [0,2,4].map(k=>read.readInt16LE(k))
 })
}
module.exports={rtc:clock,lcd,spi}
