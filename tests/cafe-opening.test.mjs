import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

const site = new URL('../public/', import.meta.url);
const read = file => readFileSync(new URL(file, site), 'utf8');

test('each island time has its own offline-embeddable opening art', () => {
  const context = {};
  runInNewContext(read('island-scenes.js'), context);
  const expected = new Set();
  for (const {id} of context.IslandScenes) {
    expected.add('assets/opening-' + id + '-bg.webp');
    expected.add('assets/opening-' + id + '-shiori.webp');
  }
  for (const id of ['dawn','noon','night']) expected.add('assets/opening-' + id + '-first.webp');
  const references = new Set(read('cafe-opening.js').match(/assets\/opening-[a-z-]+\.webp/g));
  assert.deepEqual(references, expected);
  for (const resource of references) {
    const image = readFileSync(new URL(resource, site));
    assert.equal(image.toString('ascii', 8, 12), 'WEBP', resource);
  }
});

test('the opening can start before the admissions directory is parsed', () => {
  const html = read('index.html');
  const scripts = Array.from(html.matchAll(/<script src="([^"]+)"/g), match => match[1]);
  const order = ['island-scenes.js','island-hours.js','shiori-motion.js','cafe-opening.js','directory-data.js'];
  const indices = order.map(file => {
    assert.equal(scripts.filter(script => script === file).length, 1, file);
    return scripts.indexOf(file);
  });
  assert.deepEqual(indices, [...indices].sort((a,b) => a-b));
  assert.ok(html.indexOf('id="cafe-opening"') < html.indexOf('src="cafe-opening.js"'));
});

const flush = () => new Promise(resolve => setImmediate(resolve));

function openingScreen(period='noon', reducedMotion=false) {
  const window=new EventTarget(), document=new EventTarget(), dialog=new EventTarget(), skip=new EventTarget();
  const requests=[], frames=[], timers=new Map(), nodes=new Map(), attributes=new Map();
  let now=0, timerId=0;
  function image() {
    return {naturalWidth:900,naturalHeight:600,removeAttribute(){},
      decode(){return new Promise((ready,fail)=>requests.push({source:this.src,ready,fail}));}};
  }
  for (const key of ['.opening-background','.opening-last img','.opening-first']) nodes.set(key,image());
  for (const key of ['#opening-setting','#opening-action','#opening-line']) nodes.set(key,{});
  nodes.set('.opening-skip',skip);
  Object.assign(dialog,{
    open:false,dataset:{},style:{setProperty(){}},querySelector:key=>nodes.get(key),
    setAttribute:(key,value)=>attributes.set(key,value),removeAttribute:key=>attributes.delete(key),
    toggleAttribute:(key,on)=>on?attributes.set(key,''):attributes.delete(key),
    showModal(){this.open=true;},close(){this.open=false;this.dispatchEvent(new Event('close'));}
  });
  document.getElementById=()=>dialog;
  document.querySelector=()=>dialog.open?dialog:null;
  document.documentElement={classList:{add(){},remove(){}}};
  const reduced=Object.assign(new EventTarget(),{matches:reducedMotion});
  runInNewContext(read('cafe-opening.js'),{window,document,matchMedia:()=>reduced,
    IslandHours:{view:()=>({period:{id:period,name:period}})},ShioriMotion:{enabled:()=>true},
    requestAnimationFrame:callback=>frames.push(callback),
    setTimeout(callback,delay){timers.set(++timerId,{callback,due:now+delay});return timerId;},
    clearTimeout:id=>timers.delete(id),performance:{now:()=>now}
  });
  return {dialog,requests,attributes,skip:()=>skip.dispatchEvent(new Event('click')),replay:()=>window.CafeOpening.play(),
    async frame(){await flush();for(const callback of frames.splice(0)) callback(now);await flush();},
    advance(ms){now+=ms;for(const [id,t] of timers) if(t.due<=now){timers.delete(id);t.callback();}}
  };
}

test('a slow download waits for all artwork and gets six seconds after the first painted frame', async () => {
  const s=openingScreen();
  const bg=s.requests.find(r=>r.source.endsWith('-bg.webp')), actor=s.requests.find(r=>r.source.endsWith('-shiori.webp'));
  const first=s.requests.find(r=>r.source.endsWith('-first.webp'));
  bg.ready();first.ready();
  s.advance(18000);await s.frame();
  assert.equal(s.dialog.open,true);
  assert.equal(s.dialog.dataset.state,'loading');
  actor.ready();await s.frame();
  assert.equal(s.dialog.dataset.state,'playing');
  await s.frame();
  s.advance(5999);assert.equal(s.dialog.open,true);
  s.advance(1);assert.equal(s.dialog.open,false);
});

test('skip cancels a pending load and a late completion cannot change a replay', async () => {
  const s=openingScreen('morning');
  const old=s.requests.slice();
  s.skip();assert.equal(s.dialog.open,false);
  const replay=s.replay();
  old.forEach(r=>r.ready());
  await s.frame();s.advance(20000);
  assert.equal(s.dialog.open,true);
  assert.equal(s.dialog.dataset.state,'loading');
  s.requests.slice(old.length).forEach(r=>r.ready());await s.frame();
  s.skip();await s.frame();await replay;
  assert.equal(s.dialog.open,false);
});

test('a failed optional pose falls back to the final pose; failed essential artwork dismisses the opening', async () => {
  const s=openingScreen();
  for(const r of s.requests) r.source.endsWith('-first.webp')?r.fail(new Error('image unavailable')):r.ready();
  await s.frame();await s.frame();
  assert.equal(s.attributes.has('data-paired'),false);
  assert.equal(s.dialog.dataset.state,'playing');
  s.advance(6000);assert.equal(s.dialog.open,false);
  const still=openingScreen('night',true);
  assert.equal(still.requests.length,2);
  still.requests.find(r=>r.source.endsWith('-bg.webp')).fail(new Error('image unavailable'));
  await flush();assert.equal(still.dialog.open,false);
});
