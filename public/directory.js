'use strict';
window.UniversityDirectory=(()=>{
  const data=SageDirectoryData;
  const schools=new Map(data.schools.map(s=>[s.id,s])), programs=new Map(data.programs.map(p=>[p.id,p]));
  const offerings=new Map([...data.offerings,...SageIntakes.offerings].map(o=>[o.id,o]));
  Object.assign(DirectoryRoutes.sources,SageIntakes.sources);
  const benchmarks=new Map([...DirectoryRoutes.benchmarks,...SageIntakes.benchmarks].map(b=>[[b.session,b.statistic,b.population].join('/'),b]));
  DirectoryRoutes.benchmarks=[...benchmarks.values()];
  for(const r of SageIntakes.routes)DirectoryRoutes.byId[r.id]=r;
  for(const [id,links] of Object.entries(SageIntakes.links)){const p=programs.get(id);if(p)p.links.push(...links);}
  function linksForYear(program,year){
    return (program?.links||[]).filter(link=>{
      const r=DirectoryRoutes.byId[link.offeringId];
      return r?.year===Number(year)&&r.month===SageIntakes.entryMonth&&r.officialStatus==='published';
    });
  }
  function exactRouteLink(link){
    return link.level!=='faculty'||DirectoryRoutes.byId[link.offeringId]?.unitKind!=='entry_class';
  }
  function reviewStatus(program,year){
    const snapshot=SageIntakes.coverage?.[year];
    const group=snapshot?.programs[program?.id];
    const check=SageIntakes.checks[year+'/'+program?.id]||snapshot?.groups[group];
    const labels={none_found:'已查校方入口，暂未见本届要项',partial:'已有部分依据，专业范围待核',documented:'已查到本届条款，详见来源',outside_scope:'已核实不适用本届核对范围',access_failed:'校方入口待复查',announced_pending:'校方尚待公布'};
    return {label:year+' 入学 · '+(labels[check?.state]||'要项待核对'),check};
  }
  const bySchool=new Map(),nameIndex=new Map();
  const typeLabels={national:'国立',public:'公立',private:'私立'};
  const extraAliases={utokyo:['东大','東大'],hokudai:['北大','北海道大'],hit:['一桥','一橋']};
  const simplify=word=>Array.from(String(word||'').normalize('NFKC'),c=>data.foldMap?.[c]??c).join('');
  const fold=word=>simplify(word).toLocaleLowerCase().replace(/[ァ-ヶ]/g,c=>String.fromCharCode(c.charCodeAt(0)-96)).replace(/[\s･・·‐‑–—_()（）/／-]+/g,'');
  const cityGroups=[['北海道','北海道'],['东北','青森 岩手 宫城 秋田 山形 福岛'],['关东','茨城 栃木 群马 埼玉 千叶 东京 神奈川'],['中部','新潟 富山 石川 福井 山梨 长野 岐阜 静冈 爱知'],['近畿','三重 滋贺 京都 大阪 兵库 奈良 和歌山'],['中国地方','鸟取 岛根 冈山 广岛 山口'],['四国','德岛 香川 爱媛 高知'],['九州・冲绳','福冈 佐贺 长崎 熊本 大分 宫崎 鹿儿岛 冲绳']];
  const regionByPref=new Map(cityGroups.flatMap(([region,names])=>names.split(' ').map(n=>[fold(n),region])));
  const regionOf=pref=>regionByPref.get(fold(pref).replace(/[都府县県]$/,''))||'';
  const schoolName=s=>s?.nameZh||s?.nameJa||'';
  const unitParts=p=>[p.faculty,p.department,p.major].filter((v,i,a)=>v&&v!=='（学科組織なし）'&&a.indexOf(v)===i);
  const majorName=p=>unitParts(p).join(' · ');
  const shortName=p=>unitParts(p).at(-1)||'专业待确认';
  const direction=p=>DisciplineBadges.category(p.field,majorName(p));
  const groupNames=new Map(data.groups.map(g=>[g.id,[g.label,...g.names].join(' ')]));
  const indexed=(...v)=>v.flat(Infinity).filter(x=>typeof x==='string'&&x).map(fold).join('|');
  const schoolText=new Map(),programText=new Map();
  for(const s of schools.values()){
    const names=[s.nameJa,s.nameZh,s.nameEn,s.reading,...(s.aliases||[]),...(extraAliases[s.id]||[])].filter(Boolean);
    for(const n of names){
      const f=fold(n);if(!nameIndex.has(f))nameIndex.set(f,s.id);else if(nameIndex.get(f)!==s.id)nameIndex.set(f,null);
    }
    const region=regionOf(s.prefecture);
    schoolText.set(s.id,indexed(names,s.prefecture,region,region==='近畿'?'关西':'',typeLabels[s.sector]));
  }
  for(const p of programs.values()){
    if(!bySchool.has(p.schoolId))bySchool.set(p.schoolId,[]);
    bySchool.get(p.schoolId).push(p);
  }
  function searchable(p){
    if(!programText.has(p.id)){
      const group=DisciplineBadges.categories.find(g=>g.id===direction(p));
      programText.set(p.id,indexed(unitParts(p),majorName(p),p.field,p.prefecture,p.city,regionOf(p.prefecture),p.aliases||[],group?.label,(p.groups||[]).map(k=>groupNames.get(k))));
    }
    return programText.get(p.id);
  }
  function search(query='',type='',category='',verified=false,year=window.Kazami?.entryYear||SageIntakes.defaultYear){
    const words=String(query).normalize('NFKC').trim().split(/[\s　,，、>＞]+/).map(fold).filter(Boolean);
    const terms=[],specified=new Set();
    for(const word of words){
      if(nameIndex.get(word)){terms.push(word);continue;}
      // Prefer the longest unambiguous school name so similarly named universities stay distinct.
      let split=false;
      for(let pos=Math.min(word.length-1,100);pos>=2;pos--){
        const schoolId=nameIndex.get(word.slice(0,pos));
        if(!schoolId)continue;
        specified.add(schoolId);
        const unit=word.slice(pos).replace(/^[的の]/,'');if(unit)terms.push(unit);
        split=true;break;
      }
      if(!split)terms.push(word);
    }
    const result=[];
    for(const s of schools.values()){
      if(type&&s.sector!==type||specified.size&&!specified.has(s.id))continue;
      const text=schoolText.get(s.id),rest=terms.filter(n=>!text.includes(n));
      const rows=bySchool.get(s.id)||[];
      const filtered=category||verified||rest.length?rows.filter(p=>(!category||direction(p)===category)&&(!verified||linksForYear(p,year).length)&&rest.every(t=>searchable(p).includes(t))):rows;
      if(!filtered.length&&(rest.length||category||verified))continue;
      const exact=terms.length===1&&nameIndex.get(terms[0])===s.id;
      result.push({school:s,programs:filtered,priority:exact?0:rest.length?3:rows.some(p=>linksForYear(p,year).length)?1:2});
    }
    return result.sort((a,b)=>a.priority-b.priority||Number(b.school.selectable)-Number(a.school.selectable));
  }
  function ref(raw,year){
    if(!raw||typeof raw.programId!=='string'||typeof raw.schoolId!=='string')return null;
    const programId=raw.programId.slice(0,95),schoolId=raw.schoolId.slice(0,95),p=programs.get(programId);
    if(p&&p.schoolId!==schoolId)return null;
    const keys=Array.isArray(raw.routes)?raw.routes:[];
    const valid=p?(year==null?p.links:linksForYear(p,year)):null;
    const routes=[...new Set(keys.filter(id=>typeof id==='string'&&id.length<=100&&(valid?valid.some(l=>l.offeringId===id):!DirectoryRoutes.byId[id]||year==null||DirectoryRoutes.byId[id].year===Number(year))))];
    if(!routes.length&&raw.followNew===true&&valid){
      const choices=[...new Set(valid.map(link=>link.offeringId))];
      if(choices.length===1&&valid.some(exactRouteLink))routes.push(choices[0]);
    }
    return {schoolId,programId,routes,followNew:raw.followNew===true};
  }
  const forSchool=s=>schools.get(s.directory?.schoolId||nameIndex.get(fold(s.name)));
  const forProgram=s=>{const p=programs.get(s.directory?.programId);return p?.schoolId===s.directory?.schoolId?p:null;};
  const groupKey=s=>forSchool(s)?.id||'manual:'+fold(s.name);
  const sector=s=>forSchool(s)?.sector||s.sector||'';
  function rankedGroups(result,book,manual=false){
    const ranked=new Map(result.ordered.map(r=>[r.school.id,r]));
    for(const r of result.pending)if(!ranked.has(r.school.id))ranked.set(r.school.id,r);
    const order=new Map(book.prefs.order.map((id,i)=>[id,i])),groups=new Map();
    for(const s of book.schools){
      const key=groupKey(s);if(!groups.has(key))groups.set(key,{key,name:schoolName(forSchool(s))||s.name,sector:sector(s),items:[],position:Infinity,score:null});
      const g=groups.get(key),r=ranked.get(s.id);
      g.items.push(r||{school:s,score:null});g.position=Math.min(g.position,order.get(s.id)??Infinity);
    }
    const compared=(a,b)=>(b.score??-1)-(a.score??-1)||a.school.faculty.localeCompare(b.school.faculty,'ja')||a.school.id.localeCompare(b.school.id);
    for(const g of groups.values()){
      g.items.sort(compared);
      const top=g.items[0];
      g.score=top.score;g.manual=manual;
      g.leaders=g.score===null?[]:g.items.filter(r=>r.score===g.score).map(r=>{
        const p=forProgram(r.school);return p?shortName(p):r.school.faculty||'登记的专业';
      });
      const counted=top.projected?result.shared:(top.rows||[]).filter(r=>r.weight&&r.score!==null);
      g.counted=counted.map(r=>r.key);
      g.weight=counted.reduce((sum,r)=>sum+result.mix.weights[r.key],0);
      g.excluded=BrewRules.dimensions.filter(r=>result.mix.weights[r.key]&&!g.counted.includes(r.key)).map(r=>r.key);
      g.missing=top.missing||[];
    }
    const list=[...groups.values()].sort((a,b)=>(manual?a.position-b.position:0)||((b.score??-1)-(a.score??-1))||a.position-b.position||a.name.localeCompare(b.name,'zh'));
    list.forEach((g,i)=>g.rank=g.score===null&&!manual?null:!manual&&i&&g.score===list[i-1].score?list[i-1].rank:i+1);
    return list;
  }
  const directoryMode=book=>book.schools.some(s=>s.directory);
  const metricKey={major:'subject_rank',school:'school_rank',load:'study_difficulty',career:'employment_authority',place:'location'};
  function facts(s){
    const p=forProgram(s);if(!p)return null;
    const fields={};
    for(const [key,metric] of Object.entries(metricKey)){
      const raw=p.scores[metric];if(!raw)continue;
      const score=raw.score_100;
      if(!Number.isFinite(score))continue;
      const refId=raw.source_id||data.scoreSources?.[raw.basis]?.[0]||data.scoreSources?.[metric]?.[0];
      const source=data.sources[refId];
      let note='';
      if(key==='major'||key==='school')note=[source?.title,raw.rank?'第 '+raw.rank+' 名':'',key==='major'?'学校在该学科领域的榜单':''].filter(Boolean).join(' · ');
      if(key==='career')note=raw.basis==='national_field_only'?'全国同领域毕业去向参考，低置信度':raw.basis?.includes('nikkei')?'雇主调查与全国领域去向':'校级评价与全国领域去向';
      if(key==='load')note='按专业方向与学制估计。分数越高，预计课业越重。'+(raw.confidence==='low'?' 这项估计的把握较低。':'');
      if(key==='place')note=[p.prefecture,p.city,'城市服务与实习可达性参考'].filter(Boolean).join(' · ');
      fields[key]={value:String(score),rawScore:score,directory:true,region:regionOf(p.prefecture),source:raw.url||source?.url||'',origin:'2027 全国资料库',note,rank:raw.rank||''};
    }
    return {fields,campus:[p.prefecture,p.city].filter(Boolean).join(' · '),workloadNote:'',workloadSource:''};
  }
  function metric(key,r){
    const v=r.rawScore;
    if(key==='load')return BrewRules.workloadMetric(v);
    if(!Number.isFinite(v))return {score:null,display:'待补资料'};
    return {score:v,display:v+' / 100'+(key==='place'?' · 区位参考':'')};
  }
  return {data,schools,programs,offerings,bySchool,fold,ref,linksForYear,exactRouteLink,reviewStatus,forSchool,forProgram,schoolName,majorName,shortName,direction,groupKey,sector,typeLabels,search,searchable,rankedGroups,directoryMode,facts,metric};
})();
