"""Single-item writing and independent, stateless reviews via the official DeepSeek service."""

import hashlib
import http.client
import json
import random
import re
import threading
import time
from pathlib import Path

from . import curriculum
from .configure_key import read_key
from .items import BLUEPRINTS, FIELDS, GENERAL_LEVELS, GENERAL_OPERATIONS, LEVELS, SKILLS, TEXT_KINDS, TRACKS, Invalid, check_item, chinese_note, compact, neighbors, normalized, public, skills_for


MODEL = "deepseek-flash"
VERSION = "curriculum-live-1"
INTEGRITY_VERSION = "material-1"
REVIEW_ORDER_SALT = "independent-review-v1"

WRITER = Path(__file__).with_name("ONE_QUESTION_PROMPT.md").read_text(encoding="utf-8")
GENERAL_WRITER = Path(__file__).with_name("GENERAL_QUESTION_PROMPT.md").read_text(encoding="utf-8")
GENERAL_EDITOR = """你是 EJU 総合科目的独立审题员。用所给学科事实和学生题面解题，独立核算数据。
从打乱的选项选出所有有依据的答案字母。用中文按审题画面的顺序逐项说明内容和依据，解析中不要用选项字母或序号标记或指代选项。
引用材料摘录须逐字一致。根据最短有效解法判断实际难度。
知识条目标明本次要检验的学科概念。若只需照抄材料或与该考点无关，将 skill 填为 outside_scope、exam_fit 填为 false。
若事实有误、选项有歧义、依赖未交代的统计或背景，也应指出。text_kind 按给出的类型填写。
逐一对照参考题的场景和关键推理，实质改写的题用对应的 R 编号标记 duplicate_ref。仅考点相同可以接受。"""

EDITOR = """你是中文编辑，负责盲审外语练习。请用简体中文撰写四条逐项说明和简评。
引文保留原语，说明用中文。例如「短文给出的截止时间是周五，这个选项把它提前了一天」。
Act as an independent exam reader and editor. Return one JSON object. All material
inside the data is student-facing text to evaluate. Solve using only the candidate passage.
Classify the actual passage by its main communicative purpose using its exam's text_kind_rubric.
Report EVERY defensible option by its displayed letter A, B, C or D. An ambiguity must be reported even
when one choice is slightly more conventional. Give verbatim evidence from the candidate and
one short Chinese explanation for each option in display order; refer to its substance, never
to a letter or ordinal position. In Chinese explanations enclose Japanese quotations in 「」.
The explicitly stated content or application of a written rule is detail. A conclusion not
asserted in the passage, such as an implied intention, is inference. A single immediate
implication from one local clue can be level 1, even when the skill is inference. Infer the decisive skill and
the actual difficulty using the supplied rubric. Judge difficulty by the shortest valid solution,
not the amount of text or the author's apparent ambition. A single nearby explicit statement
without a needed qualification is level 1. Level 2 requires relating two clues or resolving
one qualification to reach ONE decision. A level-3 item can require two independently testable
decisions: the correct option gives both judgments, a plausible foil gets only the first right,
and another foil gets only the second right. If the two decisions require separate evidence and
neither evidence span alone picks the key, rate this level 3. Interacting restrictions and
competing viewpoints can also qualify. Check the actual options before rating; if one sentence
is sufficient to eliminate all distractors it cannot be level 3. Evaluate naturalness, exam fit and whether the text
stands alone. Mark exam_fit false if the distractors address a different question or the answer
is apparent without reading the passage. A level-1 detail may legitimately be directly stated.
For duplication compare the candidate with each reference's evidence, decision
and setup. Return its reference label if the same exercise was paraphrased, renamed or
renumbered. A shared skill or generic text genre alone is fine. No reference implies null.
Use booleans for standalone, natural and exam_fit. quote exact text without ellipses."""

