"""Learner-scoped first attempts, the mistake notebook, and independently saved reviews."""
from datetime import datetime, timedelta, timezone
import json
from math import ceil

from . import bank
from .items import Invalid, skills_for


TOKYO = timezone(timedelta(hours=9))
TRACKS = ('eju', 'eju-general', 'toefl')
READING = {'detail': '细节理解', 'inference': '推断'}
PAGE_SIZE = 5
FIRST = """ FROM exposures e JOIN items i ON i.id=e.item_id
            WHERE e.learner=:learner AND e.answered IS NOT NULL AND e.choice IS NOT NULL
            AND i.state='approved' """
KEY = "json_extract(i.body,'$.answer_index')"
WRONG = FIRST + ' AND e.choice!=' + KEY


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS practice_reviews (
            learner TEXT NOT NULL, attempt_id TEXT NOT NULL, item_id TEXT NOT NULL,
            choice INTEGER NOT NULL CHECK(choice BETWEEN 0 AND 3), answered TEXT NOT NULL,
            PRIMARY KEY(learner,attempt_id),
            FOREIGN KEY(learner,item_id) REFERENCES exposures(learner,item_id)
        );
        CREATE INDEX IF NOT EXISTS reviews_by_item ON practice_reviews(learner,item_id,answered);
        CREATE INDEX IF NOT EXISTS first_answers_by_date ON exposures(learner,answered);
    """)


def skill_title(track, skill):
    return (skills_for(track) if track=='eju-general' else READING).get(skill,skill)


def mistakes(db, learner, track=None, page=1):
    if track is not None and track not in TRACKS or type(page) is not int or page<1:
        raise Invalid('错题目录参数无效。')
    params = {'learner':learner, 'track':track, 'limit':PAGE_SIZE}
    where = WRONG + (' AND i.track=:track' if track else '')
    total = db.execute('SELECT COUNT(*)'+where,params).fetchone()[0]
    pages = max(1,ceil(total/PAGE_SIZE))
    page = min(page,pages)
    params['offset'] = (page-1)*PAGE_SIZE
    rows = db.execute("""SELECT i.id,i.track,i.skill,e.answered,json_extract(i.body,'$.question') AS question,
                      (SELECT r.choice FROM practice_reviews r WHERE r.learner=e.learner AND r.item_id=i.id
                       ORDER BY r.answered DESC,r.rowid DESC LIMIT 1) AS last_review,"""+KEY+
                      ' AS answer_key'+where+' ORDER BY e.answered DESC,i.id LIMIT :limit OFFSET :offset',params)
    entries = [{'item_id':r['id'],'track':r['track'],'skill_label':skill_title(r['track'],r['skill']),
                'question':r['question'],'answered':r['answered'],
                'review_correct':None if r['last_review'] is None else r['last_review']==r['answer_key']} for r in rows]
    return {'entries':entries,'total':total,'page':page,'pages':pages}


def wrong_record(db, learner, item_id):
    row=db.execute('SELECT e.choice,e.answered,e.band,e.option_order,i.track,i.skill,i.body,i.review'+WRONG+
                   ' AND e.item_id=:item',{'learner':learner,'item':item_id}).fetchone()
    if row is None:
        raise Invalid('这本手帐里没有这道错题。')
    return row


def mistake(db, learner, item_id):
    row=wrong_record(db,learner,item_id)
    order=json.loads(row['option_order'])
    item=json.loads(row['body'])
    latest=db.execute('SELECT choice,answered FROM practice_reviews WHERE learner=? AND item_id=? '
                      'ORDER BY answered DESC,rowid DESC LIMIT 1',(learner,item_id)).fetchone()
    return {**bank.student_view(item,item_id,row['band'],order),'track':row['track'],
            'skill_label':skill_title(row['track'],row['skill']),'answered':row['answered'],
            'first_choice':order.index(row['choice']),
            'result':bank.answer_feedback(item,json.loads(row['review'])['blind_review'],order,row['choice']),
            'latest_review':{'choice':order.index(latest['choice']),'correct':latest['choice']==item['answer_index'],
                             'answered':latest['answered']} if latest else None}


def review(db, learner, item_id, attempt_id, displayed):
    if type(displayed) is not int or displayed not in range(4):
        raise Invalid('先选一个答案。')
    with bank.transaction(db):
        row=wrong_record(db,learner,item_id)
        order=json.loads(row['option_order'])
        choice=order[displayed]
        prior=db.execute('SELECT item_id,choice FROM practice_reviews WHERE learner=? AND attempt_id=?',
                         (learner,attempt_id)).fetchone()
        if prior is None:
            db.execute('INSERT INTO practice_reviews(learner,attempt_id,item_id,choice,answered) VALUES(?,?,?,?,?)',
                       (learner,attempt_id,item_id,choice,bank.now()))
        elif (prior['item_id'],prior['choice'])!=(item_id,choice):
            raise Invalid('这次重做已经保存。')
    return bank.answer_feedback(json.loads(row['body']),json.loads(row['review'])['blind_review'],order,choice)


def performance(db, learner, days, today=None):
    if type(days) is not int or days not in (0,7,30):
        raise Invalid('请选择可用的统计时段。')
    today=today or datetime.now(TOKYO).date()
    params={'learner':learner}
    window=FIRST
    if days:
        params['start']=(today-timedelta(days=days-1)).isoformat()
        params['end']=today.isoformat()
        window+=" AND date(e.answered,'+9 hours') BETWEEN :start AND :end"
    grouped=db.execute('SELECT i.track,COUNT(*) AS attempts,SUM(e.choice='+KEY+') AS correct'+
                       window+' GROUP BY i.track',params)
    subjects={t:{'track':t,'attempts':0,'correct':0} for t in TRACKS}
    for row in grouped:
        subjects[row['track']]=dict(row)
    week=[(today-timedelta(days=n)).isoformat() for n in range(6,-1,-1)]
    daily=db.execute("SELECT date(e.answered,'+9 hours') AS day,COUNT(*) AS attempts,SUM(e.choice="+KEY+') AS correct'+
                     FIRST+" AND date(e.answered,'+9 hours') BETWEEN :start AND :end GROUP BY day",
                     {'learner':learner,'start':week[0],'end':week[-1]})
    visits={r['day']:dict(r) for r in daily}
    return {'days':days,'through':today.isoformat(),'subjects':list(subjects.values()),
            'week':[visits.get(day,{'day':day,'attempts':0,'correct':0}) for day in week]}
