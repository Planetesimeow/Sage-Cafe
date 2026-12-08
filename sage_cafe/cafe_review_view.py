"""Server-rendered review inbox and evidence comparison."""
from datetime import datetime
from html import escape
from urllib.parse import urlencode, urlsplit

from . import cafe_exam_news as exams
from . import cafe_reviews as reviews
from . import weekly_sources as news

ROOT='/admin/reviews'
KINDS={'news':'公告','schedule':'日程','deadline':'截止日期','change':'变更','eligibility':'报考资格','stop':'停招','conflict':'来源冲突'}
EVENTS={'application_open':'开放出愿','application_close':'出愿截止','exam':'考试','interview':'面试','results':'公布结果','enrollment':'入学手续'}


def esc(value):
    return escape(str(value or ''),quote=True)


def when(value):
    if not value or len(value)<=10:return value or '未记录'
    try:return datetime.fromisoformat(value).astimezone(news.TOKYO).strftime('%Y-%m-%d %H:%M（日本时间）')
    except ValueError:return value


def queue_url(domain='all',history=False,page=1):
    args={}
    if domain!='all':args['domain']=domain
    if history:args['view']='history'
    if page>1:args['page']=page
    return ROOT+('?'+escape(urlencode(args),quote=True) if args else '')


def item_url(kind,key):
    return f'{ROOT}/{kind}/{key}'


def frame(template,title,content,monitor=False):
    return template.substitute(title=esc(title),content=content,monitor_link='<a class="monitor-link" href="/admin/monitor">运营监控</a>' if monitor else '')


def queue(template,listing,domain,history,monitor):
    rows,count,page,pages=listing
    tabs=''.join(f'<a href="{queue_url(domain,done)}"'+(' aria-current="page"' if history==done else '')+'>'+label+'</a>'
                 for done,label in ((False,'待复核'),(True,'处理记录')))
    types=''.join(f'<a href="{queue_url(k,history)}"'+(' aria-current="page"' if domain==k else '')+'>'+v+'</a>'
                  for k,v in reviews.DOMAINS.items())
    header=('<div class="heading"><div><h1>招生与考试复核</h1><p>核对官方变更，决定哪些消息和日程进入考生的手帐。</p></div>'
            f'<nav class="range" aria-label="复核状态">{tabs}</nav></div>')
    section='<section class="inbox"><div class="section-head"><h2>'+('处理记录' if history else '待复核')+f' <span class="count">{count}</span></h2><nav class="domains" aria-label="资料类型">{types}</nav></div>'
    if rows:
        entries=[]
        for row in rows:
            title=row['title']
            kind='考试场次' if row['kind']=='exam' else ('考试公告' if row['scope'] in exams.NAMES else '招生公告')
            entries.append(f'<li><a class="inbox-row" href="{item_url(row["kind"],row["id"])}"><div><span class="meta">{kind} · {esc(row["issuer"])}</span>'
                           f'<strong>{esc(title)}</strong><span class="reason">{esc(row["reason"])}</span></div><div class="row-end">'
                           f'<span>{esc(reviews.STATES.get(row["state"],row["state"]))}</span><small>{esc(when(row["stamp"]))}</small></div></a></li>')
        section+='<ul class="inbox-list">'+''.join(entries)+'</ul>'
        if pages>1:
            section+=f'<nav class="pages" aria-label="复核翻页"><span>第 {page} / {pages} 页</span>'
            section+=''.join(f'<a href="{queue_url(domain,history,n)}">{label}</a>' for n,label in ((page-1,'上一页'),(page+1,'下一页')) if 1<=n<=pages)+'</nav>'
    else:
        section+='<p class="empty">'+('还没有符合条件的复核决定。' if history else '当前没有待复核的变更。下次核对发现需要你确认的公告或场次时，会列在这里。')+'</p>'
    return frame(template,'招生与考试复核',header+section+'</section>',monitor)


def official(value,label):
    url=news._url(value) if isinstance(value,str) and value else None
    if not url:return ''
    return f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)} · {esc(urlsplit(url).hostname)} ↗</a>'


