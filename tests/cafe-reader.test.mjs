import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import test from 'node:test';

const source=file=>readFileSync(new URL('../public/'+file,import.meta.url),'utf8');
test('portrait clicks prefer new daily lines, keep the current bubble, and defer to the sage event',()=>{
  const data=new Map(),store={getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)};
  const daily=['窗边给你留了一杯热的。','借你的书我已经读完啦。'];
  const w={window:{CafePractice:{allowed:()=>true},CafeHandbook:{lines:()=>daily}},
    localStorage:store,Kazami:{bookScope:'personal.2028'},document:{hidden:false,querySelector:()=>null}};
  runInNewContext(source('shiori-greetings.js'),w);
  const {line}=w.window.ShioriGreetings;
  const scene=i=>({period:{id:'morning',states:[1,2,3]},index:i,state:{line:'上午好。',reply:'我在这里。'},date:'2026-12-07'});
  const first=line(scene(0),true,false);
  assert(daily.includes(first));assert.equal(line(scene(0),true,false),first);
  assert.equal(line(scene(1),true,true),'我在这里。');
  const second=line(scene(1),true,false);
  assert(daily.includes(second));assert.notEqual(first,second);
  assert.equal(line(scene(2),true,false),'我在这里。');
});

test('a bookmark belongs to the Tokyo 04:00 edition, even when the device uses a different date',()=>{
  const noop=()=>{};
  const w={window:{addEventListener:noop},document:{querySelector:()=>({addEventListener:noop}),addEventListener:noop}};
  runInNewContext(source('cafe-bookmark.js'),w);
  const {edition}=w.window.CafeBookmark;
  assert.equal(edition(Date.parse('2026-12-07T03:59:59+09:00')),'2026-12-06');
  assert.equal(edition(Date.parse('2026-12-06T19:00:00Z')),'2026-12-07');
});
