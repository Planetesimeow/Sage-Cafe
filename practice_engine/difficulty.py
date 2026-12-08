"""Replay submitted first answers to select subject and topic practice levels."""
from dataclasses import dataclass, field


@dataclass
class Progress:
    level: int = 1
    recent: list = field(default_factory=list)
    counted: int = 0
    established: bool = False

    def record(self, served, correct):
        # A win on a harder item also supports the current level. A miss on an
        # easier one also counts. The reverse carries no such evidence (e.g.
        # historical score-based deliveries, or a topic below the subject level).
        if (correct and served < self.level) or (not correct and served > self.level):
            self.recent.clear()
            return

        self.counted += 1
        self.recent.append(correct)
        self.recent = self.recent[-5:]
        last_two = self.recent[-2:]
        full = len(self.recent) == 5
        wins = sum(self.recent)
        next_level = self.level
        if self.level == 1 and last_two == [True, True]:
            next_level = 2
        elif self.level > 1 and (last_two == [False, False] or (full and wins <= 2)):
            next_level -= 1
        elif self.level == 2 and full and wins >= 4:
            next_level = 3

        if next_level != self.level:
            self.level = next_level
            self.recent.clear()
            self.established = True
        elif full:
            self.established = True


def progress_by_subject(db, learner, track):
    subject = Progress()
    topics = {}
    attempts = db.execute("""
        SELECT i.skill, e.band, e.choice = json_extract(i.body,'$.answer_index') AS correct
        FROM exposures e JOIN items i ON i.id=e.item_id
        WHERE e.learner=? AND i.track=? AND e.answered IS NOT NULL AND e.choice IS NOT NULL
        ORDER BY e.answered,e.rowid
    """, (learner, track))
    for skill, served, correct in attempts:
        previous = subject.level
        if skill not in topics:
            topics[skill] = Progress(previous)
        topics[skill].record(served, bool(correct))
        subject.record(served, bool(correct))
        if subject.level != previous:
            # Sparse topics inherit the new subject level with a fresh window.
            topics = {key: state for key, state in topics.items() if state.established}
    return subject, topics


def setup_item_calibration(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS item_difficulty (
            item_id TEXT PRIMARY KEY REFERENCES items(id),
            published_level INTEGER NOT NULL, level INTEGER NOT NULL CHECK(level BETWEEN 1 AND 3),
            samples INTEGER NOT NULL, correct INTEGER NOT NULL, batches INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS item_difficulty_voters (
            item_id TEXT NOT NULL REFERENCES items(id), participant TEXT NOT NULL,
            PRIMARY KEY(item_id,participant));
        CREATE VIEW IF NOT EXISTS practice_items AS
            SELECT i.*, i.rowid AS item_sequence, COALESCE(d.level, i.level) AS serving_level
            FROM items i LEFT JOIN item_difficulty d
            ON d.item_id=i.id AND d.published_level=i.level;
    """)


def record_item_answer(db, learner, exposure, correct):
    """Called inside the first-submission transaction. Preserve the editorial review."""
    served = exposure['band']
    if exposure['target_level'] != served:
        return  # Includes legacy rows whose target is unknown.
    identity, _, scope = learner.rpartition(':')
    if scope.startswith('demo.'):
        return
    participant = identity if identity and scope.startswith('personal.') else learner
    key = exposure['item_id']
    published = exposure['published_level']
    state = db.execute("SELECT * FROM item_difficulty WHERE item_id=? AND published_level=?",
                       (key, published)).fetchone()
    current = state['level'] if state else published
    if served != current:
        return  # A previously opened question may have been reclassified since delivery.
    vote = db.execute("INSERT INTO item_difficulty_voters VALUES(?,?) ON CONFLICT DO NOTHING",
                      (key, participant))
    if not vote.rowcount:
        return

    samples = (state['samples'] if state else 0) + 1
    wins = (state['correct'] if state else 0) + int(correct)
    batches = state['batches'] if state else 0
    if samples == 30:
        if wins <= 12:
            current = min(3, current + 1)
        elif wins >= 27:
            current = max(1, current - 1)
        samples = wins = 0
        batches += 1
    db.execute("""INSERT INTO item_difficulty(item_id,published_level,level,samples,correct,batches)
        VALUES(?,?,?,?,?,?) ON CONFLICT(item_id) DO UPDATE SET published_level=excluded.published_level,
        level=excluded.level,samples=excluded.samples,correct=excluded.correct,batches=excluded.batches""",
        (key, published, current, samples, wins, batches))
