"""Publication and genre metadata for the bundled exercises, separate from model reports."""
import json
from pathlib import Path

from . import curriculum
from .items import TEXT_KINDS, check_item, compact, foundation_load_issue, item_id

# These expressions expect items AS i. Retiring a question affects future selection only.
REVIEWED = """i.state='approved' AND json_extract(i.review,'$.published_level')=i.level
    AND ((json_type(i.review,'$.blind_review')='object' AND json_extract(i.review,'$.integrity.sound')=1)
         OR (i.source='bundled-editorial' AND json_extract(i.review,'$.editorial_review.decision')='approved'))
    AND NOT EXISTS (SELECT 1 FROM item_catalog c WHERE c.item_id=i.id AND c.retirement IS NOT NULL)"""
TEXT_KIND = """COALESCE(json_extract(i.review,'$.blind_review.text_kind'),
    json_extract(i.review,'$.editorial_review.text_kind'), (SELECT c.text_kind FROM item_catalog c WHERE c.item_id=i.id))"""


def load_starters(db):
    """Called inside the same transaction as the original reference bank import."""
    catalog = json.loads(Path(__file__).with_name("starter-library.json").read_text(encoding="utf-8"))
    for entry in catalog["items"]:
        item = check_item(entry["body"])
        if item_id(item) != entry["reviewed_id"]:
            raise ValueError("随包题内容已改变，需要重新核对答案和档位")
        if item["level"] == 1 and (issue := foundation_load_issue(item)):
            raise ValueError(issue)
        kind = entry["text_kind"]
        if kind not in TEXT_KINDS[item["track"]] or not entry["check"] or not entry["sources"]:
            raise ValueError("随包题缺少体裁、来源或复核依据")
        packet = curriculum.for_item(item["track"], item["skill"], kind, level=item["level"], on=catalog["checked_on"])
        review = {"published_level": item["level"], "editorial_review": {
            "decision": "approved", "reviewer": catalog["reviewer"], "checked_on": catalog["checked_on"],
            "text_kind": kind, "check": entry["check"], "curriculum_path": packet["path"],
            "curriculum_version": packet["version"],
            "sources": {key: packet["sources"][key] for key in entry["sources"]}}}
        db.execute("""INSERT OR IGNORE INTO items(id,track,skill,level,body,source,state,review,created)
            VALUES(?,?,?,?,?,?,'approved',?,?)""", (entry["reviewed_id"], item["track"], item["skill"], item["level"],
            compact(item), "bundled-editorial", compact(review), catalog["checked_on"]))

    # Exact IDs also cover a known withdrawn population item if an older installation imported it.
    # Existing item bodies, grades, draft decisions and historical reports keep their original values.
    for key, entry in catalog["legacy_catalog"].items():
        db.execute("""INSERT OR IGNORE INTO item_catalog(item_id,text_kind,retirement)
            SELECT id,?,? FROM items WHERE id=?""", (entry["text_kind"], entry.get("retirement"), key))