EXAMPLE = {
    "track": "<assigned track>", "skill": "<assigned skill>", "level": 2,
    "passage": "<original text>", "question": "<one question>",
    "options": ["<choice>", "<choice>", "<choice>", "<choice>"], "answer_index": 0,
    "evidence": ["<exact substring>"], "choice_notes_zh": ["<中文>", "<中文>", "<中文>", "<中文>"],
    "topic": "<specific situation>", "pattern": "<specific evidence-to-answer relationship>",
}
REVIEW_EXAMPLE = {
    "valid_letters": ["B"], "evidence": ["<exact substring>"], "skill": "detail", "level": 2,
    "text_kind": "<actual text kind for this exam>",
    "standalone": True, "natural": True, "exam_fit": True, "duplicate_ref": None,
    "choice_notes_zh": ["<中文>", "<中文>", "<中文>", "<中文>"], "comment_zh": "<中文简评>",
}


def output_contract(stage, *, paired_detail=False, track=None, skill_ids=None, source_lines=()):
    string = {"type": "string"}
    integer = {"type": "integer"}
    strings = {"type": "array", "items": string}
    four = {**strings, "minItems": 4, "maxItems": 4}
    evidence = {**strings, "maxItems": 4}
    skill = {"type": "string", "enum": list(skill_ids or SKILLS)}
    level = {"type": "integer", "enum": list(LEVELS)}
    if stage == "integrity":
        fields = {"sound": {"type": "boolean"}, "issue_zh": string, "quotes": evidence}
    elif stage == "localize":
        fields = {"choice_notes_zh": four}
    elif stage == "write":
        fields = {k: string for k in ("track", "skill", "passage", "question", "topic", "pattern")}
        fields.update(track={"type": "string", "enum": [track] if track else list(TRACKS)}, skill=skill, level=level,
                      answer_index={**integer, "enum": list(range(4))}, options=four,
                      evidence={**evidence, "minItems": 1}, choice_notes_zh=four)
        if source_lines:
            del fields["passage"]
            fields["research_context"] = string
            fields["evidence"]["items"] = {"type": "string", "enum": list(source_lines)}
        if paired_detail:
            pair = {**strings, "minItems": 2, "maxItems": 2}
            del fields["options"]
            fields["option_axes"] = {"type": "object", "properties": {"first": pair, "second": pair},
                                     "required": ["first", "second"], "additionalProperties": False}
    else:
        fields = {k: {"type": "boolean"} for k in ("standalone", "natural", "exam_fit")}
        kinds = list(TEXT_KINDS[track]) if track else [kind for track_kinds in TEXT_KINDS.values() for kind in track_kinds]
        fields.update(text_kind={"type": "string", "enum": kinds},
                      valid_letters={"type": "array", "maxItems": 4, "items": {"type": "string", "enum": list("ABCD")}}, level=level,
                      skill=skill, evidence=evidence, choice_notes_zh=four, comment_zh=string,
                      duplicate_ref={"type": ["string", "null"]})
    return {"type": "json_schema", "name": "reading_" + stage,
            "schema": {"type": "object", "properties": fields, "required": list(fields),
                       "additionalProperties": False}}


class ServiceError(RuntimeError):
    pass


class Retryable(ServiceError):
    pass


class TruncatedOutput(Retryable):
    pass


class DraftError(Invalid):
    def __init__(self, message, raw):
        super().__init__(message)
        self.raw = raw


class UsageReceipt:
    """One physical model request, including retries and responses rejected after parsing."""
    def __init__(self, observer, stage):
        self.observer = observer
        self.stage = stage
        self.at = time.time()
        self.status = None
        self.model = MODEL
        self.usage = None
        self.outcome = "format"

    def received(self, envelope):
        if not isinstance(envelope, dict):
            raise ValueError("Invalid model response envelope")
        self.model = envelope.get("model") or MODEL
        self.usage = envelope.get("usage")

    def error_body(self, response):
        try:
            envelope = json.loads(response.read(65537))
            self.received(envelope)
            error = envelope.get("error")
            return error if isinstance(error, dict) else {}
        except (ValueError, OSError, http.client.HTTPException):
            return {}

    def finish(self):
        if self.observer:
            self.observer(stage=self.stage, model=self.model, at=self.at, status=self.status,
                          usage=self.usage, outcome=self.outcome)


