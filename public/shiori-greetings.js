'use strict';

window.ShioriGreetings = (() => {
  const stock=window.ShioriGreetingStock || {};
  const banks=new Map(), attempts=new Map(), books=new Map();
  const prefix=window.CafeAccount?.cacheKey('greetings.')||'sage-cafe.greetings.v1.';
  let visit=null, descriptionVisit=null;

  function recall(key) {
    try { return JSON.parse(localStorage.getItem(prefix+key)); } catch { return null; }
  }
  function save(key,value) {
    try { localStorage.setItem(prefix+key,JSON.stringify(value)); } catch {}
  }
  function history(scope) {
    if (!books.has(scope)) {
      const stored=recall('book.'+scope);
      books.set(scope,{recent:Array.isArray(stored?.recent)?stored.recent.filter(x=>typeof x==='string').slice(-48):[],lastAI:stored?.lastAI===true});
    }
    return books.get(scope);
  }
  function validBank(data,period) {
    return data?.period===period.id && /^\d{4}-\d{2}-\d{2}$/.test(data.day) &&
      Array.isArray(data.poses) && data.poses.length===period.states.length && data.poses.every(group=>
        Array.isArray(group) && group.length>=1 && group.length<=3 &&
        group.every(s=>typeof s==='string' && s.length>=6 && s.length<=32 && /^[\p{Script=Han}，。！？、：；…「」『』—]+[。！？]$/u.test(s)));
  }
  function bankFor(period) {
    if (!banks.has(period.id)) {
      const saved=recall('bank.'+period.id);
      banks.set(period.id,validBank(saved,period)?saved:null);
    }
    return banks.get(period.id);
  }
  function topUp(period,date) {
    const id=period.id, t=Date.now();
    if (!/^https?:$/.test(location.protocol) || navigator.onLine===false || typeof fetch!=='function' ||
        bankFor(period)?.day===date || (attempts.get(id)||0)>t) return;
    attempts.set(id,t+90000);
    fetch('/api/shiori/greetings/'+id,{method:'POST',credentials:'same-origin',referrerPolicy:'no-referrer',signal:globalThis.AbortSignal?.timeout?.(22000)})
      .then(res=>res.ok && res.headers.get('content-type')?.includes('application/json') ? res.json() : null)
      .then(data=>{
        if (!validBank(data,period)) return;
        banks.set(id,data); save('bank.'+id,data);
        if (data.day!==date) attempts.set(id,Date.now()+3600000);
        window.dispatchEvent(new Event('shiori-greetings-updated'));
      }).catch(()=>{});
  }
  function description(scene) {
    const {period,date,time}=scene;
    if (Kazami.rehearsing) return period.description;
    const hosted=!window.CafeAccount && !window.CafePractice?.allowed();
    const day=hosted || time>='04:00' ? date : Kazami.shift(date,-1);
    const key=[Kazami.bookScope,day,period.id].join('|');
    if (descriptionVisit?.key===key) return descriptionVisit.text;
    descriptionVisit=null;
    const bank=hosted ? bankFor(period) : window.CafeHandbook?.current();
    const lines=hosted ? bank?.descriptions : bank?.descriptions?.[period.id];
    if (bank?.day!==day || !Array.isArray(lines) || !lines.length) return period.description;
    const choices=[...new Set([period.description,...lines.filter(s=>typeof s==='string' && s.trim())])];
    const storageKey=prefix+'description.'+Kazami.bookScope+'.'+period.id;
    let last;
    try { last=sessionStorage.getItem(storageKey); } catch {}
    const fresh=choices.filter(text=>text!==last);
    const pool=fresh.length?fresh:choices;
    const text=pool[Math.floor(Math.random()*pool.length)];
    try { sessionStorage.setItem(storageKey,text); } catch {}
    descriptionVisit={key,text};
    return text;
  }
  const normalize = text => text.normalize('NFKC').replace(/[^\p{L}\p{N}]/gu,'');
  function select(lines,recent) {
    const openings=recent.slice(-5).map(s=>s.slice(0,3));
    const fresh=lines.filter(s=>!recent.includes(normalize(s)));
    const varied=fresh.filter(s=>!openings.includes(normalize(s).slice(0,3)));
    const choices=varied.length?varied:fresh;
    if (!choices.length) return '';
    return choices[Math.floor(Math.random()*choices.length)];
  }
  function studyGreeting(period,memory) {
    const memo=window.CafeHandbook?.current?.(), aside=memo?.studyAside;
    if(!aside || recall('study-day')===memo.day || memory.recent.slice(-5).includes(normalize(aside.text)))return '';
    if(aside.minute!=null && (aside.minute-period.start+1440)%1440>=period.duration)return '';
    if(Math.random()>=.25)return '';
    save('study-day',memo.day);
    return aside.text;
  }
  function line(scene,reply,blocked) {
    const {period,index,state,date}=scene, fixed=reply?state.reply:state.line;
    if (blocked || window.CafeTour?.active || Kazami.rehearsing) return fixed;
    const scope=Kazami.bookScope;
    const key=[scope,date,period.id,index,scene.follows?scene.segment:'manual',reply].join('|');
    if (visit?.key===key) return visit.line;
    const memory=history(scope), cached=bankFor(period);
    if (!window.CafeAccount && !window.CafePractice?.allowed() && !document.hidden && !document.querySelector('dialog[open]')) topUp(period,date);
    const daily=window.CafeHandbook?.lines(period.id)||[];
    const poseLines=[fixed,...(cached?.poses[index]||[]),...(stock[period.id]?.[index]||[])];
    let chosen=fixed;
    if (reply) {
      chosen=studyGreeting(period,memory)||select(daily,memory.recent)||select(poseLines,memory.recent);
      if (!chosen) {
        const lastHeard=s=>memory.recent.lastIndexOf(normalize(s));
        chosen=[...daily,...poseLines].sort((a,b)=>lastHeard(a)-lastHeard(b))[0];
      }
    } else if (!memory.lastAI && Math.random()<1/3) {
      // Save one line for the first time the guest actually talks to Shiori.
      chosen=select(daily.slice(1),memory.recent)||select(poseLines.slice(1),memory.recent)||fixed;
    }
    memory.recent=[...memory.recent.slice(-47),normalize(chosen)];
    memory.lastAI=chosen!==fixed;
    save('book.'+scope,memory);
    visit={key,line:chosen};
    return visit.line;
  }
  return {line,description,leave(){visit=null;descriptionVisit=null;}};
})();