def compare(rows):
    lines=[]
    for label,old,new in rows:
        left,right=esc(old) or '—',esc(new) or '—'
        cls=' class="changed"' if old!=new else ''
        lines.append(f'<tr{cls}><th scope="row">{esc(label)}</th><td>{left}</td><td>{right}</td></tr>')
    return ('<div class="compare"><table><thead><tr><th scope="col">项目</th><th scope="col">上一版</th>'
            '<th scope="col">本次提案</th></tr></thead><tbody>'+''.join(lines)+'</tbody></table></div>')


def evidence(item,url,which,heading,*,withdrawal=False):
    if not item:return ''
    links=[official(item['url'],'打开来源网页')]
    if item['source_digest']:links.append(f'<a href="{url}/source/{which}" target="_blank" rel="noopener">查看本版文本存档</a>')
    texts=[item['quote'],*item['scope_quotes']]
    body=('<p>新版资料已找不到之前的日期条款，可打开本次存档核实。</p>' if withdrawal
          else ''.join('<blockquote lang="ja">'+esc(t)+'</blockquote>' for t in dict.fromkeys(texts) if t))
    return (f'<article class="evidence"><h3>{esc(heading)}</h3>'+body+'<div class="source-links">'+' '.join(x for x in links if x)+'</div>'
            +('<small>官方发布日期 '+esc(when(item['published']))+'</small>' if item['published'] else '')+'</article>')


def notice_body(record,url):
    item,old=record['item'],record['prior']
    removed=bool(old and (item['reason'] or '').startswith('新版官方资料中未找到'))
    scope='全校适用' if item['all_programs'] else ('、'.join(item['programs']) or '专业范围待核对')
    labels=[scope,item['route'],item['round'],item['intake']]
    zone='北京时间' if item['zone']=='Asia/Shanghai' else '日本时间'
    parts=['<p class="intro">'+esc(item['summary'])+'</p><p class="scope">'+esc(' · '.join(x for x in labels if x))+'</p>']
    rows=[]
    if old:
        previous_scope='全校适用' if old['all_programs'] else ('、'.join(old['programs']) or '专业范围待核对')
        for label,left,right in (('适用专业',previous_scope,scope),('选拔路线',old['route'],item['route']),
                                 ('轮次',old['round'],item['round']),('入学年月',old['intake'],item['intake'])):
            if left!=right:rows.append((label,left,right))
    if item['event_key'] or old or item['date']:
        rows.extend([('日程事项',EVENTS.get(old['event_key'],'') if old else '',EVENTS.get(item['event_key'],'')),
                     (f'日期与时刻（{zone}）',' '.join(x for x in (old['date'],old['time']) if x) if old else '',
                      '原日期条款已撤回' if removed else ' '.join(x for x in (item['date'],item['time']) if x))])
    if rows:parts.append(compare(rows))
    parts.append('<div class="evidence-grid">'+evidence(old,url,'previous','上一版原文')+
                 evidence(item,url,'current','本次官方资料',withdrawal=removed)+'</div>')
    if record['other_sources']:
        parts.append('<aside class="related"><h3>同一日程的其他已发布依据</h3>'+''.join(
            '<p>'+esc(r['date'])+' '+esc(r['time'])+' · '+official(r['url'],r['title'])+'</p><p class="scope">'+
            esc(' · '.join(x for x in ('全校适用' if r['all_programs'] else '、'.join(r['programs']),r['route'],r['round']) if x))+'</p><blockquote>'+
            esc(r['quote'])+'</blockquote>' for r in record['other_sources'])+'</aside>')
    if item['eligible_event']:
        impact='采纳后，已选对应专业及招生路线的手帐会同步这项日程。'
    elif old:
        impact='采纳后会撤下上一版日程的这条依据，本条作为公告发布。'+('手帐仍可使用其他有效来源。' if record['other_sources'] else '')
    elif item['scope'] in exams.NAMES:
        impact='采纳后，这条考试公告会进入相关考生的消息栏。正式考试场次由报名簿单独核验。'
    else:
        impact='采纳后，这条消息会按已核实的专业范围发布。当前提案没有可写入日历的确定日程。'
    if old:
        if not news.covers_scope(item,old):impact+=' 其他专业或轮次继续使用原先的日程。'
        impact+=' 驳回会保留上一版。还有待核提案时，提醒会等其余提案处理后再恢复。'
    if record['peers']:
        parts.append('<aside class="related"><h3>同一事项还有待核提案</h3><ul>'+''.join(
            f'<li><a href="{item_url("notice",r["id"])}">{esc(r["title"])} {esc(r["date"])} {esc(r["time"])}</a></li>' for r in record['peers'])+'</ul></aside>')
    return ''.join(parts),impact