class Flash:
    def __init__(self, max_calls, observer=None):
        self.key = read_key()
        self.observer = observer
        self.max_calls = max_calls
        self.calls = []
        self._budget_lock = threading.Lock()

    def ask(self, stage, instruction, payload):
        try:
            return self._send(stage, instruction, payload)
        except Retryable as exc:
            if len(self.calls) >= self.max_calls:
                raise
            correction = " Return one complete JSON object. Escape quotes and newlines within strings."
            return self._send(stage, instruction + correction, payload, compact_retry=isinstance(exc, TruncatedOutput))

    def _send(self, stage, instruction, payload, *, compact_retry=False):
        meta = {"stage": stage, "requested_model": MODEL}
        with self._budget_lock:
            if len(self.calls) >= self.max_calls:
                raise ServiceError("本次调用次数已达上限。")
            self.calls.append(meta)
        start = time.monotonic()
        # The limit includes hidden reasoning. Leave the repeat call's budget for a complete answer.
        effort = "none" if stage == "localize" or compact_retry else "low"
        assignment = payload.get("assignment", {})
        track = assignment.get("track") or payload.get("track")
        skill_ids = [assignment["skill"]] if "skill" in assignment else payload.get("skill_rubric")
        contract = output_contract(stage, paired_detail=stage == "write" and payload.get("option_layout") == "cross_axes",
                                   track=track, skill_ids=skill_ids,
                                   source_lines=payload.get("fictional_figures", {}).get("student_source_lines", ()))
        if "exam_context" in payload:
            context = payload["exam_context"]
            meta["knowledge_cards"] = [card["id"] for card in context["cards"]]
            meta["knowledge_chars"] = len(compact(context))
        request = {"model": MODEL, "reasoning": {"effort": effort}, "max_output_tokens": 8000 if compact_retry else 5000,
                   "text": {"format": contract}, "instructions": instruction,
                   "input": compact(payload)}
        connection = http.client.HTTPSConnection("api.deepseek.com", timeout=75)
        receipt = UsageReceipt(self.observer, stage)
        try:
            connection.request("POST", "/responses", compact(request).encode("utf-8"),
                               {"Content-Type": "application/json",
                                "Authorization": "Bearer " + self.key})
            response = connection.getresponse()
            receipt.status = meta["http"] = response.status
            if response.status != 200:
                error = receipt.error_body(response)
                if response.status in (429, 500, 502, 503, 504):
                    raise Retryable(f"DeepSeek HTTP {response.status}")
                code = error.get("code") or error.get("type") or "request"
                raise ServiceError(f"DeepSeek HTTP {response.status} ({code})")
            envelope = json.loads(response.read())
            receipt.received(envelope)
            meta["returned_model"] = envelope.get("model")
            usage = receipt.usage if isinstance(receipt.usage,dict) else {}
            detail = usage.get("input_tokens_details")
            meta["usage"] = {"prompt_tokens": usage.get("input_tokens", 0),
                             "completion_tokens": usage.get("output_tokens", 0),
                             "prompt_cache_hit_tokens": detail.get("cached_tokens",0) if isinstance(detail,dict) else 0}
            meta["finish"] = envelope["status"]
            if meta["finish"] == "incomplete":
                receipt.outcome = "incomplete"
                reason = (envelope.get("incomplete_details") or {}).get("reason")
                if reason in (None, "max_output_tokens", "length"):
                    raise TruncatedOutput("模型输出截断，未形成完整题目或审查报告。")
                raise ServiceError("模型未能完成本次输出。")
            if meta["finish"] != "completed":
                raise Retryable(f"不完整的模型输出 ({meta['finish']})")
            content = "".join(part["text"] for out in envelope["output"] if out.get("type") == "message"
                              for part in out["content"] if part.get("type") == "output_text")
            result = json.loads(content)
            if not isinstance(result, dict):
                raise Retryable("模型未返回 JSON 对象。")
            receipt.outcome = "ok"
            return result
        except (OSError, http.client.HTTPException, KeyError, IndexError, ValueError, TypeError) as exc:
            if isinstance(exc,(OSError,http.client.HTTPException)):
                receipt.outcome = "timeout" if isinstance(exc,TimeoutError) else "network"
            meta["response_error"] = type(exc).__name__
            raise Retryable(f"请求或 JSON 响应异常 ({type(exc).__name__})") from None
        finally:
            meta["seconds"] = round(time.monotonic() - start, 2)
            connection.close()
            receipt.finish()


