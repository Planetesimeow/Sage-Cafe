'use strict';
window.KazamiUI = (() => {
  const icons={
    lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 1 1 8 0v3m-4 5v2"/>',
    unlock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 7.8-1.4M12 15v2"/>',
    'exam-stamp':'<g transform="rotate(-12 12 12)"><path fill="currentColor" fill-opacity=".29" d="M2.5 6h19v4a2 2 0 0 0 0 4v4h-19v-4a2 2 0 0 0 0-4z"/><path stroke-dasharray="1 2" d="M16 7.5v9"/><path d="m7 12 2 2 4-5"/></g>',
    'coffee-stamp':'<path fill="currentColor" fill-opacity=".36" d="M3.4 9.6h12.7l-.5 4.5a5.9 5.9 0 0 1-5.8 4.8h-.4a5.9 5.9 0 0 1-5.6-4.7z"/><path d="M16.1 10.7h1.7c3.9-.2 3.3 5.1-.8 5.1h-2.4M2.1 19.2c5.4 2.3 12.2 2.4 17.3 0M7.1 7.2c2-1.9-1.1-2.3.7-4m3.6 3.6c2.1-2.3-1.2-2.7.9-4.6"/>',
    'sage-stamp':'<path d="M5.3 21.6c2.5-3.6 5.6-7 7.8-10.9l3.7-6.9"/><g fill="currentColor" fill-opacity=".44" stroke-width="1.4"><path d="M7.8 17.7c-3.6-1.2-5.4-4.1-5.1-7.5 3.9.2 6.4 3.2 5.1 7.5zM9.5 15.4c2.2-4.1 6-5.5 10.9-5-1.6 3.7-5.9 6.4-10.9 5zM12 11.5c-2.8-1.8-4.2-5-3.3-8.1 3.2 1.2 5 4.3 3.3 8.1zM14.9 7.5c.2-3.4 2.8-5.3 6.2-5.5-.7 2.9-2.8 5.1-6.2 5.5z"/></g>',
    'pause':'<path d="M8.5 5.2v13.6M15.5 5.2v13.6" stroke-width="2.8"/>',
    'play':'<path d="m8 5 10 7-10 7z" fill="currentColor" stroke-width="1.2"/>',
    sunrise:'<path d="M2 18h20M4 21h16M6.5 16a5.5 5.5 0 0 1 11 0M12 3v4M4 8l2.5 2.5m11 0L20 8M2 14l2 .5m16 0 2-.5"/>',
    bread:'<path d="M4 16.5c-2-2-.9-5 1.4-6.8L13 4.5c2.1-1.4 4.5-.8 5.7.7l1.4 1.9c1.3 1.8.6 4.2-1.6 6l-7.7 6.1c-2 1.5-4.1 1-5.3-.5zM7 9l4 2m-.8-4.2 4 2m-.9-4.2 4 2"/>',
    apple:'<path d="M12 8c-3-3-8-1-8 4.1C4 16.7 7 21 9.7 21c1 0 1.7-.6 2.4-.6.9 0 1.6.6 2.7.6 2.5 0 5.3-4.4 5.3-8.9 0-4.7-4.7-7.3-8.1-4.1zm0 0c-.3-2.6.5-4.2 1.8-5.5M12 6c-3.2.4-4.5-1.4-5.1-3.2 2.5-.3 4.7 1.1 5.1 3.2z"/>',
    lantern:'<path d="M9 6V4a3 3 0 0 1 6 0v2M7 7h10l2 12H5zM6 7l2-2h8l2 2M5 21h14M12 11c.2 1.8 2.1 2.1 2.1 4a2.1 2.1 0 0 1-4.2 0c0-1 1.1-2.9 2.1-4z"/>',
    vial:'<path d="M9 3h6m-5 0v7l-4.2 6a3.4 3.4 0 0 0 2.9 5h6.6a3.4 3.4 0 0 0 2.9-5L14 10V3M7.5 15.5c4-2 5 2 9 0"/><path d="m18.7 4 .6-1.4.6 1.4 1.3.5-1.3.5-.6 1.4-.6-1.4-1.3-.5z"/>',
    constellation:'<path d="m4.5 15 4.8-8 6.2 3.9 4.1-6.1M9.9 8.3l2.7 10.1 3.6-6.1"/><circle cx="3.7" cy="16.5" r="1.3"/><circle cx="9.6" cy="6" r="1.5"/><circle cx="16" cy="11.4" r="1.5"/><circle cx="20.2" cy="3.7" r="1.2"/><circle cx="12.9" cy="19.2" r="1.1"/>',
    moon:'<path d="M19.8 15.9A8.9 8.9 0 0 1 8.1 4.2a9.3 9.3 0 1 0 11.7 11.7zM17 4v4m-2-2h4"/>',
    feather:'<path d="M4 21 16 8M6.5 16.5C5 9 12 2 20 3c1 8-6 15-13.5 13.5zM10 12l-.4-3.8m2.4 4.1 3.8.2"/>',
    cycle:'<path d="M4 10a8 8 0 0 1 13.8-4L20 8M20 4v4h-4m4 6a8 8 0 0 1-13.8 4L4 16m0 4v-4h4"/>',
    cup:'<path d="M3 9h13v4a6.5 6.5 0 0 1-13 0zm13 1h2a3 3 0 0 1 0 6h-3M2 21h18M7 6c-2-2 2-2 0-4m4 4c-2-2 2-2 0-4"/>',
    sprig:'<path d="M5 21c4-5 8-11 12-18M10 15C6 15 4 12 4 9c4 0 7 2 7 5m1-4c0-4 1-7 3-8 2 3 2 5 1 7m-6 7c2-4 5-5 10-6-1 4-4 7-10 7"/>',
    medal:'<circle cx="12" cy="9" r="6"/><path d="m8 14-2 8 6-3 6 3-2-8"/>',
    menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',
    desk:'<path d="M3 19h18M4 16h16M6 16v-5m12 5v-5M4 9l8-5 8 5-8 4z"/>',
    book:'<path d="M3 4c3-.4 6 .2 9 2.8C15 4.2 18 3.6 21 4v14c-3-.4-6 .2-9 2.8C9 18.2 6 17.6 3 18zM12 7v14"/>',
    campus:'<path d="M2 21h20M4 21V11l8-5 8 5v10M8 20v-6m8 6v-6m-4 6v-5M12 6V2l6 1.5L12 5"/><circle cx="12" cy="10.5" r="1"/>',
    pen:'<path d="m4 18-1 3 3-1L20 6l-3-3zM14.5 5.5l4 4M3 21l4-1"/>',
    file:'<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6"/>',
    mail:'<rect x="2.5" y="5.5" width="19" height="14" rx="2"/><path d="m3 7 9 7 9-7"/>',
    clock:'<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l4 2"/>',
    calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4m10-4v4M3 10h18m-14 4h2m3 0h2"/>',
    layers:'<path d="M3 10h18v10H3zM2 6h20v4H2zM9 13h6"/>',
    bell:'<path d="M5 17h14l-2-3v-4a5 5 0 0 0-10 0v4zM10 20q2 2 4 0M12 3V2"/>',
    plus:'<path d="M12 5v14M5 12h14"/>',close:'<path d="m6 6 12 12m0-12L6 18"/>',
    check:'<path d="m4 12 5 5L20 6"/>',star:'<path d="m12 2.7 2.9 5.9 6.6.9-4.8 4.7 1.2 6.6-5.9-3.1-5.9 3.1 1.2-6.6L2.5 9.5l6.6-.9z"/>',
    sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5"/>',
    cloud:'<path d="M7 18h10a4 4 0 1 0-.5-8A6 6 0 0 0 5 9a4.5 4.5 0 0 0 2 9Z"/>',
    wind:'<path d="M3 9h12c3 0 3-5 0-5-1 0-2 .6-2 1.8M2 13h17c3 0 3-5 .1-5m-14 9h8c3 0 3 4 0 4"/>',
    flag:'<path d="M5 21V4m0 1q4-3 8 0t7 0v9q-3 3-7 0t-8 0"/>',
    pin:'<path d="M19.5 10c0 6-7.5 11-7.5 11S4.5 16 4.5 10a7.5 7.5 0 0 1 15 0z"/><circle cx="12" cy="10" r="2.3"/>',
    leaflet:'<path d="M3 12c5-7 11-7 18-8-2 9-6 15-13 14m-5 3 12-12M9 15l.3-4.5"/>',
    notes:'<rect x="5" y="3" width="14" height="18" rx="1.5"/><path d="M8 3v18M11.5 8h4m-4 4h4M3 7h4m-4 5h4m-4 5h4"/>',
    spark:'<path d="M12 3c1.8 5.8 3.2 7.2 9 9-5.8 1.8-7.2 3.2-9 9-1.8-5.8-3.2-7.2-9-9 5.8-1.8 7.2-3.2 9-9Z"/>',
    list:'<path d="M9 6h12M9 12h12m-12 6h12M3 6h1m-1 6h1m-1 6h1"/>',
    search:'<circle cx="10" cy="10" r="6.2"/><path d="m15 15 5 5"/>',
    volume:'<path d="M4 10h4l5-4v12l-5-4H4zM16 8q4 4 0 8m3-11q7 7 0 14"/>',
    mic:'<rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 11a7 7 0 0 0 14 0m-7 7v4m-3 0h6"/>',
    compass:'<circle cx="12" cy="12" r="9"/><path d="m16.8 7.2-3.4 6.2-6.2 3.4 3.4-6.2z"/>',
    chevron:'<path d="m9 5 7 7-7 7"/>', previous:'<path d="m15 5-7 7 7 7"/>',
    import:'<path d="M12 3v11m-4-4 4 4 4-4M4 15v5h16v-5"/>',
    link:'<path d="m9 15 6-6m-5-2 2-2a4.2 4.2 0 0 1 6 6l-2 2m-2 4-2 2a4.2 4.2 0 0 1-6-6l2-2"/>',
    mountain:'<path d="m2 20 7-12 4 6 3-5 6 11ZM6.5 12.3 9 14l2-1.5"/>',
    leaf:'<path d="M5 19C-1 7 12 5 21 3c0 10-5 18-14 15m-4 4L16 9"/>',
    stamp:'<path d="M7 14c0-3 3-3 3-6a3.5 3.5 0 1 1 4 0c0 3 3 3 3 6l2 2H5zM4 19h16"/>'
  };
  const esc = v => String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function icon(name,size=20) {return '<svg class="glyph" viewBox="0 0 24 24" width="'+size+'" height="'+size+'" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(icons[name]||icons.spark)+'</svg>';}
  function action(a,label,opt={}){return '<button type="button" data-action="'+esc(a)+'"'+(opt.id?' data-id="'+esc(opt.id)+'"':'')+' class="'+esc(opt.cls||'button')+'"'+(opt.aria?' aria-label="'+esc(opt.aria)+'"':'')+'>'+ (opt.icon?icon(opt.icon,opt.size||17):'') +esc(label)+'</button>';}
  const kindLabel={todo:'手续',practice:'练习',wait:'等候'};
  const kindIcon={todo:'mail',practice:'pen',wait:'clock'};
  const badge=(label,tone='neutral')=>'<span class="badge '+esc(tone)+'">'+esc(label)+'</span>';
  function dueText(date,done=false) {if(!date)return '日期待定';let n=Kazami.dayDelta(date);if(done)return Kazami.dateLabel(date);return n<0?'已过 '+Math.abs(n)+' 天':n===0?'今天':n===1?'明天':Kazami.dateLabel(date);}
  function titleOf(e){return ScoreRules.typeName(e)+' · '+(e.type==='EJU'?Kazami.sessionName(e.session):Kazami.dateLabel(e.date,true));}
  const options=(items,val,empty)=> (empty!==undefined?'<option value="">'+esc(empty)+'</option>':'')+items.map(it=>{const [v,l]=Array.isArray(it)?it:[it,it];return '<option value="'+esc(v)+'"'+(v===val?' selected':'')+'>'+esc(l)+'</option>';}).join('');
  const safeHref = u => esc(Kazami.usableURL(u));
  function emptyPanel(msg,button=''){return '<div class="empty"><span class="empty-symbol">'+icon('leaf',22)+'</span><p>'+esc(msg)+'</p>'+button+'</div>';}
  function schoolStamp(s,i=0){const names={green:'campus',blue:'mountain',copper:'leaf',violet:'compass'};return '<span class="school-stamp '+esc(s.color)+'">'+icon(names[s.color]||'campus',25)+'</span>';}
  return {icon,esc,action,kindLabel,kindIcon,badge,dueText,titleOf,options,safeHref,emptyPanel,schoolStamp};
})();
