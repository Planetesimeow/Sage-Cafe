import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync,readdirSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import {periods,cleanBatch,generateBatch,serveGreetings} from '../hosting/sites/worker/greetings.mjs';

function fixture() {
  const sql=new DatabaseSync(':memory:');
  const dir=new URL('../hosting/sites/drizzle/',import.meta.url);
  for(const file of readdirSync(dir).filter(f=>f.endsWith('.sql')).sort()) sql.exec(readFileSync(new URL(file,dir),'utf8'));
  const DB={prepare(statement){
    const query=sql.prepare(statement);
    return {bind(...params){return {async first(){return query.get(...params);},async run(){return {meta:{changes:query.run(...params).changes}};}};}};
  }};
  return {DB,DEEPSEEK_API_KEY:'test-placeholder'};
}
const period=periods.get('morning');
const batch=[['这一枝归你，闻闻香不香？'],['借我个小碟子，接一点豆子。'],['铅笔削好了，你来写第一行？']];
const description='刚剪下的枝条还带着水珠。';
function request(method='POST',headers={'oai-authenticated-user-id':'local-test'}) {
  return new Request('https://cafe.example/api/shiori/greetings/morning',{method,headers});
}
test('all authored poses have distinct short offline greetings',async()=>{
  globalThis.window=globalThis;
  await import('../public/greeting-stock.js');
  const all=[];
  for(const [id,p] of periods){
    const rows=globalThis.ShioriGreetingStock[id];
    assert.equal(rows.length,p.states.length);
    for (const lines of rows) {assert.equal(lines.length,3); all.push(...lines);}
  }
  assert.equal(all.length,63);assert.equal(new Set(all).size,63);
});
test('invalid markup, long lines, echoes and incomplete batches are discarded',()=>{
  assert.deepEqual(cleanBatch(batch,period),batch);
  assert.equal(cleanBatch([['<img>'],...batch.slice(1)],period),null);
  assert.equal(cleanBatch([[period.states[0].line],...batch.slice(1)],period),null);
  assert.equal(cleanBatch(batch,period,batch),null);
  assert.equal(cleanBatch([[batch[0][0]]],period),null);
});
test('provider receives authored scene information only and clipped output is discarded',async()=>{
  await assert.rejects(generateBatch(period,'test-placeholder',[],async(url,init)=>{
    assert.equal(url,'https://api.deepseek.com/chat/completions');
    assert.equal(init.redirect,'manual');
    const data=JSON.parse(init.body);
    assert.equal(data.model,'deepseek-flash');
    const message=JSON.parse(data.messages[1].content);
    assert.deepEqual(Object.keys(message).sort(),['动作','地点','上一次的招呼','时段','场景','上一次的场景描述'].sort());
    assert.deepEqual(message.动作,period.states.map(s=>s.name));
    return Response.json({choices:[{finish_reason:'length',message:{content:'{}'}}]});
  }),/incomplete/);
});
test('anonymous, foreign-origin and invalid-period requests cannot spend quota',async()=>{
  const env=fixture(),fail=()=>assert.fail('unexpected generation');
  assert.equal((await serveGreetings(request('POST',{}),env,'morning',fail)).status,403);
  assert.equal((await serveGreetings(request('POST',{'oai-authenticated-user-id':'local-test',Origin:'https://other.example'}),env,'morning',fail)).status,403);
  assert.equal((await serveGreetings(request('GET'),env,'morning',fail)).status,405);
  assert.equal((await serveGreetings(request(),env,'anything',fail)).status,404);
});
test('simultaneous visits share one attempt, failures preserve yesterday, Tokyo midnight reopens quota',async()=>{
  const env=fixture();let count=0,release;
  const held=new Promise(resolve=>{release=resolve;});
  const generate=async()=>{count++;await held;return {poses:batch,descriptions:['刚剪下的枝条还带着水珠。']};};
  const early=new Date('2026-12-06T14:59:59Z'),late=new Date('2026-12-06T15:00:01Z');
  const first=serveGreetings(request(),env,'morning',generate,early);
  const simultaneous=serveGreetings(request(),env,'morning',generate,early);
  assert.equal((await simultaneous).status,503);release();
  const firstBody=await (await first).json();
  assert.deepEqual(firstBody,{day:'2026-12-06',period:'morning',poses:batch,descriptions:['刚剪下的枝条还带着水珠。']});
  assert.deepEqual(await (await serveGreetings(request(),env,'morning',generate,early)).json(),firstBody);
  assert.equal(count,1);
  const unavailable=async()=>{count++;throw new Error('test upstream failure');};
  assert.deepEqual(await (await serveGreetings(request(),env,'morning',unavailable,late)).json(),firstBody);
  await serveGreetings(request(),env,'morning',unavailable,late);
  assert.equal(count,2);
});

test('a provider redirect is discarded with no second request',async()=>{
  let requests=0;
  await assert.rejects(generateBatch(period,'test-placeholder',[],async(_url,init)=>{
    requests++;assert.equal(init.redirect,'manual');
    return new Response(null,{status:307,headers:{Location:'https://another.example/'}});
  }),/provider status 307/);
  assert.equal(requests,1);
});

test('scene descriptions share the greeting request and legacy pose banks remain readable',async()=>{
  const env=fixture();
  await env.DB.prepare('INSERT INTO shiori_greetings(period,attempt_day,batch_day,lines) VALUES(?,?,?,?)')
    .bind('morning','2026-12-06','2026-12-06',JSON.stringify(batch)).run();
  const cached=await serveGreetings(request(),env,'morning',()=>assert.fail(),new Date('2026-12-06T00:00Z'));
  assert.deepEqual((await cached.json()).poses,batch);
  const result=await generateBatch(period,'test-placeholder',{},async()=>Response.json({choices:[
    {finish_reason:'stop',message:{content:JSON.stringify({
      poses:batch,descriptions:['<b>太阳出来了。</b>',period.description,description,description]
    })}}
  ]}));
  assert.deepEqual(result,{poses:batch,descriptions:[description]});
});

test('a homepage visit keeps its description through clock ticks and draws again on return',()=>{
  const source=readFileSync(new URL('../public/shiori-greetings.js',import.meta.url),'utf8');
  const saved=new Map();
  const sessionStorage={getItem:key=>saved.get(key),setItem:(key,value)=>saved.set(key,value)};
  const scene={period,date:'2026-12-08',time:'03:59'};
  let memo=null;
  const page={CafePractice:{allowed:()=>true},CafeHandbook:{current:()=>memo}};
  function loadPage(){
    runInNewContext(source,{window:page,sessionStorage,Kazami:{bookScope:'personal.2028',shift:()=>'2026-12-07'},
      Math:{random:()=>0.99,floor:Math.floor}});
    return page.ShioriGreetings;
  }
  const reader=loadPage();
  assert.equal(reader.description(scene),period.description);
  memo={day:'2026-12-07',descriptions:{morning:[description]}};
  assert.equal(reader.description(scene),description);
  assert.equal(reader.description({...scene,index:2}),description);
  const noon={...scene,period:periods.get('noon')};
  assert.equal(reader.description(noon),noon.period.description);
  assert.equal(reader.description(scene),period.description);
  reader.leave();
  assert.equal(reader.description(scene),description);
  assert.equal(loadPage().description(scene),period.description);
  scene.time='04:00';
  assert.equal(page.ShioriGreetings.description(scene),period.description);
  memo={day:scene.date,descriptions:{morning:['玻璃窗上凝着几滴露水。']}};
  assert.equal(page.ShioriGreetings.description(scene),'玻璃窗上凝着几滴露水。');
});