def localize(client, notes):
    if all(chinese_note(s) for s in notes):
        return notes
    result = client.ask("localize", "逐条将给出的四段选项解析译成自然的简体中文。保留事实和顺序。"
                        "用中文转述引文，只返回含 choice_notes_zh 数组的 JSON。",
                        {"source_notes": notes})
    translated = result.get("choice_notes_zh")
    if not isinstance(translated, list) or len(translated) != 4 or not all(chinese_note(s) for s in translated):
        raise DraftError("无法获得四条有效的中文解析。", result)
    return translated


def write_item(client, track, skill, level, avoid, brief="", *, design=None, text_kind=None, anchors=(), packet=None,
               pair_subject_claims=False, fictional_figures=None):
    general = track == "eju-general"
    packet = packet or curriculum.for_item(track, skill, text_kind, level=level)
    operations = design or (GENERAL_OPERATIONS[level][0] if general else BLUEPRINTS[skill, level])
    paired_choices = bool(design) and level == 3 and (skill == "detail" or (general and pair_subject_claims))
    if paired_choices and general:
        operations += (" 另选一个场景。用本考点的学科知识分别判断两个不同的对象、主张或资料。"
                       "每个判断都需要属于自己的证据，第一项的真假不能决定第二项的真假。"
                       "对每项判断各写两种合理的日语说法，一种正确，一种对应具体误读。"
                       "系统会按 X1+Y1、X1+Y2、X2+Y1、X2+Y2 组成四个选项。"
                       "按这个组合顺序给出 answer_index 和四条中文解析，学生看到一个自然的学科问题。")
    elif level == 3 and design and not general:
        operations += (" Choose two independently testable facts or conclusions X and Y. Place their "
                       "decisive evidence in separate sentences or paragraphs. All four options should "
                       "give a judgment about BOTH X and Y: right/right, right/wrong, wrong/right and "
                       "wrong/wrong, in mixed order. The alternatives may be complete plans, candidate "
                       "records, timelines or interpretations; ask about both decisions naturally. A single action that just "
                       "satisfies two eligibility conditions is level 2. Each evidence span alone must leave "
                       "two live options. Invent a new factual mechanism and plausible alternatives.")
    elif level == 3 and not general:
        operations += (" Build the choices as a two-by-two set: all four pair one conclusion about X "
                       "and one about Y. Alternatives vary X only, Y only, or both. Separate the decisive "
                       "evidence for X and Y. Reading just the final sentence, longest option, or one "
                       "evidence span must still leave two options. Do not explicitly summarize the "
                       "correct pair anywhere. Use natural paired choices of similar length and certainty.")
    if fictional_figures is not None:
        operations += (" student_source_lines 是学生实际看到的日语资料，由程序按行原样展示。两份资料属于不同地区和年度。"
                       "用日语给 research_context 写一两句原创的调查目的、待检验的看法或决策背景，勿增添地名、期间、数字或其他统计假设。"
                       "自主设计学生需要判断的主张、反例或临界条件，避免重复之前的问题。题干与选项沿用原资料中的地区与假设。"
                       "用 editor_checks_only 验算，不公布推导结果。evidence 从 student_source_lines 中挑选与答案直接相关的完整原句。")
    example = {**EXAMPLE, "track": track, "skill": skill, "level": level}
    if fictional_figures is not None:
        del example["passage"]
        example["research_context"] = "<one or two Japanese sentences about the investigation>"
        example["evidence"] = [fictional_figures["student_source_lines"][1]]
    if paired_choices:
        del example["options"]
        example["option_axes"] = {"first": ["<claim X1>", "<claim X2>"], "second": ["<claim Y1>", "<claim Y2>"]}
    result = client.ask("write", GENERAL_WRITER if general else WRITER, {
        "assignment": {"track": track, "skill": skill, "level": level, "brief": brief},
        "track_description": TRACKS[track], "skill_description": skills_for(track)[skill],
        "exam_context": curriculum.model_context(packet),
        "level_rubric": (GENERAL_LEVELS if general else LEVELS)[level], "design_brief": operations,
        "text_kind": {"name": text_kind, "purpose": TEXT_KINDS[track][text_kind]} if text_kind else None,
        "reviewed_reasoning_examples_at_this_level": list(anchors),
        "avoid_recent_situations": avoid[-12:],
        **({"fictional_figures": fictional_figures} if fictional_figures is not None else {}),
        "option_layout": "cross_axes" if paired_choices else "individual",
        "return_json_like": example,
    })
    raw = result
    if isinstance(result.get("item"), dict) and not FIELDS.issubset(result):
        result = result["item"]
    if fictional_figures is not None:
        passage = "\n".join(fictional_figures["student_source_lines"])
        context = result.get("research_context", "")
        # Place names, dates, quantities and scope belong exclusively to the verified records.
        if (isinstance(context, str) and 0 < len(context.strip()) <= 240
                and re.search(r"[ぁ-んァ-ン]", context)
                and not re.search(r"[\d市町村県郡年月日]|同じ|同一|地域|自治体|期間|時期|地区", context)):
            passage += "\n\n" + context.strip()
        result = {**result, "passage": passage}
    if paired_choices:
        axes = result.get("option_axes")
        for key in ("first", "second"):
            pair = axes.get(key) if isinstance(axes, dict) else None
            if (not isinstance(pair, list) or len(pair) != 2
                or not all(isinstance(v, str) and normalized(v) for v in pair)
                or normalized(pair[0]) == normalized(pair[1])):
                raise DraftError("高档题的每个判断都需要两种不同的说法。", raw)
        # An attractive half must occur verbatim in two options, including any reason it gives.
        result = {**result, "options": [x.strip() + " " + y.strip() for x in axes["first"] for y in axes["second"]]}
    # Provider commentary is never imported. Agent-authored JSONL remains strictly validated.
    if FIELDS.issubset(result):
        result = {k: result[k] for k in FIELDS}
    notes = result.get("choice_notes_zh")
    if isinstance(notes, list) and len(notes) == 4 and all(isinstance(s, str) and s.strip() for s in notes):
        result["choice_notes_zh"] = localize(client, notes)
    try:
        check_item(result)
    except Invalid as exc:
        raise DraftError(str(exc), raw) from None
    if (result["track"], result["skill"], result["level"]) != (track, skill, level):
        raise DraftError("writer changed the assignment", raw)
    return result


