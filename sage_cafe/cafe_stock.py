"""Per-handbook shelves of approved, unseen questions, refilled once per Tokyo morning."""
from collections import Counter
from hashlib import sha256
import json
import time

from practice_engine import bank
from practice_engine.items import skills_for


CAPACITY = 10


def refill_window(tokyo_time):
    return 4 <= tokyo_time.hour < 7


# A published level can differ from the author's original draft level.
REVIEWED = """i.state='approved' AND json_type(i.review,'$.blind_review')='object'
              AND json_extract(i.review,'$.integrity.sound')=1
              AND json_extract(i.review,'$.published_level')=i.level"""


def setup(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS cafe_question_stock(
            learner TEXT NOT NULL REFERENCES cafe_handbooks(learner), item_id TEXT NOT NULL REFERENCES items(id),
            PRIMARY KEY(learner,item_id));
        CREATE TABLE IF NOT EXISTS cafe_stock_nights(
            learner TEXT NOT NULL REFERENCES cafe_handbooks(learner), day TEXT NOT NULL,
            remaining INTEGER NOT NULL CHECK(remaining BETWEEN 0 AND 10), PRIMARY KEY(learner,day));
    """)


def sync_scores(db, learner, book):
    """Keep the handbook score projection for compatibility with existing clients."""
    for track, scores in book['scores'].items():
        saved = sorted(tuple(row) for row in db.execute(
            'SELECT scale,score,exam_date FROM scores WHERE learner=? AND track=?', (learner,track)))
        wanted = sorted({(s['scale'],s['value'],s['date']) for s in scores})
        if saved != wanted:
            db.execute('DELETE FROM scores WHERE learner=? AND track=?', (learner,track))
            for scale,score,day in wanted:
                bank.set_score(db,learner,scale,score,day)


def in_range(book,row):
    focus=book['practiceFocus']
    return row['track'] in book['range'] and (not focus or row['skill']==focus['skill'])


def matches_level(db, learner, row, by_track):
    track = row['track']
    if track not in by_track:
        by_track[track] = bank.target_levels(db, learner, track)
    return by_track[track].get(row['skill']) == row['level']


def shelf(db, learner, book, *, prune=False):
    rows = db.execute(f"""SELECT i.id,i.track,i.skill,i.serving_level AS level,i.body,
        ({REVIEWED}) AND e.item_id IS NULL AS usable
        FROM cafe_question_stock s JOIN practice_items i ON i.id=s.item_id
        LEFT JOIN exposures e ON e.learner=s.learner AND e.item_id=s.item_id
        WHERE s.learner=? ORDER BY s.rowid""",(learner,)).fetchall()
    ready = []
    by_track = {}
    for row in rows:
        if row['usable'] and in_range(book,row) and matches_level(db,learner,row,by_track):
            ready.append(row)
        elif prune:
            db.execute('DELETE FROM cafe_question_stock WHERE learner=? AND item_id=?',(learner,row['id']))
    return ready


def open_board(db, learner):
    # An empty request waiting for a retry is still eligible to draw from the shelf.
    return db.execute("""SELECT b.track,COALESCE(i.skill,b.skill) AS skill,e.item_id FROM cafe_boards b
        LEFT JOIN generation_requests g ON g.learner=b.learner AND g.request_id=b.request_id
        LEFT JOIN cafe_reserve_items f ON f.learner=b.learner AND f.request_id=b.request_id
        LEFT JOIN items i ON i.id=COALESCE(f.item_id,g.item_id)
        LEFT JOIN exposures e ON e.learner=b.learner AND e.item_id=i.id
        WHERE b.learner=? AND e.choice IS NULL AND
            (e.item_id IS NOT NULL OR (g.owner IS NOT NULL AND g.lease_until>?))""",(learner,time.time())).fetchone()


def inventory(db, learner, book):
    board = open_board(db,learner)
    on_board = bool(board and board['item_id'])
    return {'ready':len(shelf(db,learner,book))+int(on_board),'on_board':on_board,'capacity':CAPACITY}


def schedule(db, learner, day):
    with bank.transaction(db):
        if db.execute('SELECT 1 FROM cafe_stock_nights WHERE learner=? AND day=?',(learner,day)).fetchone():
            return
        book = json.loads(db.execute('SELECT snapshot FROM cafe_handbooks WHERE learner=?',(learner,)).fetchone()[0])
        count = len(shelf(db,learner,book,prune=True)) + int(open_board(db,learner) is not None)
        deficit = max(0,CAPACITY-count)
        db.execute('INSERT INTO cafe_stock_nights VALUES(?,?,?)',(learner,day,deficit))
        if deficit:
            db.execute("INSERT OR IGNORE INTO cafe_jobs(kind,owner_key,slot) VALUES('stock',?,?)",(learner,day))


def fill_step(db, learner, day):
    """In one transaction assign a reusable item, or return the durable request for one missing item."""
    with bank.transaction(db):
        night = db.execute('SELECT remaining FROM cafe_stock_nights WHERE learner=? AND day=?',(learner,day)).fetchone()
        if not night or not night[0]:
            return False
        book = json.loads(db.execute('SELECT snapshot FROM cafe_handbooks WHERE learner=?',(learner,)).fetchone()[0])
        ready = shelf(db,learner,book,prune=True)
        board = open_board(db,learner)
        held = ready + ([board] if board is not None else [])
        if len(held) >= CAPACITY:
            db.execute('UPDATE cafe_stock_nights SET remaining=0 WHERE learner=? AND day=?',(learner,day))
            return False
        seed = f'{learner}/{day}/{night[0]}/'
        def tie(value):
            return sha256((seed+value).encode()).hexdigest()
        tracks = Counter(r['track'] for r in held)
        track = min(book['range'],key=lambda t:(tracks[t],tie(t)))
        counts = Counter(r['skill'] for r in held if r['track']==track)
        levels = {}
        unseen = db.execute(f"""SELECT i.id,i.track,i.skill,i.serving_level AS level FROM practice_items i WHERE i.track=? AND {REVIEWED}
            AND NOT EXISTS(SELECT 1 FROM exposures e WHERE e.learner=? AND e.item_id=i.id)
            AND NOT EXISTS(SELECT 1 FROM cafe_question_stock s WHERE s.learner=? AND s.item_id=i.id)""",
            (track,learner,learner))
        candidate = min((r for r in unseen if in_range(book,r) and matches_level(db,learner,r,levels)),
                        key=lambda r:(counts[r['skill']],tie(r['id'])),default=None)
        if candidate is not None:
            db.execute('INSERT INTO cafe_question_stock VALUES(?,?)',(learner,candidate['id']))
            db.execute('UPDATE cafe_stock_nights SET remaining=remaining-1 WHERE learner=? AND day=?',(learner,day))
            return night[0]>1
        skills = [book['practiceFocus']['skill']] if book['practiceFocus'] else skills_for(track)
        skill = min(skills,key=lambda v:(counts[v],tie(v)))
        band = bank.target(db,learner,track,skill)['level']
        return {'request_id':'stock-'+tie(f'{track}/{skill}/{band}')[:40],'track':track,'skill':skill,
                'remaining':night[0]}


def store_prepared(db, learner, day, remaining, item_id):
    with bank.transaction(db):
        night = db.execute('SELECT remaining FROM cafe_stock_nights WHERE learner=? AND day=?',(learner,day)).fetchone()
        if not night or night[0]!=remaining:
            return bool(night and night[0])
        row = db.execute(f'SELECT i.id,i.track,i.skill,i.serving_level AS level FROM practice_items i WHERE i.id=? AND {REVIEWED}',(item_id,)).fetchone()
        if not row:
            raise ValueError('题目还没有通过复核')
        book = json.loads(db.execute('SELECT snapshot FROM cafe_handbooks WHERE learner=?',(learner,)).fetchone()[0])
        seen = db.execute('SELECT 1 FROM exposures WHERE learner=? AND item_id=?',(learner,item_id)).fetchone()
        held = len(shelf(db,learner,book,prune=True)) + int(open_board(db,learner) is not None)
        if held<CAPACITY and not seen and in_range(book,row):
            if not matches_level(db,learner,row,{}):
                # A submission arrived during authoring. Re-plan this same slot at its new level.
                return True
            db.execute('INSERT OR IGNORE INTO cafe_question_stock VALUES(?,?)',(learner,item_id))
        db.execute('UPDATE cafe_stock_nights SET remaining=remaining-1 WHERE learner=? AND day=?',(learner,day))
        return remaining>1


def take(db, learner, book, request_id):
    """Called in the board transaction. Only actual delivery creates an exposure."""
    ready = shelf(db,learner,book)
    if not ready:
        return None
    row=ready[0]
    bank.show_item(db,learner,row['id'],json.loads(row['body']),row['level'])
    db.execute("INSERT INTO cafe_reserve_items(learner,request_id,item_id,source) VALUES(?,?,?,'night_stock')",
               (learner,request_id,row['id']))
    db.execute('DELETE FROM cafe_question_stock WHERE learner=? AND item_id=?',(learner,row['id']))
    return row
