"""Build DirectoryRoutes from a checksummed admissions ZIP (stdlib only)."""

import argparse
import hashlib
import json
import os
import re
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from zipfile import ZipFile


ROUTE_NAMES = {
    "私費外国人留学生特別入試": "自费外国留学生特别入学考试",
    "外国人留学生入学試験": "外国留学生入学考试",
    "外国人留学生特別選抜": "外国留学生特别选拔",
    "外国学校卒業学生特別選考（第1種・私費留学生）": "外国学校毕业生特别选考（第1种，自费留学生）",
    "私費外国人留学生選抜": "自费外国留学生选拔",
}

ROUND_NAMES = {"main": "本轮", "late": "后期", "first": "第一期", "second": "第二期", "type1_main": "本轮"}
SUBJECTS = {
    "japanese": "日语", "japanese_excluding_writing": "日语（不含记述）", "japanese_writing": "日语记述",
    "japan_and_world": "综合科目", "math_course_1": "数学课程1", "math_course_2": "数学课程2",
    "math_course_unspecified": "数学（课程待向学校核对）", "physics": "物理", "chemistry": "化学", "biology": "生物",
    "total": "指定科目合计",
}
SCALES = {"eju_800": "800", "points_400": "400", "points_50": "50", "points_120": "120", "band_6": "6",
          "band_9": "9", "points_990": "990"}
CONDITIONS = {
    "watching": "关注本路线",
    "applied": "已出愿后适用",
    "admitted": "获录取后适用",
    "passed_first_round": "通过第一轮后适用",
    "using_hand_delivery": "选择现场交件时适用",
    "using_post": "选择邮寄申请材料时适用",
    "applied_with_prior_eju": "已出愿并选择已有 EJU 成绩路径",
    "applied_with_november_pending": "已出愿并选择 11 月 EJU 待出分路径",
    "admitted_on_path_a": "已录取并选择已有 EJU 成绩路径",
    "admitted_on_path_b": "经 11 月 EJU 成绩确认录取",
    "uncertain_eligibility": "本人出愿资格存疑且需向学校照会",
    "both_eju_tickets_submitted": "已提交两张 EJU 准考证",
    "approved_pending_qualification_b_or_c": "已取得校方对资格证明延期提交的事先许可",
    "admitted_with_toefl": "已录取且选择托福作为英语成绩",
}


