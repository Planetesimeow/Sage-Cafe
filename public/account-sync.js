'use strict';

window.CafeAccount = (() => {
  const identity=document.querySelector('meta[name="cafe-principal"]');
  if(!identity)return null;
  const principal=identity.content, identityKey='sage-cafe.current-account';
  // Every HTML response carries the identity chosen by the server. Other open tabs
  // discard their screen when this browser signs in or out.
  try{localStorage.setItem(identityKey,principal);}catch{}
  window.addEventListener('storage',e=>{
    if(e.key===identityKey&&e.newValue!==principal)location.reload();
  });
  window.addEventListener('pageshow',e=>{if(e.persisted)location.reload();});
  const node=document.getElementById('cafe-account-data');
  if(!node)return null;
  const bootstrap=JSON.parse(node.textContent);
  const prefix='kazami-academy.v1.', cacheKey=key=>'sage-cafe.account.'+principal+'.'+key;
  const notes=new Map(), supported=new Set(['personal','personal.2028']);
  const bookScope=key=>key.startsWith(prefix)&&supported.has(key.slice(prefix.length))?key.slice(prefix.length):null;
  const jsonCopy=value=>value===undefined?undefined:structuredClone(value);
  function equal(a,b){
    if(a===b)return true;
    if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
    const keys=Object.keys(a);
    return keys.length===Object.keys(b).length&&keys.every(k=>Object.hasOwn(b,k)&&equal(a[k],b[k]));
  }
  function merge(base,local,remote,side,state,path=[]){
    if(equal(local,base))return remote;
    if(equal(remote,base)||equal(local,remote))return local;
    if(path.length===1&&['tasks','exams','schools'].includes(path[0])&&[base,local,remote].every(Array.isArray)){
      const [b,l,r]=[base,local,remote].map(rows=>new Map(rows.map(row=>[row.id,row])));
      return [...new Set([...r.keys(),...l.keys()])].map(id=>merge(b.get(id),l.get(id),r.get(id),side,state,[...path,id])).filter(x=>x!==undefined);
    }
    const record=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
    if(record(local)&&record(remote)&&(record(base)||base===undefined)){
      const result=Object.create(null);
      for(const k of new Set([...Object.keys(local),...Object.keys(remote),...Object.keys(base||{})])){
        if(['__proto__','constructor','prototype'].includes(k))continue;
        const value=merge(base?.[k],local[k],remote[k],side,state,[...path,k]);
        if(value!==undefined)result[k]=value;
      }
      return result;
    }
    if(path.at(-1)==='updated'&&typeof local==='string'&&typeof remote==='string'){
      return local>remote?local:remote;
    }
    state.conflict=true;
    return side==='remote'?remote:local;
  }
  function persist(scope,note){
    const key=cacheKey('pending.'+scope);
    try{
      if(equal(note.base,note.value)&&!note.conflict)sessionStorage.removeItem(key);
      else sessionStorage.setItem(key,JSON.stringify(note));
    }catch{}
  }
  function resolveVersion(note,remote,revision,side='local'){
    const state={conflict:false};
    const base=note.base??{version:1,entryYear:remote?.entryYear,schools:[],exams:[],tasks:[],prefs:{}};
    const merged=merge(base,note.value,remote,side,state);
    return {value:merged,conflict:state.conflict,revision,base:remote};
  }
  function entry(scope){
    if(notes.has(scope))return notes.get(scope);
    const source=bootstrap.books[scope]||{revision:0,document:null};
    let note={revision:source.revision,base:source.document,value:source.document,conflict:null};
    try{
      const saved=JSON.parse(sessionStorage.getItem(cacheKey('pending.'+scope)));
      if(saved&&typeof saved.revision==='number'&&saved.value){
        if(saved.revision===source.revision)note=saved;
        else {
          const next=resolveVersion(saved,source.document,source.revision);
          note=next.conflict?{...saved,conflict:source}:{...next,conflict:null};
        }
      }
    }catch{}
    notes.set(scope,note);
    return note;
  }
  const storage={
    getItem(key){
      const scope=bookScope(key);
      if(!scope)return localStorage.getItem(cacheKey(key));
      const value=entry(scope).value;
      return value===null?null:JSON.stringify(value);
    },
    setItem(key,text){
      const scope=bookScope(key);
      if(!scope){localStorage.setItem(cacheKey(key),text);return;}
      const note=entry(scope);
      note.value=JSON.parse(text);
      persist(scope,note);
    }
  };
  function notice(text='',choice=false){
    const box=document.getElementById('account-sync-alert');
    if(!box)return;
    box.hidden=!text;
    box.querySelector('[data-account-message]').textContent=text;
    for(const button of box.querySelectorAll('button'))button.hidden=!choice;
  }
  function showConflict(){
    notice('另一台设备也改了同一条记录。其他修改会一并保留，这条想用哪一份？',true);
  }
  function payload(scope,doc){
    const note=entry(scope);
    if(note.conflict){showConflict();throw Error('unresolved notebook changes');}
    note.value=doc;
    return {bookRevision:note.revision,document:doc};
  }
  function accepted(scope,revision,doc){
    const note=entry(scope);
    note.revision=revision;note.base=jsonCopy(doc);
    persist(scope,note);
    if(window.Kazami?.bookScope===scope)notice();
  }
  function redraw(){
    if(document.querySelector('dialog[open]'))document.addEventListener('close',()=>window.Desk?.render(),{once:true,capture:true});
    else window.Desk?.render();
  }
  function reconcile(scope,remote){
    const note=entry(scope), next=resolveVersion(note,remote.document,remote.bookRevision);
    if(next.conflict){
      note.conflict={document:remote.document,revision:remote.bookRevision};
      persist(scope,note);if(window.Kazami?.bookScope===scope)showConflict();
      return false;
    }
    Object.assign(note,next,{conflict:null});persist(scope,note);redraw();
    return true;
  }
  document.addEventListener('click',ev=>{
    const button=ev.target.closest('[data-account-choice]');
    if(!button)return;
    const scope=window.Kazami.bookScope,note=entry(scope),remote=note.conflict;
    if(!remote)return;
    Object.assign(note,resolveVersion(note,remote.document,remote.revision,button.dataset.accountChoice),{conflict:null});
    persist(scope,note);notice();redraw();window.dispatchEvent(new Event('cafe-book-change'));
  });
  window.addEventListener('beforeunload',ev=>{
    if([...notes.values()].some(n=>n.conflict||!equal(n.base,n.value))){
      ev.preventDefault();ev.returnValue='';
    }
  });
  function failed(scope){
    if(window.Kazami?.bookScope!==scope)return;
    if(entry(scope).conflict)showConflict();
    else notice('这次还没和云端对上。请保留这个标签页，连接恢复后会再试。');
  }
  function healthy(scope){
    if(window.Kazami?.bookScope===scope&&!entry(scope).conflict)notice();
  }
  return {id:principal,storage,cacheKey,payload,accepted,reconcile,failed,healthy};
})();
