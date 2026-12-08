"""SQLite question bank, exposure history and first-attempt adaptation."""

import json
import math
import re
import sqlite3
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime, timezone

from . import curriculum, difficulty, library
from .deepseek import (INTEGRITY_VERSION, REVIEW_ORDER_SALT, VERSION, Flash, ServiceError, TruncatedOutput,
                      audit_material, option_order, review_item, write_item)
from .items import ACADEMIC_OPERATIONS, GENERAL_OPERATIONS, LIVE_OPERATIONS, POPULATION_DESIGNS, TEXT_KINDS, TRACKS, Invalid, check_item, compact, digest, duplicate, item_id, neighbors, population_figures, public, skills_for


SCALES = {
    "eju-general-200": ("eju-general", 0, 200, 1),
    "eju-reading-200": ("eju", 0, 200, 1),
    "eju-japanese-400": ("eju", 0, 400, 1),
    "toefl-reading-6": ("toefl", 1, 6, 0.5),
    "toefl-reading-30": ("toefl", 0, 30, 1),
    "toefl-overall-6": ("toefl", 1, 6, 0.5),
    "toefl-total-120": ("toefl", 0, 120, 1),
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def open_bank(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=12)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS items (
            id TEXT PRIMARY KEY, track TEXT NOT NULL, skill TEXT NOT NULL, level INTEGER NOT NULL,
            body TEXT NOT NULL, source TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'draft'
            CHECK (state IN ('draft','approved','rejected')), review TEXT, created TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS item_catalog (
            item_id TEXT PRIMARY KEY REFERENCES items(id) ON DELETE CASCADE,
            text_kind TEXT NOT NULL, retirement TEXT);
        CREATE INDEX IF NOT EXISTS selection ON items(track,skill,level,state);
        CREATE TABLE IF NOT EXISTS scores (
            id INTEGER PRIMARY KEY, learner TEXT NOT NULL, track TEXT NOT NULL, scale TEXT NOT NULL,
            score REAL NOT NULL, exam_date TEXT NOT NULL,
            UNIQUE(learner,track,scale,score,exam_date));
        CREATE TABLE IF NOT EXISTS exposures (
            learner TEXT NOT NULL, item_id TEXT NOT NULL REFERENCES items(id), shown TEXT NOT NULL,
            band INTEGER NOT NULL, option_order TEXT NOT NULL, choice INTEGER, answered TEXT,
            target_level INTEGER CHECK(target_level BETWEEN 1 AND 3),
            PRIMARY KEY(learner,item_id));
        CREATE TABLE IF NOT EXISTS generation_requests (
            learner TEXT NOT NULL, request_id TEXT NOT NULL, track TEXT NOT NULL, skill TEXT NOT NULL,
            level INTEGER NOT NULL, theme TEXT NOT NULL, operation TEXT NOT NULL, text_kind TEXT,
            owner TEXT, lease_until REAL NOT NULL DEFAULT 0,
            item_id TEXT UNIQUE, prepared_item_id TEXT REFERENCES items(id), PRIMARY KEY(learner,request_id),
            FOREIGN KEY (learner,item_id) REFERENCES exposures(learner,item_id));
    """)
    if not any(r["name"] == "text_kind" for r in db.execute("PRAGMA table_info(generation_requests)")):
        with transaction(db):
            if not any(r["name"] == "text_kind" for r in db.execute("PRAGMA table_info(generation_requests)")):
                db.execute("ALTER TABLE generation_requests ADD COLUMN text_kind TEXT")
    if not any(r["name"] == "prepared_item_id" for r in db.execute("PRAGMA table_info(generation_requests)")):
        with transaction(db):
            if not any(r["name"] == "prepared_item_id" for r in db.execute("PRAGMA table_info(generation_requests)")):
                db.execute("ALTER TABLE generation_requests ADD COLUMN prepared_item_id TEXT REFERENCES items(id)")
    if not any(r["name"] == "target_level" for r in db.execute("PRAGMA table_info(exposures)")):
        with transaction(db):
            if not any(r["name"] == "target_level" for r in db.execute("PRAGMA table_info(exposures)")):
                # Old exposures retain their served band; the target at delivery was not recorded.
                db.execute("ALTER TABLE exposures ADD COLUMN target_level INTEGER CHECK(target_level BETWEEN 1 AND 3)")
    difficulty.setup_item_calibration(db)
    return db


@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def records(db, track, state="approved"):
    rows = db.execute("SELECT body FROM items WHERE track=? AND state=? ORDER BY rowid",
                      (track, state))
    return [json.loads(r[0]) for r in rows]


def add_drafts(db, batch, source):
    ids = []
    with transaction(db):
        for item in batch:
            check_item(item)
            key = item_id(item)
            existing = db.execute("SELECT state FROM items WHERE id=?", (key,)).fetchone()
            if existing and existing["state"] == "rejected":
                raise Invalid("this unchanged draft was previously rejected")
            if not existing:
                pool = records(db, item["track"]) + records(db, item["track"], "draft")
                for other in pool:
                    cause = duplicate(item, other)
                    if cause:
                        raise Invalid(f"{cause} ({item_id(other)[:12]})")
                db.execute("INSERT INTO items (id,track,skill,level,body,source,created) "
                           "VALUES (?,?,?,?,?,?,?)",
                           (key, item["track"], item["skill"], item["level"],
                            compact(item), source, now()))
            ids.append(key)
    return ids


def assess_candidate(client, item, references, *, exact_level=False, allowed_kinds=(), packet=None):
    packet = packet or curriculum.for_item(item["track"], item["skill"], level=item["level"])
    if exact_level:
        # The two readers see separate prompts. Neither needs the other reader's answer.
        with ThreadPoolExecutor(max_workers=2) as workers:
            blind = workers.submit(review_item, client, item, references, preselected=True, packet=packet, exact_level=True)
            checker = workers.submit(audit_material, client, item, packet=packet)
            report, reasons = blind.result()
            integrity = checker.result()
    else:
        report, reasons = review_item(client, item, references, packet=packet)
        integrity = audit_material(client, item, packet=packet) if not reasons or reasons == ["difficulty_mismatch"] else None
    if allowed_kinds and report.get("text_kind") not in allowed_kinds:
        reasons.append("text_kind_mismatch")
    publishable = not reasons or (not exact_level and reasons == ["difficulty_mismatch"])
    if integrity is not None and not integrity["sound"]:
        reasons.append("inconsistent_or_underspecified_material")
        publishable = False
    published_level = report["level"] if publishable else None
    return {"rubric": VERSION, "curriculum": packet, "model": client.calls[-1].get("returned_model"),
            "reference_ids": [item_id(r) for r in references], "blind_review": report, "reasons": reasons,
            "requested_level": item["level"], "published_level": published_level,
            "integrity_rubric": INTEGRITY_VERSION, "integrity": integrity}


def review_draft(db, client, key):
    row = db.execute("SELECT state,body FROM items WHERE id=?", (key,)).fetchone()
    if not row or row["state"] != "draft":
        raise Invalid("a pending draft ID is required")
    item = json.loads(row["body"])
    references = neighbors(item, records(db, item["track"]))
    decision = assess_candidate(client, item, references)
    published_level = decision["published_level"]
    with transaction(db):
        current = neighbors(item, records(db, item["track"]))
        if [item_id(r) for r in current] != decision["reference_ids"]:
            raise Invalid("related questions changed during review; this draft is still pending")
        state = "approved" if published_level is not None else "rejected"
        updated = db.execute("UPDATE items SET state=?,level=?,review=? WHERE id=? AND state='draft'",
                             (state, published_level or item["level"], compact(decision), key))
        if not updated.rowcount:
            raise Invalid("draft was already decided")
    return decision


def generate(db, client, track, skill, level, brief=""):
    """Author and review a reference item for existing bank-maintenance callers."""
    pool = records(db, track) + records(db, track, "draft")
    avoid = [{"topic": r["topic"], "pattern": r["pattern"]} for r in pool]
    item = write_item(client, track, skill, level, avoid, brief)
    key, = add_drafts(db, [item], "DeepSeek/" + VERSION)
    return key, item, review_draft(db, client, key)


def set_score(db, learner, scale, score, exam_date):
    if scale not in SCALES:
        raise Invalid("unknown score scale")
    track, low, high, step = SCALES[scale]
    if not math.isfinite(score) or not low <= score <= high or (score - low) % step:
        raise Invalid(f"score must be between {low} and {high} in steps of {step:g}")
    try:
        day = date.fromisoformat(exam_date)
    except ValueError:
        raise Invalid("exam date must use YYYY-MM-DD") from None
    if day > date.today():
        raise Invalid("the score date is in the future")
    db.execute("INSERT OR IGNORE INTO scores(learner,track,scale,score,exam_date) VALUES(?,?,?,?,?)",
               (learner, track, scale, score, day.isoformat()))


def target_levels(db, learner, track):
    """Read the subject's first answers once when selecting among multiple topics."""
    subject, topics = difficulty.progress_by_subject(db, learner, track)
    return {skill: topics.get(skill, subject).level for skill in skills_for(track)}


def target(db, learner, track, skill):
    if track not in TRACKS or skill not in skills_for(track):
        raise Invalid("unknown track or skill")
    subject, topics = difficulty.progress_by_subject(db, learner, track)
    state = topics.get(skill, subject)
    return {"level": state.level, "prior": "first_attempts", "diagnostic": not state.established,
            "counted_attempts": state.counted, "current_window": len(state.recent)}


def show_item(db, learner, key, item, band):
    order = option_order(item, "practice:" + learner)
    wanted = target(db, learner, item["track"], item["skill"])["level"]
    db.execute("INSERT INTO exposures(learner,item_id,shown,band,target_level,option_order) VALUES(?,?,?,?,?,?)",
               (learner, key, now(), band, wanted, compact(order)))
    return student_view(item, key, band, order)


def student_view(item, key, band, order):
    view = public(item)
    view["options"] = [item["options"][idx] for idx in order]
    return {"item_id": key, "level": band, **view}


def next_from_bank(db, learner, track, skill):
    """Exercise reference-bank delivery in the offline bank and import diagnostics."""
    with transaction(db):
        band = target(db, learner, track, skill)["level"]
        row = db.execute(f"""
            SELECT i.id,i.body FROM practice_items i WHERE i.track=? AND i.skill=? AND i.serving_level=?
              AND {library.REVIEWED} AND NOT EXISTS
                 (SELECT 1 FROM exposures e WHERE e.learner=? AND e.item_id=i.id)
            ORDER BY (SELECT COUNT(*) FROM exposures e WHERE e.item_id=i.id),i.item_sequence LIMIT 1
        """, (track, skill, band, learner)).fetchone()
        if not row:
            return {"gap": {"track": track, "skill": skill, "level": band}}
        item = json.loads(row["body"])
        return show_item(db, learner, row["id"], item, band)


THEMES = ("community events", "arts and design", "language and communication", "campus services",
          "local history", "the natural world", "learning and teaching", "transport and public space",
          "craft and materials", "everyday technology", "volunteering", "libraries and publishing")


def choose_direction(db, learner, track, skill, band, key, operations, tried_themes=(), tried_operations=()):
    themes = dict(db.execute("SELECT theme,COUNT(*) FROM generation_requests WHERE learner=? AND track=? "
                             "GROUP BY theme", (learner, track)))
    tasks = dict(db.execute("SELECT operation,COUNT(*) FROM generation_requests WHERE learner=? "
                            "AND track=? AND skill=? AND level=? GROUP BY operation", (learner, track, skill, band)))
    subject = track == "eju-general"
    domains = ("two comparable cases", "a brief source record", "a hypothetical change", "an evidence-based claim") if subject else THEMES
    theme = min((t for t in domains if t not in tried_themes), key=lambda t: (themes.get(t, 0), digest(key + t)))
    operation = min((op for op in operations if op not in tried_operations),
                    key=lambda op: (tasks.get(op, 0), digest(key + op)))
    return theme, operation


def available_text_kinds(db, learner, track, key):
    if len(TEXT_KINDS[track]) == 1:
        return list(TEXT_KINDS[track])
    rows = list(db.execute("SELECT text_kind,COUNT(*) AS n,MAX(rowid) AS latest FROM generation_requests "
                           "WHERE learner=? AND track=? AND request_id!=? AND text_kind IS NOT NULL AND "
                           "(item_id IS NOT NULL OR prepared_item_id IS NOT NULL OR lease_until>?) GROUP BY text_kind ORDER BY latest DESC",
                           (learner, track, key, time.time())))
    counts = {r["text_kind"]: r["n"] for r in rows}
    last = rows[0]["text_kind"] if rows else None
    eligible = [kind for kind in TEXT_KINDS[track] if kind != last]
    least = min(counts.get(kind, 0) for kind in eligible)
    return [kind for kind in eligible if counts.get(kind, 0) == least]


def claim_request(db, learner, track, skill, key, owner, prepare_new=None):
    with transaction(db):
        row = db.execute("SELECT * FROM generation_requests WHERE learner=? AND request_id=?",
                         (learner, key)).fetchone()
        if row is None and prepare_new is not None:
            prepare_new()
        if skill is None:
            if row:
                skill = row["skill"]
            else:
                counts = dict(db.execute("SELECT skill,COUNT(*) FROM generation_requests WHERE learner=? AND track=? "
                                         "AND (item_id IS NOT NULL OR prepared_item_id IS NOT NULL OR lease_until>?) GROUP BY skill", (learner,track,time.time())))
                skill = min(skills_for(track), key=lambda s: (counts.get(s, 0), digest(key + s)))
        if row:
            if (row["track"], row["skill"]) != (track, skill):
                raise Invalid("this request ID belongs to a different track or skill")
            if row["prepared_item_id"]:
                return {"request_id":key,"status":"prepared","item_id":row["prepared_item_id"]}
            if row["item_id"]:
                shown = db.execute("SELECT i.body,e.option_order FROM exposures e JOIN items i ON i.id=e.item_id "
                                   "WHERE e.learner=? AND e.item_id=?", (learner, row["item_id"])).fetchone()
                result = student_view(json.loads(shown["body"]), row["item_id"], row["level"], json.loads(shown["option_order"]))
                return {**result, "request_id": key, "status": "ready"}
            if row["owner"] and row["lease_until"] > time.time():
                return {"request_id": key, "status": "in_progress"}
        allowed_kinds = available_text_kinds(db, learner, track, key)
        text_kind = row["text_kind"] if row and row["text_kind"] in allowed_kinds else min(allowed_kinds, key=lambda k: digest(key + k))
        band = target(db, learner, track, skill)["level"]
        if track == "eju-general":
            operations = GENERAL_OPERATIONS[band]
        elif text_kind == "academic":
            operations = ACADEMIC_OPERATIONS[skill, band]
        else:
            operations = LIVE_OPERATIONS[skill, band]
        if row and row["level"] == band:
            theme, operation = row["theme"], row["operation"]
            # Rebind an old built-in direction if a pending TOEFL request changes writing genre.
            # Preserve custom directions and completed questions from earlier versions.
            if (track == "toefl" and operation not in operations
                    and operation in LIVE_OPERATIONS[skill, band] + ACADEMIC_OPERATIONS[skill, band]):
                _, operation = choose_direction(db, learner, track, skill, band, key, operations)
        else:
            theme, operation = choose_direction(db, learner, track, skill, band, key, operations)
            if row is None:
                db.execute("INSERT INTO generation_requests(learner,request_id,track,skill,level,theme,operation) "
                           "VALUES(?,?,?,?,?,?,?)", (learner, key, track, skill, band, theme, operation))
            else:
                db.execute("UPDATE generation_requests SET level=?,theme=? WHERE learner=? AND request_id=?",
                           (band, theme, learner, key))
        # A crashed worker's reservation expires. Only the current owner can commit a delivery.
        db.execute("UPDATE generation_requests SET owner=?,lease_until=?,text_kind=?,operation=? WHERE learner=? AND request_id=?",
                   (owner, time.time() + 1200, text_kind, operation, learner, key))
        return {"level": band, "skill": skill, "theme": theme, "operation": operation, "operations": operations,
                "text_kind": text_kind, "allowed_kinds": allowed_kinds, "resumed": row is not None}


def comparison_pool(db, learner, track):
    pool = db.execute("SELECT body FROM items WHERE track=? ORDER BY rowid", (track,))
    # Keep social studies material out of language exercises and vice versa.
    history = db.execute("SELECT i.body FROM exposures e JOIN items i ON i.id=e.item_id "
                         "WHERE e.learner=? AND (i.track='eju-general')=(?='eju-general') ORDER BY e.shown,e.rowid", (learner,track))
    return [json.loads(r[0]) for r in pool], [json.loads(r[0]) for r in history]


def fresh_references(item, pool, history):
    for other in pool:
        cause = duplicate(item, other)
        if cause:
            raise Invalid(cause)
    # Reserve two comparison slots for the learner's own history, including older material.
    chosen = {item_id(ref): ref for ref in neighbors(item, history, limit=2, same_track=False)}
    for ref in neighbors(item, pool):
        chosen.setdefault(item_id(ref), ref)
        if len(chosen) == 6:
            break
    return neighbors(item, chosen.values(), same_track=False)


def next_question(db, learner, track, skill=None, *, request_id=None, client_factory=None, prepare_new=None, prepare_only=False):
    """Author and independently review one exercise. Nightly preparation does not expose it."""
    if (not isinstance(learner, str) or not learner.strip() or track not in TRACKS
        or (skill not in skills_for(track) and not (skill is None and track == "eju-general"))):
        raise Invalid("valid learner, track and skill are required")
    key = uuid.uuid4().hex if request_id is None else request_id
    if not isinstance(key, str) or not key.strip() or len(key) > 128:
        raise Invalid("request ID must have 1–128 characters")
    owner = uuid.uuid4().hex
    plan = claim_request(db, learner, track, skill, key, owner, prepare_new)
    if "status" in plan:
        return plan
    band, theme, operation, skill = plan["level"], plan["theme"], plan["operation"], plan["skill"]
    tried_themes, tried_operations = {theme}, {operation}
    failures, previous, hint, client = [], [], "", None
    try:
        population_plans = []
        if (track, skill, band) == ("eju-general", "population-change", 3):
            counts = dict(db.execute("""SELECT COALESCE(json_extract(review,'$.generation.fictional_figures.design'),
                'bounds_and_correction') AS design,COUNT(*) FROM items WHERE track=? AND skill=? AND level=?
                AND json_type(review,'$.generation.fictional_figures')='object' GROUP BY 1""", (track, skill, band)))
            population_plans = sorted(POPULATION_DESIGNS, key=lambda name: (counts.get(name, 0), digest(owner + name)))
        packet = curriculum.for_item(track, skill, plan["text_kind"], level=band)
        client = (client_factory or Flash)(max_calls=12)
        anchors = [r[0] for r in db.execute(f"""SELECT json_extract(i.body,'$.pattern') FROM practice_items i
            WHERE i.track=? AND i.skill=? AND i.level=? AND i.serving_level=i.level AND {library.REVIEWED}
            AND (i.track!='toefl' OR {library.TEXT_KIND}=?) ORDER BY i.item_sequence DESC LIMIT 2""",
            (track, skill, band, plan["text_kind"]))]
        for attempt in range(1, 4):
            if attempt > 1:
                # A rejected draft should lead to a new idea, including a different domain and task.
                theme, operation = choose_direction(db, learner, track, skill, band, key, plan["operations"],
                                                    tried_themes, tried_operations)
                tried_themes.add(theme)
                tried_operations.add(operation)
            pool, history = comparison_pool(db, learner, track)
            avoid = {item_id(r): {"topic": r["topic"], "pattern": r["pattern"]}
                     for r in [*pool[-6:], *history[-5:], *previous[-2:]]}
            brief = (f"Create an entirely new situation in the broad domain of {theme}. "
                     "Develop new evidence, reasoning and distractors within the assigned text kind. "
                     "Use the history only to avoid past scenarios and reasoning patterns.")
            if hint:
                brief += " Use a different premise and correct the last issue: " + hint[:550]
            numbers = (population_figures(f"{owner}/{attempt}", population_plans[attempt - 1])
                       if population_plans else None)
            try:
                item = write_item(client, track, skill, band, list(avoid.values()), brief,
                                  design=operation, text_kind=plan["text_kind"], anchors=anchors, packet=packet,
                                  fictional_figures=numbers)
                repeated_attempt = any(duplicate(item, earlier) for earlier in previous)
                previous.append(item)
                if repeated_attempt:
                    raise Invalid("reused a discarded candidate's scenario or material")
                references = fresh_references(item, pool, history)
                # The two TOEFL reading tasks have distinct official knowledge cards.
                # EJU reading genres share one skill-specific syllabus card.
                allowed = (plan["text_kind"],) if track == "toefl" else plan["allowed_kinds"]
                decision = assess_candidate(client, item, references, exact_level=True, allowed_kinds=allowed, packet=packet)
                if decision["reasons"]:
                    blind = decision["blind_review"]
                    integrity = decision["integrity"]
                    detail = integrity["issue_zh"] if integrity and not integrity["sound"] else blind["comment_zh"]
                    reason = ", ".join(decision["reasons"])
                    failures.append(reason)
                    hint = f"{reason}; blind {blind['skill']} level {blind['level']}, genre {blind.get('text_kind')}. {detail}"
                    if track == "eju-general" and band == 3 and "difficulty_mismatch" in decision["reasons"]:
                        # Give actionable failure categories without teaching the writer the discarded solution.
                        hint = (f"{reason}. Independent review found level {blind['level']}. Choose a fresh subject "
                                "case and make two independent judgments necessary. Check all four choices against "
                                "the new data and use exact, contiguous quotations for evidence.")
                    continue
                new_id = item_id(item)
                with transaction(db):
                    reservation = db.execute("SELECT owner FROM generation_requests WHERE learner=? AND request_id=?",
                                             (learner, key)).fetchone()
                    if reservation["owner"] != owner:
                        return {"request_id": key, "status": "in_progress"}
                    if not prepare_only and target(db, learner, track, skill)["level"] != band:
                        return {"request_id": key, "status": "unavailable", "generation_failures": ["practice level changed"]}
                    current_pool, current_history = comparison_pool(db, learner, track)
                    current = fresh_references(item, current_pool, current_history)
                    if [item_id(r) for r in current] != decision["reference_ids"]:
                        raise Invalid("nearby reference material changed during review")
                    actual_kind = decision["blind_review"]["text_kind"]
                    decision["generation"] = {"theme": theme, "operation": operation, "proposed_text_kind": plan["text_kind"],
                                              "text_kind": actual_kind, "attempts": attempt,
                                              "calls": list(client.calls)}
                    if numbers is not None:
                        decision["generation"]["fictional_figures"] = numbers
                    db.execute("INSERT INTO items(id,track,skill,level,body,source,state,review,created) "
                               "VALUES(?,?,?,?,?,?,'approved',?,?)",
                               (new_id, track, skill, band, compact(item), "DeepSeek/live/" + VERSION, compact(decision), now()))
                    if prepare_only:
                        db.execute("UPDATE generation_requests SET prepared_item_id=?,theme=?,operation=?,text_kind=?,owner=NULL,lease_until=0 "
                                   "WHERE learner=? AND request_id=?", (new_id,theme,operation,actual_kind,learner,key))
                        return {"request_id":key,"status":"prepared","item_id":new_id}
                    view = show_item(db, learner, new_id, item, band)
                    db.execute("UPDATE generation_requests SET item_id=?,theme=?,operation=?,text_kind=?,owner=NULL,lease_until=0 "
                               "WHERE learner=? AND request_id=?", (new_id, theme, operation, actual_kind, learner, key))
                    return {**view, "request_id": key, "status": "ready"}
            except (Invalid, TruncatedOutput) as exc:
                hint = str(exc)
                failures.append(hint)
    except (ServiceError, ValueError) as exc:
        failures.append(str(exc))
    finally:
        db.execute("UPDATE generation_requests SET owner=NULL,lease_until=0 "
                   "WHERE learner=? AND request_id=? AND owner=?", (learner, key, owner))
    return {"request_id": key, "status": "unavailable", "level": band, "generation_failures": failures,
            "model_calls": len(client.calls) if client is not None else 0}


_NOTE_LETTER = r"[A-DＡ-Ｄ]"
_NOTE_ALNUM = r"[A-Za-z0-9Ａ-Ｚａ-ｚ０-９]"
_NOTE_LETTERS = rf"{_NOTE_LETTER}(?:[ \t]*[、/和与或及][ \t]*{_NOTE_LETTER})*"
_NOTE_LABEL = re.compile(
    rf"^\s*(?:选项\s*)?(?:(?:{_NOTE_LETTER}|\*\*{_NOTE_LETTER}\*\*)"
    rf"(?:\s*项)?\s*(?:[:：]|[.．](?!{_NOTE_ALNUM})|、(?!\s*(?:选项\s*)?{_NOTE_LETTER}(?!{_NOTE_ALNUM})))"
    rf"|[（(]\s*{_NOTE_LETTER}\s*[）)]\s*[:：]?)\s*"
)
_NOTE_REFERENCE = re.compile(
    r'「[^」]*」|『[^』]*』|“[^”]*”|"[^"]*"'
    rf"|(?P<reference>选项[ \t]*{_NOTE_LETTERS}(?!{_NOTE_ALNUM})"
    rf"|(?<!{_NOTE_ALNUM}){_NOTE_LETTERS}[ \t]*(?:[两三四])?项(?!目)"
    rf"|选[ \t]*{_NOTE_LETTERS}(?=[ \t]*(?:[。！？；，、.!?;,）)]|$)))"
)


def student_choice_notes(item, notes, student_order):
    # Stored notes are indexed in author order, but legacy wording uses blind-review letters.
    student_labels = dict(zip(student_order, "ABCD"))
    review_letters = "".join(student_labels[idx] for idx in option_order(item, REVIEW_ORDER_SALT))
    letter_map = str.maketrans("ABCDＡＢＣＤ", review_letters * 2)

    def relabel_reference(match):
        # Material quoted in an explanation can itself contain letter labels.
        return match[0].translate(letter_map) if match["reference"] else match[0]

    rendered = []
    for idx in student_order:
        note = _NOTE_LABEL.sub("", notes[idx], count=1)
        note = _NOTE_REFERENCE.sub(relabel_reference, note)
        rendered.append(f"{student_labels[idx]}：{note}")
    return rendered


def answer(db, learner, key, displayed_choice):
    if type(displayed_choice) is not int or displayed_choice not in range(4):
        raise Invalid("expected a choice from A to D")
    with transaction(db):
        row = db.execute("SELECT e.*,i.body,i.review,i.level AS published_level FROM exposures e JOIN items i ON i.id=e.item_id "
                         "WHERE e.learner=? AND e.item_id=?", (learner, key)).fetchone()
        if not row:
            raise Invalid("this question has not been shown to this learner")
        order = json.loads(row["option_order"])
        choice = order[displayed_choice]
        if row["choice"] is not None and row["choice"] != choice:
            raise Invalid("the first answer has already been recorded")
        item = json.loads(row["body"])
        if row["choice"] is None:
            db.execute("UPDATE exposures SET choice=?,answered=? WHERE learner=? AND item_id=?",
                       (choice, now(), learner, key))
            difficulty.record_item_answer(db, learner, row, choice == item["answer_index"])
        reviewed = json.loads(row["review"])
    return answer_feedback(item, reviewed, order, choice)


def answer_feedback(item, reviewed, order, choice):
    """Render either a first answer or a later review in the learner's option order."""
    notes = item if "editorial_review" in reviewed else reviewed.get("blind_review", reviewed)
    return {"correct": choice == item["answer_index"],
            "correct_option": "ABCD"[order.index(item["answer_index"])],
            "evidence": notes["evidence"],
            "choice_notes_zh": student_choice_notes(item, notes["choice_notes_zh"], order)}


def calibration(db):
    return [dict(row) for row in db.execute("""
        SELECT i.id,i.track,i.skill,e.band AS level,e.target_level AS learner_level,COUNT(*) AS first_attempts,
          SUM(e.choice=json_extract(i.body,'$.answer_index')) AS correct
        FROM exposures e JOIN items i ON e.item_id=i.id WHERE e.answered IS NOT NULL
        GROUP BY i.id,e.band,e.target_level ORDER BY i.track,e.band,i.id,e.target_level
    """)]


def calibration_by_design(db):
    return [dict(row) for row in db.execute("""
        SELECT r.track,r.skill,r.level,r.operation,COUNT(*) AS first_attempts,
               COUNT(DISTINCT e.learner) AS learners,
               SUM(e.choice=json_extract(i.body,'$.answer_index')) AS correct
        FROM generation_requests r JOIN items i ON i.id=COALESCE(r.item_id,r.prepared_item_id)
        JOIN exposures e ON e.item_id=i.id
        WHERE e.answered IS NOT NULL
        GROUP BY r.track,r.skill,r.level,r.operation ORDER BY r.track,r.skill,r.level,r.operation
    """)]
