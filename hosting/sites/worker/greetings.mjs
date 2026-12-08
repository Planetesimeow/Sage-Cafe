// All model context comes from the café's authored scenes.
import '../public/island-scenes.js';

export const periods = new Map(globalThis.IslandScenes.map(period => [period.id, period]));
const voice = `你是栞（しおり），小浮空岛鼠尾草咖啡厅的鹿角店员。你爱读书，也亲手磨豆、收信，会把身边一点有趣的小事说给熟客听。用第一人称说自然亲切的中文，像看见一个认识的人走过来。你可以递个东西、留个座位、请对方听一声或一起看看，偶尔有一点好奇或小玩笑。说出口的东西必须与这一刻的地点和手上的事相配。语气像招呼熟人，例如「借我一只手？这本太厚了。」但不要照搬示例。开口是对人说话，别把角色正在做的动作念给客人听。不要叙述表情动作，不写旁白、舞台指示、金句、励志话、比喻、排比、对仗，别给风、光、书页、咖啡配台词。不要猜来客的生活，不讲分数、录取、截止日、练习任务或发光的鼠尾草。不同开头、不同说话方式，每个动作里的三句是三个独立备选，不是接续的对话。三句可以分别是给熟客让个位置、请对方一起做一件小事、聊个刚发现的细节。按场景挑，开头要各不相同。每句只说一件事，约8至24个中文字，口语标点收尾。只输出JSON对象。\n同时为首页写两条独立的场景描述，每条十二至四十字，用该地点的声音、气味、光线或物件写出不同细节。每条都能单独放在标题下，也适合所有人物动作。格式 {"poses":[["第一句。","第二句。","第三句。"],["……"],["……"]],"descriptions":["……","……"]}。poses按给定动作顺序，每个动作三句。禁用示例里的省略号占位。不要改写已经说过的话。`;
const strip = text => text.normalize('NFKC').replace(/[^\p{L}\p{N}]/gu,'');
const grams = text => new Set(Array.from({length:Math.max(0,text.length-1)},(_,i)=>text.slice(i,i+2)));
function similar(a,b) {
  if (a===b) return true;
  const x=grams(a), y=grams(b);
  let common=0;
  for (const part of x) if (y.has(part)) common++;
  return 2*common/(x.size+y.size)>.64;
}
function cleanLines(lines,seen,limit,maxLength) {
  const clean=[];
  if (!Array.isArray(lines)) return clean;
  for (const input of lines.slice(0,6)) {
    if (typeof input!=='string') continue;
    const text=input.trim().normalize('NFC');
    if (text.length<6 || text.length>maxLength || !/^[\p{Script=Han}，。！？、：；…「」『』—]+[。！？]$/u.test(text)) continue;
    if (/录取|必胜|上岸|截止|出愿|分数|成绩|面试|考试|打卡|考生|好运|幸运|发光|指引|固定台词|第一句|第二句|第三句|我侧过身|我凑近闻了闻|我双手|像在呼吸|借我一只手|助手|主人|亲爱的|欢迎光临|欢迎来到|知识与智慧/.test(text)) continue;
    const key=strip(text);
    if (seen.some(other=>similar(other,key))) continue;
    clean.push(text); seen.push(key);
    if (clean.length===limit) break;
  }
  return clean;
}
export function cleanBatch(raw, period, previous=[]) {
  if (!Array.isArray(raw) || raw.length!==period.states.length) return null;
  const seen=[...period.states.flatMap(s=>[s.line,s.reply]),...previous.flat()].filter(x=>typeof x==='string').map(strip);
  const poses=raw.map(lines=>cleanLines(lines,seen,3,32));
  return poses.every(group=>group.length>0) ? poses : null;
}
export async function generateBatch(period, key, previous={}, call=fetch) {
  const prompt={时段:period.name,地点:period.place,动作:period.states.map(s=>s.name),上一次的招呼:previous.poses||[],场景:period.scenery,上一次的场景描述:previous.descriptions||[]};
  const response=await call('https://api.deepseek.com/chat/completions',{
    method:'POST',redirect:'manual',signal:AbortSignal.timeout(18000),
    headers:{'Authorization':'Bearer '+key,'Content-Type':'application/json'},
    body:JSON.stringify({model:'deepseek-flash',thinking:{type:'disabled'},temperature:0.95,max_tokens:1000,
      response_format:{type:'json_object'},messages:[{role:'system',content:voice},{role:'user',content:JSON.stringify(prompt)}]})
  });
  if (!response.ok) throw new Error('provider status '+response.status);
  const choice=(await response.json()).choices?.[0];
  if (choice?.finish_reason!=='stop') throw new Error('incomplete generation');
  const raw=JSON.parse(choice.message.content);
  const poses=cleanBatch(raw.poses,period,previous.poses);
  if (!poses) throw new Error('incomplete greeting batch');
  const seen=[period.description,...(previous.descriptions||[]),...poses.flat()].map(strip);
  return {poses,descriptions:cleanLines(raw.descriptions,seen,2,48)};
}
const tokyoDay = new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Tokyo',year:'numeric',month:'2-digit',day:'2-digit'});
function reply(data,status=200) {
  return Response.json(data,{status,headers:{'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'}});
}
export async function serveGreetings(request,env,periodId,generate=generateBatch,now=new Date()) {
  if (request.method!=='POST') return new Response(null,{status:405,headers:{Allow:'POST'}});
  const origin=request.headers.get('Origin');
  if ((origin && origin!==new URL(request.url).origin) || request.headers.get('Sec-Fetch-Site')==='cross-site' || !request.headers.get('oai-authenticated-user-id')) return reply({},403);
  const period=periods.get(periodId);
  if (!period) return reply({},404);
  if (!env.DB || !env.DEEPSEEK_API_KEY) return reply({},503);
  const day=tokyoDay.format(now);
  const retrieve=()=>env.DB.prepare('SELECT batch_day, lines FROM shiori_greetings WHERE period=?').bind(periodId).first();
  function stored(row) {
    const batch=row?.lines ? JSON.parse(row.lines) : {};
    return Array.isArray(batch) ? {poses:batch} : batch;
  }
  const output=row=>row?.lines ? reply({period:periodId,day:row.batch_day,...stored(row)}) : reply({},503);
  try {
    // One shared attempt per period and Tokyo day, including concurrent calls and failures.
    const claim=await env.DB.prepare(`INSERT INTO shiori_greetings(period,attempt_day) VALUES(?,?)
      ON CONFLICT(period) DO UPDATE SET attempt_day=excluded.attempt_day
      WHERE shiori_greetings.attempt_day < excluded.attempt_day`).bind(periodId,day).run();
    const previous=await retrieve();
    if (!claim.meta.changes) return output(previous);
    try {
      const batch=await generate(period,env.DEEPSEEK_API_KEY,stored(previous));
      const updated=await env.DB.prepare('UPDATE shiori_greetings SET batch_day=?, lines=? WHERE period=? AND attempt_day=?')
        .bind(day,JSON.stringify(batch),periodId,day).run();
      return updated.meta.changes ? reply({period:periodId,day,...batch}) : output(await retrieve());
    } catch (error) {
      const reason=/^(?:provider status [0-9]{3}|incomplete generation|incomplete greeting batch)$/.test(error?.message)
        ? error.message : ['TimeoutError','AbortError','SyntaxError'].includes(error?.name) ? error.name : 'provider unavailable';
      console.warn('shiori-greetings',periodId,reason);
      return output(previous);
    }
  } catch { return reply({},503); }
}
