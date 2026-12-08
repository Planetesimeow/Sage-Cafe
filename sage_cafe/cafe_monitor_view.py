"""Render the private monitoring dashboard without client-side data or script dependencies."""
from datetime import datetime
from html import escape
from urllib.parse import urlencode

from . import cafe_monitor as m

PERIODS = {1:'今天',7:'近 7 天',30:'近 30 天'}


def local_time(stamp, detailed=True):
    return datetime.fromtimestamp(stamp,m.TOKYO).strftime('%Y-%m-%d %H:%M' if detailed else '%m-%d %H:%M')


def link(days, source='', level='', page=1):
    params = {'days':days}
    if source: params['source'] = source
    if level: params['level'] = level
    if page > 1: params['page'] = page
    return '/admin/monitor?'+escape(urlencode(params),quote=True)


def money(row):
    if row['calls'] and not row['priced']:
        return '待核算'
    value = row['cost_units']/m.UNITS_PER_YUAN
    if 0 < value < .0001:
        return '＜¥0.0001'
    return f'¥{value:,.4f}' if 0 < value < 1 else f'¥{value:,.2f}'


def table(headers, rows, first_numeric=False):
    heads = ''.join('<th scope="col">'+h+'</th>' for h in headers)
    body = ''.join('<tr>'+''.join(('<th scope="row">'+cell+'</th>') if i==0 else (f'<td data-label="{headers[i]}">'+cell+'</td>')
                                for i,cell in enumerate(row))+'</tr>' for row in rows)
    cls = 'numeric' if first_numeric else 'text-table'
    return f'<div class="scroll" tabindex="0" role="region" aria-label="{headers[0]}明细表"><table class="{cls}"><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table></div>'


def stats(values):
    return '<dl class="stats">'+''.join(f'<div><dt>{title}</dt><dd>{value:,}</dd></div>' for title,value in values)+'</dl>'


def usage(data):
    parts = [stats((('接口请求',data['calls']),('输入 tokens',data['input_tokens']),('其中缓存命中',data['cached']),
                    ('输出 tokens',data['output_tokens']),('新题通过审核',data['new_questions']),
                    ('取用夜间库存',data['served'].get('night_stock',0)),('取用备用题',data['served'].get('reviewed_reserve',0))))]
    if data['groups']:
        rows = [(m.PURPOSES[r['purpose']],f"{r['calls']:,}",f"{r['failed']:,}",f"{r['input_tokens']:,}",
                f"{r['output_tokens']:,}",money(r),f"{r['calls']-r['priced']:,}") for r in data['groups']]
        parts.append(table(['用途','请求','失败','输入 tokens','输出 tokens','已计价小计','待计价'],rows,True))
        question_groups = [r for r in data['groups'] if r['purpose'] in ('question','stock')]
        if data['new_questions'] and question_groups:
            complete = all(r['calls']==r['priced'] for r in question_groups)
            cost_per_ten = sum(r['cost_units'] for r in question_groups)*10 / (m.UNITS_PER_YUAN*data['new_questions'])
            label = f'¥{cost_per_ten:,.4f}' if complete else '待计价'
            parts.append('<p class="note">按本时段全部现场出题及补题调用折算，每 10 道新通过审核的题约 '+label+'。</p>')
    else:
        parts.append('<p class="empty">这段时间还没有记录到 DeepSeek 请求。</p>')
    parts.append('<p class="note">费用按每次请求开始时的北京时间费率估算，含重试和退稿。缺少用量或适用费率的请求单列为待计价。'
                 f'<a href="{m.PRICE_URL}" rel="noreferrer">DeepSeek 官方价格 ↗</a></p>')
    return ''.join(parts)


