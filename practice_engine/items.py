"""Reading tracks, the authoring contract, and inexpensive duplicate checks."""

import hashlib
import json
import random
import re
import unicodedata
from decimal import Decimal

from . import curriculum


TRACKS = {
    "eju": "EJU 日本語・読解. Write natural Japanese prose, directions and options. "
           "Use an explanatory, argumentative or campus text.",
    "toefl": "TOEFL iBT 2026 reading practice, Read in Daily Life or Read an Academic Passage. "
             "Write natural English throughout the student-facing content.",
    "eju-general": "EJU 総合科目 (Japan and the World), Japanese-language practice. The reasoning must depend on the selected subject concept.",
}
SKILLS = {
    "detail": "Locate and apply information explicitly stated in the passage.",
    "inference": "Infer an unstated implication from textual evidence.",
}
def skills_for(track):
    if track == "eju-general":
        topics = curriculum.edition("eju")["subjects"]["general"]["topics"]
        return {key: topic["title"] for key, topic in topics.items() if topic["facts"]}
    return SKILLS


GENERAL_LEVELS = {
    1: "Recognize one basic subject concept in one straightforward source or observation.",
    2: "Make one judgment by applying a subject concept to a comparison, sequence, or short calculation. "
       "Adjusting a nominal value for a price change and interpreting the result is level 2.",
    3: "Make two independent subject judgments using different evidence and reasoning. Each alone leaves two choices. "
       "Repeating one calculation twice or applying several conditions to a single decision is level 2.",
}
GENERAL_OPERATIONS = {
    1: ("Identify an example of the concept.", "Classify one piece of evidence.", "Identify a single relationship."),
    2: ("Use a concept to interpret a comparison.", "Check a claimant's conclusion against the evidence.",
        "Find which application of the concept fits the given case."),
    3: ("Test two claims against separate sources.", "Judge a general claim and an independent counterfactual.",
        "Distinguish two independently consequential conditions in the source."),
}
TEXT_KINDS = {
    "eju-general": {"subject_material": "A self-contained original source, case, timeline or small table for a social-studies problem."},
    "toefl": {
        "daily_life": "A real-world message directed to a reader, such as correspondence, an announcement or instructions.",
        "academic": "A short academic passage explaining a phenomenon, discovery, argument or study. "
                    "Use observations, research findings or historical evidence for the question.",
    },
    "eju": {
        "explanation": "説明文。一般的な現象や仕組みを具体例とともに解き明かす文章。",
        "viewpoint": "意見文。筆者が自らの見方や主張を示し、理由を展開する文章。",
        "practical": "実用文。特定の読み手が行動のために使う案内、お知らせ、連絡文など。",
    },
}
LEVELS = {
    1: "One local clue, familiar wording and a direct match or an immediate implication.",
    2: "Combine two clues to reach ONE decision, or apply one qualification to rule out a plausible misreading.",
    3: "Two independent judgments about the text. Each requires its own evidence and each alone leaves "
       "two plausible choices. An action governed by several conditions is one decision.",
}
BLUEPRINTS = {
    ("detail", 1): "Ask for a single explicitly named detail: for example the collection point. "
                   "Use four alternatives of the exact same kind. Include one decisive sentence.",
    ("detail", 2): "Apply one explicitly stated qualification to a named case. Put the general "
                   "rule and its qualifying fact in different places. All choices describe the same action.",
    ("detail", 3): "Ask about two explicitly reported facts or instructions. Each must have its own "
                   "decisive evidence; each half on its own leaves two options.",
    ("inference", 1): "Use a very short original notice or message. Ask who its intended audience "
                      "or sender most likely is. One highly diagnostic clue points to that role, "
                      "but neither the role nor its synonym appears in the passage. All four choices "
                      "name comparable roles. Avoid multi-condition rules, repairs and borrowing.",
    ("inference", 2): "Two observations in different sentences jointly reveal an unstated motive "
                      "or attitude. Neither clue alone distinguishes the key from every distractor. "
                      "Ask what the observations suggest, without writing the inferred conclusion.",
    ("inference", 3): "Derive two unstated conclusions from independent observations. Use plausible "
                      "misreadings for each one and keep both conclusions as narrow as the evidence warrants.",
}

