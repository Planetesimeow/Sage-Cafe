import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {setImmediate as tick} from 'node:timers/promises';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

const source=readFileSync(new URL('../public/blackboard-practice.js',import.meta.url),'utf8');
function browser(storage,server,online=true){
  const events=new Map(),requests=[];
  const kv={getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)};
  const world={window:{addEventListener:(event,fn)=>events.set(event,fn),CafeHandbook:{sync:async()=>{}}},
    document:{querySelector:()=>online?{content:'v1'}:null,addEventListener(){}},KazamiUI:{},
    Kazami:{bookScope:'personal.2028',mode:'personal',entryYear:2028,read:()=>({prefs:{practiceRange:['toefl']},exams:[]})},
    sessionStorage:kv,localStorage:kv,setTimeout,clearTimeout,queueMicrotask,fetch:async(path,args)=>{
      if(path.endsWith('session'))return {ok:true,json:async()=>({service:'sage-cafe-practice-v1',general_topics:{},today:'2026-12-07'})};
      const body=JSON.parse(args.body);requests.push({path,body});
      if(path.endsWith('/answer')){server.solved=true;return {ok:true,json:async()=>({correct:true,correct_option:'A',evidence:[],choice_notes_zh:[]})};}
      if(body.mode==='more'&&body.after===server.key&&server.solved){server.key='daily-next-5678';server.solved=false;}
      return {ok:true,json:async()=>({request_id:server.key,item_id:server.key,status:'ready',track:'toefl',question:'Q',options:['A','B','C','D'],
        ...(server.solved?{selected:0,result:{correct:true,correct_option:'A',evidence:[],choice_notes_zh:[]}}:{})})};
    }};
  runInNewContext(source,world);
  return {requests,api:world.window.CafePractice,enter:()=>events.get('DOMContentLoaded')?.(),
    restore:()=>events.get('pageshow')?.({persisted:true})};
}
test('entry, reload and another tab read the server board and preserve its unanswered item',async()=>{
  const storage=new Map(),server={key:'daily-held-1234'},a=browser(storage,server);
  a.enter();a.restore();await tick();
  assert.equal(a.requests.length,1);assert.equal(a.requests[0].body.mode,'open');
  a.api.next();await tick();assert.equal(a.requests.length,1);
  assert.equal(a.api.selectChoice(server.key,0),true);
  const second=browser(storage,server);second.enter();await tick();
  assert.equal(second.api.artKey(),server.key);
  await second.api.grade(server.key);
  assert(second.requests.some(r=>r.path.endsWith('/answer')&&r.body.choice===0));
  const reloaded=browser(storage,server);reloaded.enter();await tick();assert.equal(reloaded.api.artKey(),server.key);
  reloaded.api.next();await tick();assert.equal(reloaded.requests.at(-1).body.after,'daily-held-1234');
  assert.equal(reloaded.api.artKey(),'daily-next-5678');
});
test('an offline page never spends a generation or sync request',async()=>{
  const view=browser(new Map(),{key:'a'},false);view.enter();view.restore();await tick();
  assert.equal(view.requests.length,0);
});
