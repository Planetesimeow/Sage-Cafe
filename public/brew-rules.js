'use strict';
window.BrewRules=(()=>{
  const dimensions=[
    {key:'major',label:'专业排名',short:'专业',color:'#77627c'},
    {key:'school',label:'学校排名',short:'学校',color:'#70604c'},
    {key:'load',label:'课业轻松度',short:'课业轻松度',factLabel:'入学后课业负担',color:'#758563'},
    {key:'career',label:'就业市场认可度',short:'就业',color:'#a76e43'},
    {key:'place',label:'学校地理位置',short:'地点',color:'#ad826c'}
  ];
  const keys=dimensions.map(d=>d.key);
  const regions=['北海道','东北','关东','中部','近畿','中国地方','四国','九州・冲绳'];
  const levels=['很轻','较轻','适中','较重','很重'];
  const workloadEstimates=[35,50,65,80,95];
  const start={major:30,school:20,load:15,career:20,place:15};
  function apportion(weights,total,which=keys){
    const sum=which.reduce((n,k)=>n+weights[k],0);
    const parts=which.map((k,i)=>{const exact=sum?weights[k]*total/sum:total/which.length;return {k,i,n:Math.floor(exact),rest:exact%1};});
    const left=total-parts.reduce((n,p)=>n+p.n,0);
    parts.sort((a,b)=>b.rest-a.rest||a.i-b.i).slice(0,left).forEach(p=>p.n++);
    return Object.fromEntries(parts.map(p=>[p.k,p.n]));
  }
  function recipe(raw={}){
    raw=raw||{};
    const w=raw.weights||{};
    const valid=keys.every(k=>typeof w[k]==='number'&&Number.isFinite(w[k])&&w[k]>=0&&w[k]<=100)&&keys.some(k=>w[k]>0);
    return {weights:valid?apportion(w,100):{...start},
      locks:keys.filter(k=>Array.isArray(raw.locks)&&raw.locks.includes(k)),active:raw.active===true};
  }
  function adjust(weights,key,value,locks=[]){
    if(!keys.includes(key)||locks.includes(key)||!Number.isFinite(Number(value)))return {...weights};
    const free=keys.filter(k=>k!==key&&!locks.includes(k));
    if(!free.length)return {...weights};
    const room=100-keys.filter(k=>locks.includes(k)).reduce((sum,k)=>sum+weights[k],0);
    const n=Math.max(0,Math.min(room,Math.round(Number(value))));
    return {...weights,...apportion(weights,room-n,free),[key]:n};
  }
  const text=(v,max=180)=>typeof v==='string'?v.trim().slice(0,max):'';
  const cleanName=v=>text(v).normalize('NFKC').toLowerCase().replace(/[\s・·\/\-–—]/g,'');
  function byName(entries){
    const indexed=new Map();
    for(const r of entries){
      for(const n of new Set([r.university,...r.aliases].map(cleanName))){
        if(!indexed.has(n))indexed.set(n,[]);
        indexed.get(n).push(r);
      }
    }
    return indexed;
  }
  const programs=byName(SageSchoolLibrary),institutions=byName(SageUniversityIndex);
  function safeUrl(v){try{const u=new URL(v);return ['https:','http:'].includes(u.protocol)?u.href:'';}catch{return '';}}
  function rankParts(value){
    const cleaned=String(value??'').normalize('NFKC').trim();
    const open=cleaned.match(/^(\d{1,5})\s*\+$/);
    if(open)return Number(open[1])>0&&Number(open[1])<=10000?{lo:Number(open[1]),hi:null}:null;
    const match=cleaned.match(/^(?:=|并列)?\s*(\d{1,5})(?:\s*[-–—~至]\s*(\d{1,5}))?\s*名?$/);
    if(!match)return null;
    const lo=Number(match[1]),hi=Number(match[2]||match[1]);
    return lo>0&&hi>=lo&&hi<=10000?{lo,hi}:null;
  }
  function validValue(key,value){
    const v=String(value??'').trim();if(!v)return false;
    if(key==='major'||key==='school')return !!rankParts(v);
    if(key==='place')return regions.includes(v);
    if(key==='load')return /^[1-5]$/.test(v);
    return /^\d+(?:\.\d+)?$/.test(v)&&Number(v)>=0&&Number(v)<=100;
  }
  function notes(raw){
    const out={};
    for(const key of keys){
      const r=raw?.[key];
      if(!r||!validValue(key,r.value))continue;
      out[key]={value:String(r.value).trim().slice(0,35),source:safeUrl(r.source),note:text(r.note),basis:key==='career'&&r.basis==='personal'?'personal':'reference'};
    }
    return out;
  }
  function sameIdentity(old,next){
    if(cleanName(old.name)!==cleanName(next.name))return {};
    const current=notes(old.brew);
    if(cleanName(old.faculty)!==cleanName(next.faculty)){delete current.major;delete current.load;delete current.place;}
    return current;
  }
  function reference(s){
    const catalog=window.UniversityDirectory?.facts(s);
    if(catalog)return catalog;
    const name=cleanName(s.name),faculty=cleanName(s.faculty);
    const named=programs.get(name)||[],general=institutions.get(name)?.[0];
    const subjectMatches=named.filter(r=>[r.faculty,...r.facultyAliases].some(n=>cleanName(n)===faculty));
    const matched=subjectMatches.length===1?subjectMatches[0]:null;
    const university=matched||named[0],fields={};
    function take(k,v,note){
      if(v&&validValue(k,v.value))fields[k]={value:String(v.value),source:safeUrl(v.source),origin:'资料库',note:[v.edition,note].filter(Boolean).join(' · ')};
    }
    if(university){
      const institutionRank=university.schoolRank||named.find(r=>r.schoolRank)?.schoolRank;
      const employer=university.employer||named.find(r=>r.employer)?.employer;
      take('school',institutionRank,'世界大学综合排名');take('career',employer,'院校雇主声誉');
    }
    if(general){
      const source='https://magazine.qs.com/qs-insights-magazine-30/qs-world-university-rankings-2026';
      const record=value=>({value,source,edition:'QS 世界大学排名 2026'});
      if(!fields.school)take('school',record(general.rank),'世界大学综合排名');
      if(!fields.career)take('career',record(general.employer),'院校雇主声誉');
    }
    if(matched){
      take('major',matched.majorRank,matched.majorRank?.subject);
      if(regions.includes(matched.region))fields.place={value:matched.region,source:safeUrl(matched.locationSource),origin:'资料库',note:matched.campus||'对应学部校区'};
    }
    return {fields,campus:matched?.campus||'',workloadNote:matched?.workloadNote||'',workloadSource:safeUrl(matched?.workloadSource)};
  }
  function profile(s,demo){
    const base=reference(s,demo),fields={...base.fields};
    for(const [key,r] of Object.entries(notes(s.brew))){
      // A region note for the same campus still uses the catalogue's location score.
      if(key==='place'&&base.fields.place?.directory&&base.fields.place.region===r.value)continue;
      fields[key]={...r,origin:key==='load'||(key==='career'&&r.basis==='personal')?'个人判断':'手帐录入'};
    }
    return {...base,fields};
  }
  function workloadMetric(burden,level=''){
    if(!Number.isFinite(burden))return {score:null,display:'待补资料'};
    const score=100-burden;
    return {score,display:score+' / 100 · '+(level?level+'，':'')+'预估负担 '+burden+' / 100'};
  }
  function evaluate(s,mix,demo){
    const profileData=profile(s,demo);
    let points=0,coverage=0;
    const rows=dimensions.map(d=>{
      const k=d.key,record=profileData.fields[k],v=record?.value,w=mix.weights[k];
      let score=null,display='待补资料';
      if(record?.directory){({score,display}=UniversityDirectory.metric(k,record));}
      else if(record){
        if(k==='major'||k==='school'){
          const r=rankParts(v);
          if(r.hi===null)display=r.lo+' 名及以后 · 待可比名次';
          else{
            score=10000/(99+(r.lo+r.hi)/2);
            display=r.lo===r.hi?(/^(=|并列)/.test(v)?'并列第 ':'第 ')+r.lo+' 名':'第 '+r.lo+'–'+r.hi+' 名（取中点）';
          }
        }
        if(k==='load'){
          const index=Number(v)-1;
          ({score,display}=workloadMetric(workloadEstimates[index],levels[index]));
        }
        if(k==='career'){score=Number(v);display=v+' / 100';}
        if(k==='place')display=v+' · 区位分待补';
      }
      const contribution=score===null?null:score*w/100;
      if(score!==null){points+=contribution;coverage+=w;}
      return {...d,record,display,weight:w,score,contribution};
    });
    return {school:s,rows,coverage,points,score:coverage===100?Number(points.toFixed(1)):null,
      missing:rows.filter(r=>r.weight>0&&r.score===null).map(r=>r.label)};
  }
  function ranking(book,raw=book.prefs.brew,demo=false){
    const mix=recipe(raw),manual=new Map(book.prefs.order.map((id,i)=>[id,i]));
    const rows=book.schools.map(s=>evaluate(s,mix,demo));
    const stable=(a,b)=>(manual.get(a.school.id)??1e8)-(manual.get(b.school.id)??1e8)||a.school.name.localeCompare(b.school.name,'zh-CN')||a.school.id.localeCompare(b.school.id);
    function place(list){
      list.sort((a,b)=>b.score-a.score||stable(a,b));
      list.forEach((v,i)=>v.rank=i&&v.score===list[i-1].score?list[i-1].rank:i+1);
      return list;
    }
    const ready=place(rows.filter(x=>x.score!==null));
    const pending=rows.filter(x=>x.score===null).sort((a,b)=>b.coverage-a.coverage||stable(a,b));
    const observed=r=>r.weight>0&&r.record&&r.score!==null;
    const nationwide=book.schools.some(s=>s.directory);
    const comparable=nationwide&&pending.length?rows.filter(x=>x.rows.some(observed)):ready.length?[]:pending.filter(x=>x.rows.some(observed));
    const shared=comparable.length?dimensions.filter(d=>comparable.every(x=>x.rows.some(r=>r.key===d.key&&observed(r)))):[];
    const sharedWeight=shared.reduce((n,d)=>n+mix.weights[d.key],0);
    const projected=sharedWeight?place(comparable.map(x=>{
      const sum=x.rows.filter(r=>shared.some(d=>d.key===r.key)).reduce((n,r)=>n+r.contribution,0);
      return {...x,projected:true,score:Number((sum*100/sharedWeight).toFixed(1))};
    })):[];
    return {mix,ready,pending,shared,sharedWeight,projected,ordered:projected.length?projected:ready};
  }
  return {dimensions,keys,regions,levels,recipe,adjust,rankParts,validValue,notes,sameIdentity,safeUrl,reference,profile,workloadMetric,ranking};
})();