# Broad reasoning tasks, not question stems. The writer invents the facts and the solution.
LIVE_OPERATIONS = {
    ("detail", 1): ("Locate an explicitly stated feature of an object or activity.",
                    "Identify one stated purpose, time or place in a short practical text.",
                    "Identify the observation explicitly reported in a short explanation."),
    ("detail", 2): ("Apply one stated eligibility or threshold rule to a specific case.",
                    "Link an earlier instruction with a later amendment to recover one current detail.",
                    "Use a stated comparison or classification to identify which case fits."),
    ("detail", 3): ("Identify two different actions governed by separate instructions.",
                    "Recover two separately specified facts; missing either supports a different distractor.",
                    "Recover a revised arrangement and an independent requirement."),
    ("inference", 1): ("Infer an unstated recipient or speaker role from one diagnostic clue.",
                       "Infer a person's immediate, unstated purpose from one concrete action.",
                       "Infer one directly implied circumstance from a brief message or observation."),
    ("inference", 2): ("Combine two observations to infer one motive that neither alone establishes.",
                       "Use a contrast between an expectation and an outcome to infer one conclusion.",
                       "Connect an author's example and response to infer an unstated stance."),
    ("inference", 3): ("Infer one explanation and an independent implication from different observations.",
                       "Derive two independent claims and require both to choose the answer.",
                       "Use multiple observations to identify both what an explanation supports and its limit."),
}

# Each academic task can be fulfilled by an expository passage at its assigned reading level.
ACADEMIC_OPERATIONS = {
    ("detail", 1): ("Identify one explicitly reported observation.",
                    "Locate an example named in the explanation.",
                    "Identify one stated feature of a method, object or process."),
    ("detail", 2): ("Identify the finding reported for a group under one stated condition.",
                    "Distinguish an observed result from an earlier prediction in the text.",
                    "Relate a stated property to the example the author uses to illustrate it."),
    ("detail", 3): ("Recover two explicit findings about distinct features of a phenomenon.",
                    "Match two independently reported observations to their respective conditions.",
                    "Identify both a documented historical or scientific comparison and a separate stated limitation."),
    ("inference", 1): ("Infer an immediate implication of one reported observation.",
                       "Infer the purpose of one example from a nearby clue.",
                       "Use one described property to infer a simple consequence."),
    ("inference", 2): ("Combine two observations to infer one explanation.",
                       "Use the contrast between an expectation and a finding to infer an unstated conclusion.",
                       "Use an example and its context to infer the author's point."),
    ("inference", 3): ("Infer two conclusions from a comparison and a separate counterexample.",
                       "Infer two independent conclusions from different parts of the exposition.",
                       "Infer what a set of observations supports and where that interpretation stops."),
}
FIELDS = {"track", "skill", "level", "passage", "question", "options", "answer_index",
          "evidence", "choice_notes_zh", "topic", "pattern"}
PUBLIC_FIELDS = ("passage", "question", "options")


class Invalid(ValueError):
    """A data or content error suitable for display."""


