import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';
import test from 'node:test';

const source=readFileSync(new URL('../public/account-sync.js',import.meta.url),'utf8');
const scope='personal.2028',key='kazami-academy.v1.'+scope;
const book=tasks=>({version:1,entryYear:2028,schools:[],exams:[],tasks,prefs:{}});
const task=(id,title)=>({id,title});
function store(){
  const data=new Map();
  return {getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};
}
function client(id,head,{drafts=store(),prefs=store()}={}){
  const events=new Map();
  const doc={getElementById:k=>k==='cafe-account-data'?{textContent:JSON.stringify({id,books:{[scope]:head}})}:null,
    addEventListener:(name,fn)=>events.set(name,fn),querySelector:sel=>sel.startsWith('meta')?{content:id}:null};
  const window={Kazami:{bookScope:scope},Desk:{render(){}},addEventListener(){},dispatchEvent(){}};
  runInNewContext(source,{window,document:doc,localStorage:prefs,sessionStorage:drafts,structuredClone,location:{reload(){}},Event});
  return {api:window.CafeAccount,choose:side=>events.get('click')({target:{closest:()=>({dataset:{accountChoice:side}})}})};
}
test('two devices retain independent edits and deletions in the same notebook',()=>{
  const original=book([task('one','复习'),task('two','面试')]);
  const {api}=client('reader',{revision:1,document:original});
  const local=book([task('one','日语复习')]);
  api.storage.setItem(key,JSON.stringify(local));
  const remote=book([...original.tasks,task('three','报名')]);
  assert.equal(api.reconcile(scope,{bookRevision:2,document:remote}),true);
  assert.deepEqual(JSON.parse(api.storage.getItem(key)).tasks,[task('one','日语复习'),task('three','报名')]);
  assert.equal(api.payload(scope,JSON.parse(api.storage.getItem(key))).bookRevision,2);
});
test('overlapping edits keep drafts across a refresh and ask which field to keep',()=>{
  const drafts=store(),prefs=store(),original=book([task('one','温习')]);
  const a=client('a',{revision:1,document:original},{drafts,prefs}).api;
  a.storage.setItem(key,JSON.stringify(book([task('one','练听力')])));
  const other=book([task('one','读日语'),task('two','复习')]);
  assert.equal(a.reconcile(scope,{bookRevision:2,document:other}),false);
  assert.throws(()=>a.payload(scope,original));
  const after=client('a',{revision:2,document:other},{drafts,prefs});
  assert.throws(()=>after.api.payload(scope,original));
  after.choose('local');
  assert.deepEqual(JSON.parse(after.api.storage.getItem(key)).tasks,[task('one','练听力'),task('two','复习')]);
  const b=client('b',{revision:0,document:null},{drafts,prefs}).api;
  assert.equal(b.storage.getItem(key),null);
});
test('an acknowledgement in flight preserves subsequent edits',()=>{
  const original=book([task('a','旧任务')]),next=book([task('a','新任务')]);
  const {api}=client('owner',{revision:3,document:original});
  const drafts=book([task('a','又一次编辑')]);
  api.payload(scope,next);api.storage.setItem(key,JSON.stringify(drafts));api.accepted(scope,4,next);
  assert.deepEqual(JSON.parse(api.storage.getItem(key)),drafts);
  assert.equal(api.payload(scope,drafts).bookRevision,4);
});
