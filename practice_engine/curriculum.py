"""Versioned exam guides and small, subject-scoped packets for the model."""

import hashlib
import json
from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).with_name("knowledge")
EXAMS = ("eju", "toefl")
MAX_CONTEXT_CHARS = 2400


@lru_cache(maxsize=2)
def editions(exam):
    if exam not in EXAMS:
        raise ValueError("未知考试。")
    return tuple(json.loads(file.read_text(encoding="utf-8")) for file in sorted(ROOT.glob(exam + "-*.json")))


def check_library():
    total_subjects = total_topics = total_versions = 0
    for exam in EXAMS:
        ordered = sorted(editions(exam), key=lambda row: row["from"])
        if not ordered:
            raise ValueError(f"{exam} 缺少版本。")
        previous = None
        versions = set()
        for policy in ordered:
            start = date.fromisoformat(policy["from"])
            end = date.fromisoformat(policy["until"]) if policy["until"] else None
            date.fromisoformat(policy["verified_on"])
            if (
                policy["exam"] != exam
                or policy["version"] in versions
                or (end and end <= start)
                or (previous and (not previous["until"] or previous["until"] > policy["from"]))
            ):
                raise ValueError(f"{exam} 版本不唯一、区间重叠或日期顺序错误。")
            versions.add(policy["version"])
            previous = policy
            sources = policy["sources"]
            for url in sources.values():
                link = urlsplit(url)
                if link.scheme != "https" or not link.netloc:
                    raise ValueError(f"无效来源链接 {url}")
            if not policy["subjects"]:
                raise ValueError(f"{exam} 的科目目录为空。")
            for section, subject in policy["subjects"].items():
                if not subject["topics"]:
                    raise ValueError(f"{exam}/{section} 缺少考点目录。")
                for ref in [*policy["catalog_sources"], *subject.get("catalog_sources", [])]:
                    if ref not in sources:
                        raise ValueError(f"来源未登记 {ref}")
                for key, topic in subject["topics"].items():
                    packet = select(exam, section, key, policy["from"])
                    model_context(packet)
                    overrides = topic.get("design_by_level", {})
                    if not isinstance(overrides, dict) or any(band not in ("1", "2", "3") for band in overrides):
                        raise ValueError(f"{exam}/{section}/{key} 的分档命题建议须使用 1、2 或 3。")
                    for band in overrides:
                        model_context(select(exam, section, key, policy["from"], level=int(band)))
                    total_topics += 1
                total_subjects += 1
            total_versions += 1
    return {
        "versions": total_versions,
        "subject_entries": total_subjects,
        "topic_entries": total_topics,
        "max_context_characters": MAX_CONTEXT_CHARS,
    }


def edition(exam, on=None):
    day = date.today() if on is None else date.fromisoformat(on)
    eligible = [
        v
        for v in editions(exam)
        if v["exam"] == exam
        and date.fromisoformat(v["from"]) <= day
        and (not v["until"] or day < date.fromisoformat(v["until"]))
    ]
    if len(eligible) != 1:
        raise ValueError(f"{exam} 在 {day} 缺少唯一适用的已收录版本。")
    return eligible[0]


def catalog(exam, on=None):
    policy = edition(exam, on)
    subjects = {}
    for key, subject in policy["subjects"].items():
        subjects[key] = {
            "title": subject["title"],
            "scope": subject["scope"]["text"],
            "topics": {k: t["title"] for k, t in subject["topics"].items()},
        }
        if subject.get("catalog_note"):
            subjects[key]["details"] = subject["catalog_note"]
    return {
        "exam": exam,
        "title": policy["title"],
        "version": policy["version"],
        "effective_from": policy["from"],
        "verified_on": policy["verified_on"],
        "overview": policy["overview"]["text"],
        "format": policy["catalog_note"],
        "subjects": subjects,
        "sources": policy["sources"],
    }


def select(exam, subject_id, topic_id=None, on=None, *, level=None):
    if level is not None and (type(level) is not int or level not in (1, 2, 3) or topic_id is None):
        raise ValueError("查询分档命题建议需要指定考点和 1 至 3 的档位。")
    policy = edition(exam, on)
    subject = policy["subjects"].get(subject_id)
    if not subject or (topic_id is not None and topic_id not in subject["topics"]):
        raise ValueError(f"该版本没有知识条目 {exam}/{subject_id}/{topic_id or ''}。")
    base = f"{exam}/{subject_id}"

    def card(identifier, kind, entry):
        if not isinstance(entry, dict) or not isinstance(entry.get("text"), str) or not entry["text"].strip():
            raise ValueError(f"{identifier} 缺少知识文本。")
        selected = {"id": identifier, "kind": kind, "text": entry["text"]}
        if kind != "practice":
            source = entry.get("source")
            if not isinstance(source, str) or source not in policy["sources"]:
                raise ValueError(f"{identifier} 缺少已登记的事实来源。")
            selected["source"] = source
        return selected

    cards = [card(exam, "exam", policy["overview"]), card(base, "subject", subject["scope"])]
    if topic_id:
        key = base + "/" + topic_id
        topic = subject["topics"][topic_id]
        cards.append(card(key, "syllabus", topic["scope"]))
        for n, fact in enumerate(topic["facts"], 1):
            cards.append(card(f"{key}/fact-{n}", "fact", fact))
        design_id, design = key + "/design", topic["design"]
        if level is not None and str(level) in topic.get("design_by_level", {}):
            design_id += f"/level-{level}"
            design = topic["design_by_level"][str(level)]
        cards.append(card(design_id, "practice", {"text": design}))
    source_ids = sorted({c["source"] for c in cards if "source" in c})
    result = {
        "path": f"{base}/{topic_id}" if topic_id else base,
        "version": policy["version"],
        "effective_from": policy["from"],
        "effective_until_exclusive": policy["until"],
        "verified_on": policy["verified_on"],
        "cards": cards,
        "sources": {key: policy["sources"][key] for key in source_ids},
    }
    serialized = json.dumps(result, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    result["sha256"] = hashlib.sha256(serialized.encode()).hexdigest()
    return result


def for_item(track, skill, text_kind=None, *, level=None, on=None):
    if track == "eju-general":
        return select("eju", "general", skill, on, level=level)
    if track == "eju":
        return select("eju", "japanese", skill, on, level=level)
    if track == "toefl":
        return select("toefl", "reading", text_kind, on, level=level if text_kind else None)
    raise ValueError("该练习科目还没有知识路由。")


def model_context(packet, *, blind=False):
    # Official task names can reveal the intended reading genre. The blind reader infers it.
    hide_task = blind and not packet["path"].startswith("eju/general/")
    cards = [
        card
        for card in packet["cards"]
        if not (blind and card["kind"] == "practice") and not (hide_task and card["kind"] == "syllabus")
    ]
    context = {"version": packet["version"], "cards": cards}
    if len(json.dumps(context, ensure_ascii=False, separators=(",", ":"))) > MAX_CONTEXT_CHARS:
        raise ValueError(f"{packet['path']} 的知识超过 {MAX_CONTEXT_CHARS} 个字符，请拆分考点。")
    return context