def exam_body(record):
    item=record['item']
    old,new=item['before'] or {},item['proposed'] or {}
    zone='北京时间' if item['scope']=='toefl-cn' else '日本时间'
    labels=(('date','考试日期'),('open','开始报名'),('regular','常规报名截止'),('close','最终报名截止'))
    def field(row,k):return ' '.join(x for x in (row.get(k),row.get(k+'Time')) if x)
    fields=[(v,field(old,k),field(new,k)) for k,v in labels if field(old,k) or field(new,k)]
    parts=[f'<p class="scope">{esc(reviews.exam_title(old,new))} · {zone}</p>',compare(fields)]
    if not new:parts.append('<p class="reason">主办方本次公布的清单里已没有这个场次。</p>')
    sources={}
    for row in (new,old):
        for key,label in (('source','主办方日程'),('changeSource','变更公告'),('ruleSource','报名规则'),('posterSource','官方场次图')):
            if row.get(key):sources.setdefault(row[key],label)
    parts.append('<div class="source-links">'+''.join(official(u,label) for u,label in sources.items())+'</div>')
    if not new:impact='采纳后会从报名簿撤下这个场次，相关考生日历将收起考试提醒。'
    elif old.get('date')!=new.get('date'):impact='采纳后报名簿采用新日期。已报名的考生需核对个人报名记录，确认后新考日才会显示在日历。'
    else:impact='采纳后报名簿同步新的报名安排。已报名考生的考试记录会保留。'
    return ''.join(parts),impact+' 驳回后继续采用上一版。'


def detail(template,record,session,monitor=False,message=''):
    item=record['item']
    kind=record['kind']
    key=item['id']
    url=item_url(kind,key)
    title=item['title'] if kind=='notice' else record['issuer']+'场次变更'
    status=reviews.STATES.get(item['state'],item['state'])
    back=queue_url(history=item['state']!='pending')
    content=f'<p class="crumb"><a href="{back}">← 复核列表</a></p>'
    content+=(f'<div class="heading"><div><p>{esc(record["issuer"])} · '+(esc(KINDS.get(item['kind'],'公告')) if kind=='notice' else '考试场次')+
              f'</p><h1>{esc(title)}</h1></div><span class="state">{esc(status)}</span></div>')
    if message:content+='<p class="feedback" role="alert">'+esc(message)+'</p>'
    body,impact=notice_body(record,url) if kind=='notice' else exam_body(record)
    reason=item.get('reason') or ('主办方新旧安排不同。' if kind=='exam' else '')
    content+='<section><h2>变更对照</h2>'+('<p class="reason">'+esc(reason)+'</p>' if reason else '')+body+'</section>'
    if item['state']=='pending':
        signature=reviews.proof(session,kind,key,record['version'])
        content+=('<section><h2>复核决定</h2><p class="impact">'+esc(impact)+'</p>'
                  f'<form class="decision" method="post" action="{url}"><input type="hidden" name="version" value="{record["version"]}">'
                  f'<input type="hidden" name="proof" value="{signature}"><label for="review-note">内部备注（选填）</label>'
                  '<textarea name="note" id="review-note" maxlength="400" rows="2"></textarea><div class="decision-buttons">'
                  '<button name="decision" value="approve">采纳变更</button><button class="decline" name="decision" value="reject">驳回提案</button></div></form></section>')
    else:
        audit=record['audit']
        if audit:
            actor=(audit['name'] or '原复核账户') if audit['via']=='web' else '管理命令'
            decision='采纳' if audit['decision']=='approve' else '驳回'
            result='<p>'+esc(actor)+' 于 '+esc(when(audit['decided']))+decision+'了这项提案。</p>'
            if audit['note']:result+='<blockquote>'+esc(audit['note'])+'</blockquote>'
        elif item['state']=='superseded':result='<p>这项提案已有其他版本取代。</p>'
        else:result='<p>'+esc(status)+'。此前的操作未记录经手人。</p>'
        content+='<section><h2>处理记录</h2>'+result+'</section>'
    return frame(template,title,content,monitor)
