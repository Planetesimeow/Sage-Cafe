"""Study sessions are shared by the same person's annual handbooks."""
from datetime import date, datetime, time, timedelta
from uuid import UUID

from .cafe_handbook import TOKYO, service_day


def owner_key(learner):
    identity, _, scope = learner.rpartition(':')
    return identity + ':' + scope.split('.')[0]


def boundary(day):
    return int(datetime.combine(day, time(4), TOKYO).timestamp())


def clock_minute(stamp):
    local = datetime.fromtimestamp(stamp, TOKYO)
    return local.hour * 60 + local.minute


def rhythm(stamps):
    if len(stamps) < 5:
        return None
    minutes = [clock_minute(stamp) for stamp in stamps]

    def distance(a, b):
        d = abs(a - b)
        return min(d, 1440 - d)

    middle = min(minutes, key=lambda minute: sum(distance(minute, other) for other in minutes))
    return {'minute': middle, 'near': sum(distance(middle, m) <= 30 for m in minutes), 'days': len(minutes)}


def report(db, owner, today, count=30):
    first = today - timedelta(days=count-1)
    lo, hi = boundary(first), boundary(today+timedelta(days=1))
    rows = [dict(row) for row in db.execute("""SELECT id,start,end,revision FROM study_sessions
        WHERE owner=? AND start<? AND (end IS NULL OR end>=?) ORDER BY start""", (owner, hi, lo))]
    days = []
    for i in range(count):
        day = first + timedelta(days=i)
        a, b = boundary(day), boundary(day+timedelta(days=1))
        finished = [r for r in rows if r['end'] is not None and r['start'] < b and r['end'] >= a
                    and (r['end'] > a or r['start'] == a)]
        starts = [r['start'] for r in finished if r['start'] >= a]
        # Attribute the real last finish to the day the session began, even across 04:00.
        ends = [r['end'] for r in finished if r['start'] >= a]
        days.append({'day': day.isoformat(), 'seconds': sum(max(0, min(b,r['end'])-max(a,r['start'])) for r in finished),
                     'ids': [r['id'] for r in finished], 'first': min(starts,default=None), 'last': max(ends,default=None),
                     'unfinished': any(r['end'] is None and a <= r['start'] < b for r in rows)})
    complete = [d for d in days[-15:-1] if d['first'] is not None and not d['unfinished']]
    return {'days': days, 'sessions': rows, 'startRhythm': rhythm([d['first'] for d in complete]),
            'endRhythm': rhythm([d['last'] for d in complete])}


def bookmark_facts(db, learner, edition):
    today = date.fromisoformat(edition)
    recent = report(db, owner_key(learner), today, 15)
    yesterday = recent['days'][-2]
    if not yesterday['ids'] or yesterday['unfinished']:
        return None
    return {'minutes': yesterday['seconds']//60, 'sessions': len(yesterday['ids']),
            'usualStart': recent['startRhythm']}


def save(db, owner, data, now):
    ident = data.get('id')
    try:
        if str(UUID(ident)) != ident:
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        return '这段学习的编号无效。'
    start, end, revision = (data.get(key) for key in ('start','end','revision'))
    if type(revision) is not int or revision < 0 or type(start) is not int or not 946684800 <= start <= now + 120:
        return '请核对开始时间。'
    if end is not None and (type(end) is not int or not start <= end <= now + 120):
        return '结束时间应在开始之后，并且不能晚于现在。'
    row = db.execute('SELECT start,end,revision FROM study_sessions WHERE owner=? AND id=?',(owner,ident)).fetchone()
    if row and row['end'] is not None and end is None:
        if revision == 0 and start == row['start']:
            return None  # A delayed retry of the original start, after another device finished.
        return '这段学习已经结束。'
    if row and (row['start'],row['end']) == (start,end):
        return None
    if revision != (row['revision'] if row else 0):
        return '这段学习已在其他设备上修改，请核对后重新保存。'
    # An offline start cannot overlap any already confirmed interval.
    overlap = db.execute("""SELECT 1 FROM study_sessions WHERE owner=? AND id!=?
        AND (end IS NULL OR end>?) AND (? IS NULL OR start<?) LIMIT 1""", (owner,ident,start,end,end)).fetchone()
    if overlap:
        return '与另一段学习时间重叠，请核对起止时间。'
    db.execute("""INSERT INTO study_sessions VALUES(?,?,?,?,?) ON CONFLICT(owner,id) DO UPDATE SET
        start=excluded.start,end=excluded.end,revision=excluded.revision""",(owner,ident,start,end,revision+1))
    return None


def handle(db, learner, data, now):
    owner = owner_key(learner)
    with db:
        editing = 'entry' in data
        db.execute('BEGIN IMMEDIATE' if editing else 'BEGIN')
        message = None
        if editing:
            entry = data['entry']
            message = save(db, owner, entry, int(now.timestamp())) if isinstance(entry,dict) else '记录格式无效。'
        result = report(db, owner, date.fromisoformat(service_day(now)))
        if message:
            result['conflict'] = message
        return result
