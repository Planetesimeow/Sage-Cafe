import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import test from 'node:test';
import {createContext, runInContext} from 'node:vm';

const context=createContext({URL});
context.window=context;
for(const file of ['directory-data.js','directory-routes.js','intake-data.js','directory.js','brew-catalog.js','brew-rules.js']){
  runInContext(readFileSync(new URL('../public/'+file,import.meta.url),'utf8'),context,{filename:file});
}
const {UniversityDirectory:directory,BrewRules:rules}=context;

function wish(name,faculty,department){
  const school=[...directory.schools.values()].find(s=>s.nameJa===name);
  const program=directory.bySchool.get(school.id).find(p=>p.faculty===faculty&&p.department===department&&p.selectable);
  return {id:program.id,name,faculty:directory.majorName(program),directory:{schoolId:school.id,programId:program.id,routes:[]}};
}
const tohokuGakuin=wish('東北学院大学','経済学部','経済学科');
const otaru=wish('小樽商科大学','商学部','経済学科');
const wasedaEcon=wish('早稲田大学','政治経済学部','経済学科');
const wasedaPolitics=wish('早稲田大学','政治経済学部','政治学科');
const schoolOnly={major:0,school:100,load:0,career:0,place:0};

function rank(schools,weights){
  const book={schools,prefs:{order:schools.map(s=>s.id),brew:{weights}}};
  const result=rules.ranking(book);
  return {result,groups:directory.rankedGroups(result,book)};
}

test('adding and removing a wish with missing ranks preserves the other scores and their relative order',()=>{
  const original=[wasedaEcon,tohokuGakuin];
  const before=rank(original).result.ordered;
  const added=rank([otaru,...original]).result.ordered;
  const after=rank(original).result.ordered;
  assert.deepEqual(added.filter(r=>r.school!==otaru).map(r=>[r.school.id,r.score]),before.map(r=>[r.school.id,r.score]));
  assert.deepEqual(after.map(r=>r.score),before.map(r=>r.score));
  const published=added.find(r=>r.school===tohokuGakuin),unpublished=added.find(r=>r.school===otaru);
  assert.equal(published.rows.find(r=>r.key==='school').contribution,7.6);
  assert.equal(unpublished.rows.find(r=>r.key==='school').score,null);
  assert.equal(unpublished.coverage,50);
  assert.equal(published.score,39.5);
  assert.equal(unpublished.score,34.2);
  assert.ok(published.rank<unpublished.rank);
});

test('a recipe entirely on school rank distinguishes an unknown rank from a scored wish',()=>{
  const {result,groups}=rank([otaru,tohokuGakuin],schoolOnly);
  assert.equal(result.ordered.length,1);
  assert.equal(result.ordered[0].score,38);
  assert.equal(result.pending[0].score,null);
  assert.equal(groups[0].rank,1);
  assert.equal(groups[1].rank,null);
  assert.match(directory.facts(otaru).fields.school.note,/尚无可核验/);
  const unmapped=wish('弘前大学','理工学部','地球環境防災学科');
  assert.match(directory.facts(unmapped).fields.major.note,/尚未匹配/);
});

test('one university takes its best selected program and keeps tied leaders',()=>{
  const wishes=[otaru,wasedaEcon,wasedaPolitics];
  const mixed=rank(wishes);
  const group=mixed.groups.find(g=>g.items.some(r=>r.school===wasedaEcon));
  assert.equal(group.score,Math.max(...group.items.map(r=>r.score)));
  assert.equal(group.items[0].school,wasedaPolitics);
  const tied=rank(wishes,schoolOnly).groups[0];
  assert.equal(tied.leaders.length,2);
  assert.equal(tied.coverage,100);
});

test('personal rank evidence fills only that wish, and a measured zero still has coverage',()=>{
  const own={...otaru,brew:{school:{value:'51–100'}}};
  const {result}=rank([own,tohokuGakuin],schoolOnly);
  const filled=result.ordered.find(r=>r.school===own);
  assert.equal(filled.score,Number((10000/(99+75.5)).toFixed(1)));
  assert.equal(filled.coverage,100);
  const zero={...otaru,brew:{career:{basis:'personal',value:'0'}}};
  const onlyCareer={...schoolOnly,school:0,career:100};
  assert.equal(rank([zero],onlyCareer).result.ordered[0].score,0);
  const openRank={...otaru,brew:{school:{value:'1001+'}}};
  assert.equal(rank([openRank],schoolOnly).result.pending[0].score,null);
});