def compact(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def normalized(value):
    text = unicodedata.normalize("NFKC", value).casefold()
    return "".join(c for c in text if c.isalnum())


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


POPULATION_DESIGNS = ("bounds_and_correction", "boundary_and_balance", "timing_and_rates")


def population_figures(seed, design="bounds_and_correction"):
    """Create internally consistent, fictional source data for advanced population-balance tasks."""
    rng = random.Random(seed)
    unit = rng.choice((5, 10, 20, 25))
    regions = rng.sample(("若葉市", "柊町", "星見町", "滝野市", "川辺町", "南岡市", "北浦町", "松森市"), 2)
    years = rng.sample(range(2016, 2026), 2)
    scopes = [f"{region}（{year}年度）" for region, year in zip(regions, years)]
    if design == "boundary_and_balance":
        internal = unit * rng.randint(4, 12)
        arrivals = unit * rng.randint(2, 8)
        departures = arrivals + unit * rng.choice((-2, -1, 1, 2, 3))
        start = 10000 + unit * rng.randint(20, 60)
        net = unit * rng.randint(3, 9)
        growth = net + unit * rng.choice((-4, -2, -1, 1, 2, 4))
        lines = [
            "以下は架空の記録である。人口の変動要因は出生、死亡、転入、転出のみとする。",
            f"{scopes[0]}では東西の二地区が自治体の区域の全体を占める。東から西へ{internal}人が移った。",
            f"自治体の区域の外から入った人は{arrivals}人、外へ出た人は{departures}人だった。他の移動はなかった。",
            f"一方、{scopes[1]}では年度初めの人口が{start}人、年度末が{start + growth}人だった。",
            f"転入者は転出者より{net}人多かった。",
        ]
        return {"design": design, "statistical_scopes": scopes, "student_source_lines": lines,
                "editor_checks_only": {"whole_area_net": arrivals - departures,
                                       "natural_change": growth - net}}
    if design == "timing_and_rates":
        loss = unit * rng.randint(4, 9)
        recovery = loss + unit * rng.choice((-3, -2, 1, 3, 5))
        base = 1000 * rng.randint(3, 9)
        increase = unit * rng.randint(2, 6)
        south_factor = rng.choice((2, 4))
        lines = [
            "次の人口資料は架空のもので、人口は出生・死亡と移動だけで変化する。",
            f"{scopes[0]}の人口は上半期に{loss}人減った。下半期は自然増減がゼロで、転入超過は{recovery}人だった。",
            f"{scopes[1]}では北地区と南地区の期首人口がそれぞれ{base}人と{base * 3}人だった。",
            f"一年間の人口増加は北地区で{increase}人、南地区で{increase * south_factor}人だった。増加率は期首人口を基準にする。",
        ]
        return {"design": design, "statistical_scopes": scopes, "student_source_lines": lines,
                "editor_checks_only": {"annual_change": recovery - loss, "larger_absolute_gain": "南地区",
                                       "higher_growth_rate": "北地区" if south_factor < 3 else "南地区"}}
    if design != "bounds_and_correction":
        raise ValueError("unknown population design")

    component = rng.choice(("自然増減", "純移動"))
    other = "純移動" if component == "自然増減" else "自然増減"
    total = unit * rng.choice((-1, 1)) * rng.randint(4, 20)
    low = total + unit * rng.choice((-9, -5, -2, 1, 3))
    high = low + unit * rng.randint(4, 10)

    natural = unit * rng.randint(-19, 19)
    missing = unit * rng.randint(2, 8)
    deficit = unit * rng.randint(10, 24)
    missing_flow, direction = rng.choice((("転入", 1), ("転出", -1)))
    recorded_net = -deficit - natural
    corrected_net = recorded_net + direction * missing
    corrected_total = natural + corrected_net
    scenario = rng.choice(("omission", "projection"))
    if scenario == "omission":
        change = f"後日の照合で、{missing_flow}{missing}人分が集計から漏れていたことが分かった。訂正はこの一件だけである。"
    else:
        change = f"この地域で{missing_flow}が実績より{missing}人多かった場合を想定する。他の条件は実績と同じとする。"
    lines = [
        "資料は別々の架空の自治体の人口統計で、単位は人とする。各地域の集計には自然増減と純移動以外の調整はない。",
        f"資料1　{scopes[0]}の総人口増減は{total:+d}人であった。",
        f"{component}は{low:+d}人以上{high:+d}人以下であることだけが分かっている。範囲の両端を含む。",
        f"資料2　{scopes[1]}が公表した自然増減は{natural:+d}人、純移動は{recorded_net:+d}人であった。",
        change,
    ]
    return {
        "design": design, "statistical_scopes": scopes, "student_source_lines": lines,
        "range_record": {"total_change": total, "reported_component": component,
                         "inclusive_range_people": [low, high]},
        "correction_record": {"recorded_natural_change": natural, "recorded_net_migration": recorded_net,
                              "affected_flow": missing_flow, "people": missing, "scenario": scenario},
        "editor_checks_only": {"other_component": other, "other_inclusive_range": [total - high, total - low],
                               "corrected_net_migration": corrected_net, "corrected_total_change": corrected_total,
                               "extra_arrivals_to_break_even": -corrected_total},
    }


def item_id(item):
    return digest(compact(item))


def public(item):
    return {key: item[key] for key in PUBLIC_FIELDS}


def text_value(value, field, maximum):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise Invalid(f"{field} must be nonempty text of at most {maximum} characters")
    return value.strip()


def chinese_note(value):
    if not isinstance(value, str):
        return False
    prose = re.sub(r'「[^」]*」|『[^』]*』|“[^”]*”|"[^"]*"', "", value)
    han = len(re.findall(r"[\u3400-\u9fff]", prose))
    kana = len(re.findall(r"[\u3041-\u30fa]", prose))
    if not han:
        return False
    if not kana:
        return han >= len(re.findall(r"[a-zA-Z]", prose)) / 3
    # Chinese commentary may legitimately retain a Japanese room name, title or loanword.
    chinese = re.search(r"这|该|并|没|仅|却|选项|说明|指出|给出|提到|因此|所以|因为|"
                        r"实际|属于|原文写|无法|不符|与.*相|没有|明确|错在", prose)
    return bool(chinese) and kana < han


def foundation_load_issue(item):
    """Upper bounds for a new foundation item; the independent reader also checks vocabulary and syntax."""
    if item["track"] == "toefl":
        length = lambda text: len(re.findall(r"[A-Za-z0-9]+(?:[’'-][A-Za-z0-9]+)*", text))
        limits = (85, 18, 14)
    else:
        length = lambda text: len(re.sub(r"\s", "", text))
        limits = (160, 48, 36)
    for field, limit in zip(("passage", "question", "options"), limits):
        texts = item[field] if field == "options" else [item[field]]
        if any(length(text) > limit for text in texts):
            return f"基础题的 {field} 超出语言负担上限，请精简。"
    return None


def check_item(item):
    if not isinstance(item, dict):
        raise Invalid("expected a flat JSON object")
    if set(item) != FIELDS:
        raise Invalid(f"missing fields {sorted(FIELDS-set(item))}, extra fields {sorted(set(item)-FIELDS)}")
    if not isinstance(item["track"], str) or item["track"] not in TRACKS:
        raise Invalid("unknown track")
    if not isinstance(item["skill"], str) or item["skill"] not in skills_for(item["track"]):
        raise Invalid("unknown skill")
    if type(item["level"]) is not int or item["level"] not in LEVELS:
        raise Invalid("level must be 1, 2 or 3")
    if type(item["answer_index"]) is not int or item["answer_index"] not in range(4):
        raise Invalid("answer_index must be a zero-based integer from 0 to 3")
    for field, cap in (("passage", 3200), ("question", 480), ("topic", 120), ("pattern", 500)):
        text_value(item[field], field, cap)
    if len(normalized(item["passage"])) < 35:
        raise Invalid("passage is too short to support this reading task")
    for field, lo, hi, cap in (("options", 4, 4, 480), ("choice_notes_zh", 4, 4, 500),
                               ("evidence", 1, 4, 600)):
        values = item[field]
        if not isinstance(values, list) or not lo <= len(values) <= hi:
            raise Invalid(f"{field} needs {lo}–{hi} entries")
        for value in values:
            text_value(value, field, cap)
    choices = [normalized(value) for value in item["options"]]
    if not all(choices) or len(set(choices)) != 4:
        raise Invalid("options must contain four distinct choices")
    if any(quote not in item["passage"] for quote in item["evidence"]):
        raise Invalid("evidence must consist of exact substrings of the passage")
    if item["track"] == "eju-general" and item["skill"] in ("real-income", "population", "population-change"):
        stem = unicodedata.normalize("NFKC", item["question"])
        rounding = re.search(r"小数(?:点)?(?:以下)?\s*第?\s*([1-9])\s*位(?:を|で)四捨五入", stem)
        if rounding:
            option = unicodedata.normalize("NFKC", item["options"][item["answer_index"]])
            amounts = re.findall(r"(-?\d[\d,]*(?:\.\d+)?)\s*(?:万円|円|万人|人|%|ポイント|倍)", option)
            if len(amounts) == 1:
                value = Decimal(amounts[0].replace(",", "")).as_tuple()
                excess = -value.exponent - (int(rounding.group(1)) - 1)
                if excess > 0 and any(value.digits[-excess:]):
                    raise Invalid("题干的四舍五入要求与正确选项的数值精度不一致。")
    if not all(chinese_note(note) for note in item["choice_notes_zh"]):
        raise Invalid("choice_notes_zh must provide a Chinese explanation for every option")
    visible_text = item["passage"] + " " + item["question"]
    if item["track"] in ("eju", "eju-general") and not all(re.search(r"[\u3041-\u30ff]", item[k]) for k in ("passage", "question")):
        raise Invalid("Japanese reading content expected")
    if item["track"] == "toefl" and (not re.search("[A-Za-z]", visible_text)
                                     or re.search(r"[\u3041-\u30ff\u3400-\u9fff]", visible_text)):
        raise Invalid("English reading content expected")
    return item


def shingles(text):
    value = re.sub(r"\d+", "#", normalized(text))
    return {value[i:i + 3] for i in range(max(0, len(value) - 2))}


def similarity(a, b):
    left, right = shingles(a), shingles(b)
    return len(left & right) / max(1, len(left | right))


def duplicate(candidate, previous):
    if candidate["track"] != previous["track"]:
        return None
    if normalized(candidate["passage"]) == normalized(previous["passage"]):
        return "same passage"
    if similarity(candidate["passage"], previous["passage"]) >= 0.64:
        return "near-identical wording"
    if all(normalized(candidate[k]) == normalized(previous[k]) for k in ("topic", "pattern")):
        return "same scenario and reasoning pattern"
    return None


def neighbors(candidate, records, limit=6, *, same_track=True):
    def score(record):
        similarity_scores = [
            similarity(candidate[key], record[key])
            for key in ("passage", "topic", "pattern")
        ]
        return max(similarity_scores) + 0.05 * (candidate["skill"] == record["skill"])

    return sorted((r for r in records if not same_track or r["track"] == candidate["track"]),
                  key=score, reverse=True)[:limit]