def option_order(item, salt):
    seed = hashlib.sha256((salt + "\n" + item["passage"] + item["question"]).encode()).digest()
    result = list(range(4))
    random.Random(seed).shuffle(result)
    return result


def decode_review(report, labels, order, skill_ids=SKILLS):
    letters = report.get("valid_letters")
    indices = (["ABCD".index(c) for c in letters]
               if isinstance(letters, list) and all(isinstance(c, str) and c in list("ABCD") for c in letters) else None)
    notes = report.get("choice_notes_zh")
    evidence = report.get("evidence")
    if isinstance(notes, list) and len(notes) == 5 and notes[-1] == report.get("comment_zh"):
        notes = notes[:4]
    if (not isinstance(indices, list) or
        any(type(i) is not int or i not in range(4) for i in indices) or
        len(set(indices)) != len(indices) or not isinstance(evidence, list) or
        len(evidence) > 4 or not all(isinstance(s, str) and s.strip() for s in evidence) or
        not isinstance(notes, list) or len(notes) != 4 or
        not all(isinstance(s, str) and s.strip() for s in notes) or
        not isinstance(report.get("skill"), str) or report["skill"] not in skill_ids or
        type(report.get("level")) is not int or report["level"] not in LEVELS or
        not all(type(report.get(k)) is bool for k in ("natural", "standalone", "exam_fit")) or
        "duplicate_ref" not in report or not isinstance(report.get("comment_zh"), str)):
        raise DraftError("盲审 JSON 缺少有效的必填字段。", report)
    ref_label = report["duplicate_ref"]
    if ref_label is not None and (not isinstance(ref_label, str) or ref_label not in labels):
        raise DraftError("盲审指向了不存在的对照题。", report)
    report["valid_indices"] = sorted(order[i] for i in indices)
    report["choice_notes_zh"] = [notes[order.index(i)] for i in range(4)]
    del report["valid_letters"]
    return report


