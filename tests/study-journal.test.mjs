import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import test from 'node:test';
import {webcrypto} from 'node:crypto';

const source=readFileSync(new URL('../public/study-journal.js',import.meta.url),'utf8');
const voice=readFileSync(new URL('../public/shiori-greetings.js',import.meta.url),'utf8');

function storage(){
  const data=new Map();
  return {get length(){return data.size;},key:i=>[...data.keys()][i],getItem:k=>data.get(k)??null,
    setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};
}

test('a lost start acknowledgement survives reloading and reuses the same session ID',async()=>{
  const localStorage=storage(),saved=new Map(),sent=[];
  let lost=true;
  const request=async(_action,{entry})=>{
    if(entry){
      sent.push(entry.id);
      saved.set(entry.id,{...entry,revision:1});
      if(lost)throw Error('offline');
    }
    return {days:[],sessions:[...saved.values()]};
  };
  function load(){
    const events={};
    const window={localStorage,addEventListener:(name,fn)=>{events[name]=fn;}};
    const context={window,localStorage,document:{querySelector:()=>null},navigator:{},crypto:webcrypto,
      Kazami:{mode:'personal'},KazamiUI:{esc:String,action:(a,name)=>name},CafePractice:{request,allowed:()=>true}};
    runInNewContext(source,context);
    return {journal:window.StudyJournal,reconnect:events.online};
  }
  const first=load();
  first.journal.handlers['study-start']();
  await new Promise(r=>setImmediate(r));
  assert.match(first.journal.controls(),/开始时间待同步/);
  assert.doesNotMatch(first.journal.controls(),/学习中/);
  const reopened=load();
  assert.match(reopened.journal.controls(),/结束学习/);
  lost=false;
  await reopened.reconnect();
  assert.equal(saved.size,1);
  assert.equal(sent.length,2);
  assert.equal(sent[0],sent[1]);
  assert.doesNotMatch(reopened.journal.controls(),/待同步/);
  assert.match(load().journal.controls(),/结束学习/);
});

test('a study aside is heard only on a matching personal greeting and once per edition on this browser',()=>{
  const localStorage=storage(),aside='窗边的位置给你留着。';
  const window={CafePractice:{allowed:()=>true},CafeHandbook:{lines:()=>[],current:()=>({day:'2026-12-11',studyAside:{minute:1150,text:aside}})}};
  const context={window,localStorage,Kazami:{bookScope:'personal'},Math:Object.assign(Object.create(Math),{random:()=>0})};
  runInNewContext(voice,context);
  const scene={date:'2026-12-11',index:0,follows:true,segment:1,period:{id:'morning',start:480,duration:210},state:{line:'花开了。',reply:'来坐吧。'}};
  const greetings=window.ShioriGreetings;
  assert.notEqual(greetings.line(scene,true,false),aside);
  scene.period={id:'blue',start:1110,duration:90};scene.segment++;
  assert.notEqual(greetings.line(scene,false,false),aside);
  assert.equal(greetings.line(scene,true,false),aside);
  greetings.leave();scene.segment++;
  assert.notEqual(greetings.line(scene,true,false),aside);
});