def compact(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def load_inputs(archive):
    with ZipFile(archive) as z:
        releases = [name for name in z.namelist() if Path(name).name == "release.json" and "__MACOSX" not in Path(name).parts]
        if len(releases) != 1:
            raise ValueError("需要一个带 release.json 的全国名录发布包。")
        root = Path(releases[0]).parent
        release = json.loads(z.read(releases[0]))
        def checked(name):
            payload = z.read(str(root / name))
            if hashlib.sha256(payload).hexdigest() != release["sha256"][name]:
                raise ValueError(f"发布包校验失败：{name}")
            return json.loads(payload)
        return release, checked("admissions.catalog.json"), checked("workflow.rules.json")


def source_ids(data):
    if isinstance(data, dict):
        if "source_id" in data:
            yield data["source_id"]
        for item in data.values():
            yield from source_ids(item)
    elif isinstance(data, list):
        for item in data:
            yield from source_ids(item)


def indexed(rows):
    answer = {row["id"]: row for row in rows}
    if len(answer) != len(rows):
        raise ValueError("输入记录编号重复。")
    return answer


def validate_date(value, precision):
    if not value:
        return
    if precision == "date":
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", value):
            raise ValueError(f"日期精度与格式不一致：{value}")
        date.fromisoformat(value)
    elif precision in {"minute", "approximate_minute"}:
        if "T" not in value or datetime.fromisoformat(value).utcoffset() != timedelta(hours=9):
            raise ValueError(f"时刻未标为日本当地时间：{value}")
    else:
        raise ValueError(f"未识别的日期精度：{precision}")


def relative_note(event):
    if event.get("relative_hours"):
        hours = event["relative_hours"]["hours"]
        return f"须先录入本人网申完成时刻。从该时刻起 {hours} 小时，并以学校最晚期限为上限。"
    rule = event["personal_deadline"]
    days = rule["days_including_anchor"]
    time = rule.get("local_deadline_hhmm")
    return (f"须先录入本人网申完成日期。以网申当日为第 1 天，第 {days} 个日本日历日"
            + (f" {time}" if time else "") + "截止，与学校公布的最晚期限取较早者。")


def calendar_event(offering, university_id, evt, primary_source, selection_location, predicates):
    if evt["timezone"] != "Asia/Tokyo":
        raise ValueError(f"未识别的校方时区：{evt['timezone']}")
    precision = evt["precision"]
    at, end = evt.get("at"), evt.get("end_at")
    validate_date(at, precision)
    validate_date(end, precision)
    if end and (not at or end < at):
        raise ValueError(f"结束时间早于起始时间：{evt}")
    trigger, code = evt["trigger"], evt["code"]
    if trigger not in predicates:
        raise ValueError(f"招生规则未定义条件：{trigger}")
    condition = CONDITIONS[trigger]
    gates = [trigger]
    if not at:
        mode, condition = "undated", "确切日期待校方公布"
    elif evt.get("relative_hours") or evt.get("personal_deadline"):
        mode, condition = "personal", relative_note(evt)
    elif university_id == "ycu" and code == "documents_arrive":
        # The published label expressly restricts this delivery date to postal applicants.
        mode, condition, gates = "conditional", CONDITIONS["using_post"], [trigger, "using_post"]
    elif university_id == "hit" and code in {"enrollment_post", "enrollment_in_person"}:
        # Enrolment delivery is a separate operation from the initial application.
        method = "postal" if code == "enrollment_post" else "in_person"
        mode = "conditional"
        condition = "已获录取并符合邮寄办理入学手续条件" if method == "postal" else "已获录取并采用到校办理入学手续"
        gates = [trigger, "enrollment_" + method]
    elif trigger == "watching":
        mode = "public"
    elif trigger in {"applied", "passed_first_round", "admitted"}:
        mode = "preview"
    else:
        mode = "conditional"

    result = dict(evt)
    result.update(id=f"{offering['id']}:{code}", mode=mode, condition=condition, gates=gates)
    # This key is only for grouping a shared published notice. Per-user changes use event.id.
    semantic = {k: result[k] for k in ("code", "label_zh", "at", "end_at", "precision", "timezone",
                "trigger", "cutoff_type", "time_note_zh", "personal_deadline", "relative_hours", "mode", "gates") if k in result}
    semantic["sourceIds"] = sorted({ref["source_id"] for ref in evt["evidence"]}) or [primary_source]
    if evt["cutoff_type"] == "exam" or "check_in" in code or code == "gather":
        semantic["location"] = selection_location
    fingerprint = hashlib.sha256(compact(semantic).encode("utf-8")).hexdigest()[:18]
    result["sharedKey"] = ":".join(map(str, [university_id, offering["entry_year"], offering["entry_month"],
                                            offering["route_ja"], offering["round"], code, fingerprint]))
    return result


def subject_groups(groups):
    parts = []
    for group in groups:
        subjects = [SUBJECTS[s] for s in group["subjects"]]
        minimum = group["min_count"]
        if minimum == len(subjects):
            parts.append("、".join(subjects))
        else:
            parts.append("（" + "、".join(subjects) + f"中选 {minimum} 科）")
    return "、".join(parts)


def threshold(item, subject=True):
    operator = {"gte": "≥", "gt": ">", "lte": "≤", "lt": "<", "eq": "="}[item["operator"]]
    scale = SCALES.get(item["scale"])
    value = f"{item['value']:g}" + (f"/{scale}" if scale else "")
    return (SUBJECTS[item["metric"]] if subject else "") + " " + operator + " " + value


def rule_summary(scores):
    eju, english = scores["eju"], scores["english"]
    result = []
    if eju["required"]:
        sessions = "、".join(eju["accepted_sessions"])
        parts = subject_groups(eju["all_of_subject_groups"])
        alternatives = [subject_groups(path["all_of_subject_groups"]) for path in eju.get("any_of_subject_paths", [])]
        if alternatives:
            parts += "，另选 " + " 或 ".join("〔" + x + "〕" for x in alternatives)
        result.append("EJU 认可 " + sessions + ("，须在同一次考试报考" if eju.get("same_session") else "，须报考") + parts + "。")
        langs = eju.get("permitted_non_japanese_subject_languages", [])
        if langs:
            result.append("日语科目以外的出题语言为" + "或".join({"ja": "日语", "en": "英语"}[lang] for lang in langs) + "。")
        status = eju["numeric_gate_status"]
        if status == "relative_to_session_mean":
            result.append("规定科目须逐项达到同考次全国平均分，日语分开核对听解・听读解、读解及记述。缺分项或官方均值时留待核对。")
        elif status == "explicitly_no_minimum":
            result.append("校方明确 EJU 不设最低分，仍须核对考次及规定科目。")
        elif status == "not_stated_in_application_rules":
            result.append("出愿规定未列 EJU 固定最低分。")
        for item in eju.get("hard_minimum_scores", []):
            parts = "、".join(SUBJECTS[p] for p in eju.get("total_components", []))
            result.append("EJU " + threshold(item) + (f"（计入{parts}）" if parts else "") + "。")
        if eju.get("official_guidance_scores"):
            guidance = "，".join(threshold(item) for item in eju["official_guidance_scores"])
            result.append("校方将" + guidance + "列为参考目标。")
        if eju.get("pending_score_policy"):
            pending = eju["pending_score_policy"]
            result.append("允许 " + "、".join(pending.get("sessions", [])) + " 待出分路径，最终须以正式成绩核对。")

    if english["requirement"] == "not_required":
        result.append("本路线不要求外部英语标化成绩。")
    else:
        opts = english["options"]
        ibt = next((o for o in opts if o["test"] == "toefl_ibt"), None)
        description = f"校方列有 {len(opts)} 项英语考试或形式，择一提交。" if len(opts) > 1 else "英语标化按指定考试提交。"
        if ibt:
            minima = ibt.get("minimum_any_of", [])
            ranges = {r["scale"]: r for r in ibt.get("minimum_test_date_ranges", [])}
            def by_date(score):
                when = ranges.get(score["scale"], {})
                dates = []
                if when.get("start"):
                    dates.append(when["start"] + " 起")
                if when.get("end"):
                    dates.append(when["end"] + " 及以前")
                return " ".join(dates + [threshold(score, subject=False).strip()])
            score_text = ("，" if ranges else " 或 ").join(by_date(s) for s in minima)
            label = "TOEFL iBT "
            if score_text:
                description += label + score_text + "。"
            elif ibt.get("numeric_minimum_status") == "any_score_accepted":
                description += label + "须有成绩，未设固定最低分。"
            first, last = ibt.get("test_on_or_after"), ibt.get("test_on_or_before")
            if first and last:
                description += f"认可的托福考试日为 {first} 至 {last}。"
            elif first:
                description += f"托福考试日应在 {first} 当日或之后。"
            elif ibt.get("valid_within_years_of_application_close"):
                description += f"托福考试须在出愿截止日前 {ibt['valid_within_years_of_application_close']} 年内。"
        result.append(description)
        if english.get("proof_policy_zh"):
            result.append(english["proof_policy_zh"])
    return result


def convert(release, catalog, workflow):
    programs, schools = indexed(catalog["programs"]), indexed(catalog["institutions"])
    sources = indexed(catalog["sources"])
    predicates = dict(workflow["predicates"])
    # These two flags describe the enrolment option explicitly identified in the Hitotsubashi evidence.
    # No eligibility inference from a mailing address or an earlier application channel is made.
    predicates["enrollment_postal"] = {"field": "enrollment.verified_method", "op": "eq", "value": "postal"}
    predicates["enrollment_in_person"] = {"field": "enrollment.verified_method", "op": "eq", "value": "in_person"}
    routes = []
    target_year = catalog["scope"]["entry_year"]
    for o in catalog["offerings"]:
        if o["official_status"] != "published" or o["entry_year"] != target_year or o["level"] != "undergraduate_first_year":
            continue
        program = programs[o["program_id"]]
        inst_id = program["institution_id"]
        school = schools[inst_id]
        primary = o["evidence"][0]
        rule_source = sources[primary["source_id"]]
        kind = program.get("admission_unit_kind") or ("major" if program.get("major_ja") else
            "department" if program.get("department_ja") else "faculty")
        route = {
            "id": o["id"], "programId": program["id"], "institutionId": inst_id, "university": school["name_zh"],
            "universityJa": school["name_ja"], "unit": program["label_zh"], "unitKind": kind,
            "unitJa": program.get("admission_unit_ja") or program.get("major_ja") or program.get("department_ja") or program["faculty_ja"],
            "facultyJa": program["faculty_ja"], "departmentJa": program.get("department_ja"), "majorJa": program.get("major_ja"),
            "campusJa": program.get("campus_ja"), "route": ROUTE_NAMES.get(o["route_ja"],o["route_ja"]), "routeJa": o["route_ja"],
            "round": o["round"], "roundLabel": ROUND_NAMES.get(o["round"],o.get("round_ja") or o["round"]), "roundJa": o.get("round_ja"),
            "year": o["entry_year"], "month": o["entry_month"], "level": o["level"], "levelLabel": "本科一年级入学",
            "officialStatus": o["official_status"], "applicationUrl": o["application_url"],
            "source": rule_source["url"], "sourceId": primary["source_id"], "pages": primary.get("pdf_pages", []),
            "evidence": o["evidence"], "programEvidence": program.get("evidence", []), "scores": o["scores"],
            "rules": rule_summary(o["scores"]), "eligibility": o["eligibility_review"],
            "selection": o["selection"], "places": o["places"], "destinationSelection": o.get("destination_selection"),
            "events": [calendar_event(o, inst_id, e, primary["source_id"], o["selection"].get("location_ja"), predicates) for e in o["events"]],
        }
        indexed(route["events"])
        routes.append(route)
    indexed(routes)
    if len(routes) != release["counts"]["number_of_offerings"]:
        raise ValueError("已发布本科路线数量与 ZIP 清单不一致。")
    benchmarks = catalog["eju_session_benchmarks"]
    used = set(source_ids(routes)) | set(source_ids(benchmarks))
    return {"asOf": catalog["as_of"], "year": target_year, "release": release["release"], "routes": routes,
            "sources": {k: sources[k] for k in sorted(used)}, "benchmarks": benchmarks,
            "predicates": predicates, "conditionContract": workflow["condition_input_contract"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip", type=Path)
    parser.add_argument("output_js", type=Path)
    args = parser.parse_args()
    data = convert(*load_inputs(args.zip))
    js = ("/* Generated by build_routes.py from the admissions release ZIP. */\n"
          "window.DirectoryRoutes=(()=>{\nconst data=" + compact(data).replace("<", "\\u003c") +
          ";\ndata.byId=Object.fromEntries(data.routes.map(route=>[route.id,route]));\nreturn data;\n})();\n")
    args.output_js.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=args.output_js.parent, delete=False) as f:
        try:
            f.write(js)
            f.flush()
            os.fchmod(f.fileno(), 0o644)
            os.replace(f.name, args.output_js)
        finally:
            if os.path.exists(f.name):
                os.unlink(f.name)
    print(f"{len(data['routes'])} routes, {sum(len(r['events']) for r in data['routes'])} events.")


if __name__ == "__main__":
    main()
