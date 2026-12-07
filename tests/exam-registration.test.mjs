import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

const files=name=>readFileSync(new URL('../public/'+name,import.meta.url),'utf8');
function setup(){
  const book={exams:[],prefs:{toeflRegion:'jp',examChoices:{}}};
  const world={window:{addEventListener(){}},document:{addEventListener(){}},setInterval(){},
    KazamiUI:{esc:String,action(){},icon(){}},Kazami:{read:()=>book,dateLabel:s=>s,
      dayDelta:(a,b)=>(Date.parse(a)-Date.parse(b))/86400000}};
  runInNewContext(files('exam-calendar-seed.js'),world);
  runInNewContext(files('exam-registration.js'),world);
  return {api:world.window.ExamRegistration,book,world};
}
test('an exam review wakes the active handbook and retries a missed refresh without duplicating it',async()=>{
  const {api,world,book}=setup(), id='eju-jp-2027-1';
  const source=world.window.ExamCalendarSeed.feeds;
  const row=api.lookup(id),booked={id:'record',officialId:id,type:'EJU',phase:'已报名',date:row.date};
  book.exams=[booked];
  let clock=20000,calls=0,edition=structuredClone(source),fail=false;
  world.Date=class extends Date{static now(){return clock;}};
  world.Event=Event;
  world.window.dispatchEvent=()=>{};
  world.document.querySelector=selector=>selector.startsWith('meta')?{}:null;
  world.fetch=async()=>{calls++;return {ok:!fail,json:async()=>({version:1,feeds:edition})};};
  edition['eju-jp'].rows[0].reviewPending=true;
  await api.syncReview('pending');
  assert.equal(api.events(book).length,0);
  clock+=15000;fail=true;
  await api.syncReview('decided');
  assert.equal(api.events(book).length,0);
  clock+=15000;fail=false;edition=structuredClone(source);
  await api.syncReview('decided');
  assert.equal(api.events(book)[0].examRecordId,'record');
  clock+=15000;await api.syncReview('decided');
  assert.equal(calls,3);
});
test('only confirmed attendance reaches the island calendar, including booked foreign and historical sessions',()=>{
  const {api,book}=setup(),id='toefl-cn-2027-01-09-pm';
  const rows=()=>Array.from(api.events(book));
  book.prefs.toeflRegion='cn';
  assert.deepEqual(rows(),[]);
  assert.equal(api.lookup(id).date,'2027-01-09');
  book.prefs.examChoices[id]={date:'2027-01-09',status:'watch'};
  book.exams=[{id:'x',officialId:id,type:'TOEFL',phase:'计划报考',date:'2027-01-09'}];
  assert.deepEqual(rows(),[]);
  book.prefs.toeflRegion='jp';
  book.exams[0].phase='已报名';
  const attend=rows();
  assert.equal(attend.length,1);assert.equal(attend[0].id,id);assert.match(attend[0].title,/参加/);
  assert.equal(attend[0].examRecordId,'x');
  assert(!attend.some(e=>e.id.endsWith('-am')||e.due!==book.exams[0].date));
  book.exams[0].phase='已出分';assert.equal(rows().length,1);
  book.exams[0].phase='计划报考';assert.deepEqual(rows(),[]);
  book.exams=[];assert.deepEqual(rows(),[]);
});
test('cutoffs change at midnight Beijing and 17:00 Tokyo; left-unpublished N1 creates no dates',()=>{
  const {api,book}=setup(), cn=api.lookup('toefl-cn-2027-01-09-am');
  assert.equal(api.registrationState(cn,Date.parse('2027-01-01T23:59:59+08:00')),'报名时段内');
  assert.equal(api.registrationState(cn,Date.parse('2027-01-02T00:00:00+08:00')),'逾期报名时段');
  assert.equal(api.registrationState(cn,Date.parse('2027-01-07T00:00:00+08:00')),'报名已截止');
  const eju=api.lookup('eju-jp-2027-1');
  assert.equal(api.registrationState(eju,Date.parse('2027-03-11T16:59:59+09:00')),'报名时段内');
  assert.equal(api.registrationState(eju,Date.parse('2027-03-11T17:00:00+09:00')),'报名已截止');
  assert(!api.events(book).some(e=>e.id.startsWith('jlpt-jp-2027')));
  assert.equal(api.lookup('jlpt-jp-2026-2').close,'2026-08-31');
});
test('a nearer reminder follows a chosen session and ends after recording registration',()=>{
  const {api,book}=setup(), row=api.lookup('toefl-cn-2027-01-09-pm'), now=Date.parse('2027-01-05T12:00:00+08:00');
  book.prefs.examChoices[row.id]={date:row.date,status:'watch'};
  assert.equal(api.reminder(book,now).row.id,row.id);
  book.exams.push({id:'x',officialId:row.id,type:'TOEFL',phase:'已报名',date:row.date});
  assert.doesNotMatch(api.reminder(book,now)?.words||'',/报名/);
  assert.match(api.reminder(book,Date.parse('2027-01-08T12:00:00+08:00')).words,/准考证/);
});
test('the daily note and calendar use the same registration, including conflicting dates and withdrawal',()=>{
  const {api,book,world}=setup(), id='toefl-cn-2027-01-09-pm';
  Object.assign(world,{ExamRegistration:api,DirectorySchedule:{events:()=>[]},CafePractice:{labels:{},preference:()=>({})}});
  Object.assign(book,{entryYear:2028,schools:[],tasks:[]});
  runInNewContext(files('cafe-handbook.js'),world);
  const snap=()=>world.window.CafeHandbook.projection(book);
  book.prefs.examChoices[id]={status:'booked'};
  assert.equal(snap().examChoices.length,0);
  book.exams.push({id:'saved',type:'TOEFL',officialId:id,date:'2027-01-09',phase:'已报名'});
  assert.equal(snap().examChoices[0].status,'booked');
  assert.equal(snap().tasks.length,0);
  book.exams[0].date='2027-01-10';
  assert.equal(snap().examChoices.length,0);
  assert.match(snap().tasks[0].title,/核对.*准考证/);
  assert.equal(snap().tasks[0].due,'2027-01-10');
  book.exams[0].phase='计划报考';
  assert.equal(snap().tasks.length,0);
});
