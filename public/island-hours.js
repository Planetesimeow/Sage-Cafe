'use strict';

window.IslandHours = (() => {
  const periods = window.IslandScenes;

  const byId = new Map(periods.map(period => [period.id, period]));
  const dayMinutes = 24 * 60;
  const clockLabel = minutes => String(Math.floor(minutes / 60)).padStart(2,'0') + ':' + String(minutes % 60).padStart(2,'0');
  periods.forEach((period,i) => {
    const end = periods[(i + 1) % periods.length].start;
    period.duration = (end - period.start + dayMinutes) % dayMinutes;
    period.range = clockLabel(period.start) + '–' + clockLabel(end);
  });

  const storageKey = 'sage-cafe.island-hours.v1';
  const tokyo = new Intl.DateTimeFormat('en-GB', {
    timeZone:'Asia/Tokyo', year:'numeric', month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit', hourCycle:'h23'
  });
  let manual = null, autoPose = null, idlePose = null;

  function restore() {
    manual = null;
    autoPose = null;
    idlePose = null;
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey));
      const period = byId.get(saved?.period);
      if (period) manual = {period:period.id, index:Number.isInteger(saved.index) && period.states[saved.index] ? saved.index : 0};
    } catch {}
  }

  function remember() {
    if(window.Kazami?.rehearsing)return;
    try {
      if (manual) localStorage.setItem(storageKey,JSON.stringify(manual));
      else localStorage.removeItem(storageKey);
    } catch {}
  }

  function view(date = new Date()) {
    const parts = Object.fromEntries(tokyo.formatToParts(date).map(part => [part.type,part.value]));
    const minute = Number(parts.hour) * 60 + Number(parts.minute);
    let real = periods[periods.length - 1];
    for (const period of periods) {
      if (minute < period.start) break;
      real = period;
    }
    const elapsed = (minute - real.start + dayMinutes) % dayMinutes;
    const natural = Math.floor(elapsed * real.states.length / real.duration);
    const segment = (Math.floor(date.getTime() / 60000) - elapsed) + '/' + natural;
    const period = manual ? byId.get(manual.period) : real;
    const scope=manual?'manual/'+manual.period+'/'+manual.index:segment;
    const base = manual ? manual.index : autoPose?.segment === segment ? autoPose.index : natural;
    const index = idlePose?.scope===scope ? idlePose.index : base;
    return {period, index, state:period.states[index], follows:!manual, segment,scope,
      date:parts.year + '-' + parts.month + '-' + parts.day, time:parts.hour + ':' + parts.minute};
  }

  function choose(id) {
    if (!byId.has(id)) return;
    const now = view();
    manual = {period:id, index:now.period.id === id ? now.index : 0};
    autoPose = null;
    idlePose = null;
    remember();
  }

  function toggleFollow() {
    if (!manual) { choose(view().period.id); return; }
    manual = null;
    autoPose = null;
    idlePose = null;
    remember();
  }

  function nextState(random=false) {
    const now = view();
    const count=now.period.states.length;
    const step=random?1+Math.floor(Math.random()*(count-1)):1;
    const index = (now.index + step) % count;
    if(random){idlePose={scope:now.scope,index};return;}
    idlePose=null;
    if (manual) {
      manual = {period:now.period.id,index};
      remember();
    } else {
      autoPose = {segment:now.segment,index};
    }
  }

  function beginRehearsal(){
    const previous={manual,autoPose,idlePose};
    let changedElsewhere=false;
    const changed=e=>{if(e.key===storageKey||e.key===null)changedElsewhere=true;};
    window.addEventListener('storage',changed);
    return ()=>{
      window.removeEventListener('storage',changed);
      if(changedElsewhere)restore();
      else ({manual,autoPose,idlePose}=previous);
    };
  }
  restore();
  return {periods,storageKey,restore,view,choose,toggleFollow,nextState,beginRehearsal};
})();
