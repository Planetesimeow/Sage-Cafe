import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {runInNewContext} from 'node:vm';

const page={window:{},KazamiUI:{},document:{querySelector:()=>null,addEventListener(){}}};
runInNewContext(readFileSync(new URL('../public/blackboard-practice.js',import.meta.url),'utf8'),page);
const today='2026-12-01';
const scores=(exams,subject)=>JSON.parse(JSON.stringify(page.window.CafePractice.scores(exams,subject,today)));
const scored={phase:'已出分',date:'2026-06-03'};

test('EJU reading and general studies pass their own scores and keep the Japanese total separate',()=>{
  const exams=[{...scored,type:'EJU',readingScore:'151',scores:{日本语:'341',综合科目:'113'}}];
  assert.deepEqual(scores(exams,'eju').map(s=>[s.scale,s.value]),[['eju-reading-200',151],['eju-japanese-400',341]]);
  assert.deepEqual(scores(exams,'eju-general').map(s=>[s.scale,s.value]),[['eju-general-200',113]]);
});

test('section and total may come from different tests at their original TOEFL scale',()=>{
  const exams=[{...scored,type:'TOEFL',scale:'0–120',readingScore:'26',score:'101'},
    {...scored,type:'TOEFL',date:'2026-10-15',scale:'1–6',score:'5.5'},
    {...scored,type:'TOEFL',date:'2027-01-05',scale:'1–6',readingScore:'6'},
    {...scored,type:'TOEFL',date:'2026-11-15',phase:'已报考',scale:'1–6',readingScore:'4.5'}];
  assert.deepEqual(scores(exams,'toefl'),[{scale:'toefl-overall-6',value:5.5,date:'2026-10-15'},
    {scale:'toefl-reading-30',value:26,date:'2026-06-03'}]);
});

test('missing dates and invalid sections are omitted, and an actual zero is a score',()=>{
  const exams=[{...scored,type:'EJU',readingScore:'0',scores:{综合科目:'0'}},
    {...scored,type:'EJU',date:'',readingScore:'180'},
    {...scored,type:'EJU',date:'2026-11-01',readingScore:'300',scores:{日本语:'320'}}];
  assert.deepEqual(scores(exams,'eju').map(s=>[s.scale,s.value]),[['eju-japanese-400',320],['eju-reading-200',0]]);
  assert.equal(scores(exams,'eju-general')[0].value,0);
  assert.deepEqual(scores(exams,'toefl'),[]);
});