def activity(data, started):
    counts = stats((('新注册',data['signup']),('成功登录（含注册）',data['session']),('打开手帐（人日）',data['visit']),('编辑手帐',data['edit']),
                    ('首次交卷',data['answer']),('错题复习',data['review'])))
    first = datetime.fromtimestamp(started,m.TOKYO).date().isoformat()
    daily = data['daily']
    peak = max(1,max(row['active'] for row in daily))
    bars = []
    rows = []
    for row in daily:
        day = row['day']
        tracked = day >= first
        label = f"{day} · {row['active']} 个活跃账户" if tracked else day+' · 尚未采集'
        height = round(100*row['active']/peak)
        style = f'height:{height}%' if height else 'height:2px'
        bars.append(f'<div class="bar{" pending" if not tracked else ""}" title="{label}"><i style="{style}"></i></div>')
        rows.append([day]+[str(row[k]) if tracked else '—' for k in ('active','signup','visit','edit','answer','review')])
    chart = ('<div class="trend"><h3>每日活跃账户</h3><div class="plot" aria-hidden="true">'+''.join(bars)+'</div>'
             '<div class="axis"><span>'+daily[0]['day']+'</span><span>最高 '+str(max(r['active'] for r in daily))+' 人</span><span>'+daily[-1]['day']+'</span></div></div>')
    return (counts+(chart if len(daily)>1 else '')+'<details><summary>逐日明细</summary>'+table(['日期','活跃账户','新注册','打开手帐','编辑手帐','首次交卷','复习'],reversed(rows),True)+'</details>'
            '<p class="note">登录、打开手帐、保存修改、交卷或复习都会计入活跃，同一账户在所选时段只计一次。访客和后台轮询不计入。</p>')


def options(labels, selected, all_label):
    return '<option value="">'+all_label+'</option>'+''.join(
        f'<option value="{k}"'+(' selected' if k==selected else '')+'>'+v+'</option>' for k,v in labels.items())


def error_table(data, days, source, level):
    if not data['rows']:
        return '<p class="empty">'+('这个筛选组合下没有日志。' if source or level else '这段时间尚未记录到错误或警告。')+'</p>'
    rows = []
    for r in data['rows']:
        diagnosis = m.REASONS[r['reason']]
        if r['http']: diagnosis += f' · HTTP {r["http"]}'
        if r['location']: diagnosis += '<small>'+escape(r['location'])+'</small>'
        operation = m.OPERATIONS[r['operation']]
        if r['host']: operation += '<small>'+escape(r['host'])+'</small>'
        retry = local_time(r['retry_at'],False) if r['retry_at'] else '—'
        if r['attempt']: retry += f'<small>第 {r["attempt"]} 次尝试</small>'
        rows.append((local_time(r['at'],False),f'<span class="level {r["level"]}">{m.LEVELS[r["level"]]}</span>',
                     m.SOURCES[r['source']],operation,diagnosis,retry))
    page,pages = data['page'],data['pages']
    nav = f'<nav class="pages" aria-label="日志翻页"><span>共 {data["total"]} 条 · 第 {page} / {pages} 页</span>'
    for n,label in ((page-1,'上一页'),(page+1,'下一页')):
        if 1 <= n <= pages:
            nav += f'<a href="{link(days,source,level,n)}#errors">{label}</a>'
    return table(['时间（日本）','级别','来源','环节','原因','计划重试'],rows)+nav+'</nav>'


def render(template, data, source, level,can_review=False):
    days = data['days']
    ai,users,errors = data['ai'],data['activity'],data['errors']
    values = [('估算费用',money(ai),f"{ai['priced']} 次已计价 · {ai['calls']-ai['priced']} 次待计价",'cost'),
              ('活跃账户',f"{users['active']:,}",f"共有 {users['accounts']:,} 个注册账户",'people'),
              ('首次交卷',f"{users['answer']:,}",f"另有 {users['review']:,} 次错题复习",'practice'),
              ('错误与警告',f"{errors['overall']:,}",f"当前 {errors['retrying']} 个任务待重试",'issues')]
    cards = ''.join(f'<div class="metric {cls}"><h2>{title}</h2><strong>{value}</strong><p>{sub}</p></div>'
                    for title,value,sub,cls in values)
    ranges = ''.join(f'<a href="{link(n,source,level)}"'+(' aria-current="page"' if days==n else '')+'>'+label+'</a>'
                     for n,label in PERIODS.items())
    return template.substitute(review_link='<a href="/admin/reviews">变更复核</a>' if can_review else '',
           updated=local_time(data['as_of']),started=local_time(data['started']),days=days,
           ranges=ranges,cards=cards,refresh=link(days,source,level,errors['page']),usage=usage(ai),
           activity=activity(users,data['started']),retrying=f"当前 {errors['retrying']} 个任务待重试",
           sources=options(m.SOURCES,source,'全部来源'),levels=options(m.LEVELS,level,'全部级别'),
           errors=error_table(errors,days,source,level))