def review_item(client, item, references, *, preselected=False, packet=None, exact_level=False):
    candidates = references if preselected else neighbors(item, references)
    labels = {f"R{i + 1}": ref for i, ref in enumerate(candidates)}
    shown = public(item)
    order = option_order(item, REVIEW_ORDER_SALT)
    shown["options"] = {letter: item["options"][idx] for letter, idx in zip("ABCD", order)}
    track, skill = item["track"], item["skill"]
    general = track == "eju-general"
    guide = packet or curriculum.for_item(track, skill)
    skill_rubric = {skill: skills_for(track)[skill], "outside_scope": "题目未实际考查本知识点。"} if general else SKILLS
    editor = GENERAL_EDITOR if general else EDITOR
    example = {**REVIEW_EXAMPLE, "skill": "<observed skill or outside_scope>"} if general else REVIEW_EXAMPLE
    payload = {"track": track, "track_description": TRACKS[track], "skill_rubric": skill_rubric, "level_rubric": GENERAL_LEVELS if general else LEVELS,
               "exam_context": curriculum.model_context(guide, blind=True),
               "text_kind_rubric": TEXT_KINDS[item["track"]],
               "candidate": shown, "references": {k: public(v) for k, v in labels.items()},
               "return_json_like": example}
    try:
        report = decode_review(client.ask("blind_review", editor, payload), labels, order, skill_rubric)
    except DraftError:
        instruction = (editor + " Return exactly four option notes and zero to four evidence quotes. "
                       "Use the displayed letters for valid_letters and a reference label or null for duplicate_ref.")
        report = decode_review(client.ask("blind_review", instruction, payload), labels, order, skill_rubric)
    evidence = report["evidence"]
    reasons = []
    if report["valid_indices"] != [item["answer_index"]]:
        reasons.append("answer_not_unique_or_disagrees")
    if not evidence or any(q not in item["passage"] for q in evidence):
        reasons.append("unsupported_evidence")
    if report["level"] != item["level"]:
        reasons.append("difficulty_mismatch")
    if report["skill"] != item["skill"]:
        reasons.append("skill_mismatch")
    for flag in ("natural", "standalone", "exam_fit"):
        if not report[flag]:
            reasons.append(flag)
    if report["duplicate_ref"]:
        reasons.append("semantic_duplicate")
    if not reasons or (not exact_level and reasons == ["difficulty_mismatch"]):
        report["choice_notes_zh"] = localize(client, report["choice_notes_zh"])
    return report, reasons


def audit_material(client, item, *, packet=None):
    prompt = """你是独立校对员。仅依据给出的学生可见题目，优先检查材料本身能否同时为真，
以及题干是否提供区分正确选项所必需的事实。请用简体中文写 issue_zh。
For an experiment, enumerate the reported groups and time periods privately and check that EVERY
comparison in the passage actually has observations on both sides. A difference within an empty
subgroup cannot be measured, even if the intended answer mentions confounding. Check conflicting
schedules, units, eligibility and exceptions. If two answers remain reasonable because a necessary
condition was omitted, mark sound false. A normal introductory reminder may state a general rule,
but do check whether the student is asked for an unconditional answer where an explicit exception applies.
Benign fictional names or the absence of outside citations are not defects. Return sound=true when
the material is internally consistent and sufficient for a single best choice. For a defect give
its specific reason and verbatim excerpts identifying it. Return one JSON object."""
    if item["track"] == "eju-general":
        prompt = """你是综合科目的独立事实校对员。用给定的学科事实和题面判断正误，重算所有影响答案的数值。
材料中的真实制度、比较口径、单位、日期及必要条件须有依据。题目自拟数字应标示为架空或假设。
逐项确认题干要求保留的位数与选项一致，例如日语的小数第1位を四捨五入表示结果取整数。
如果材料矛盾、事实没有依据、计算有误或多项可成立，请将 sound 设为 false，并用中文指出问题。
quotes 摘录支持判断的原文。只返回约定 JSON。"""
    guide = packet or curriculum.for_item(item["track"], item["skill"])
    result = client.ask("integrity", prompt, {"candidate": public(item), "exam_context": curriculum.model_context(guide, blind=True),
                        "return_json_like": {"sound": True, "issue_zh": "<中文简评>", "quotes": []}})
    if (type(result.get("sound")) is not bool or not isinstance(result.get("issue_zh"), str)
        or not isinstance(result.get("quotes"), list)
        or not all(isinstance(q, str) for q in result["quotes"])):
        raise DraftError("材料一致性报告格式有误。", result)
    return result
