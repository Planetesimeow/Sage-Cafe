"""Stage a first-wave agent return for verification. Run with Python and jsonschema 4.x."""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parent
def load(path):
    return json.loads(path.read_text(encoding="utf-8"))

def validate(report):
    contract = load(ROOT / "review.schema.json")
    Draft202012Validator(contract, format_checker=FormatChecker()).validate(report)
    assignments = load(ROOT / "first-wave.json")
    jobs = assignments["batches"].get(report["batch_id"])
    if not jobs or report["baseline_release"] != assignments["baseline_release"]:
        raise ValueError("分组或基线版本不匹配")
    scopes = {job["scope_id"]:job for job in jobs}
    checks = {row["scope_id"]:row for row in report["checks"]}
    if set(checks) != set(scopes) or len(checks) != len(report["checks"]):
        raise ValueError("核对清单需逐一覆盖本组的任务")
    found = set()
    for fact in report["facts"]:
        scope_id = fact["scope_id"]
        if scope_id not in scopes or checks[scope_id]["status"] not in {"found","partial"}:
            raise ValueError("事实的范围或入口核对状态不匹配")
        is_exam = scopes[scope_id]["kind"] == "exam"
        if (fact["fact_kind"] == "exam_event") != is_exam or (fact["target"]["level"]=="exam") != is_exam:
            raise ValueError("JASSO 考试与学校招生范围不匹配")
        if not any(p["outcome"]=="read" for p in checks[scope_id]["pages_checked"]):
            raise ValueError("有候选事实的范围至少需要一处读到的原文")
        found.add(scope_id)
    if any(c["status"]=="found" and key not in found for key,c in checks.items()):
        raise ValueError("标记找到资料的任务缺少事实")
    return scopes

def stage(path, destination):
    report = load(path)
    validate(report)
    # Publish and evidence re-fetch are deliberately separate operations.
    payload = (json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
    digest = hashlib.sha256(payload).hexdigest()
    destination.mkdir(parents=True,exist_ok=True)
    result = destination / f"{report['batch_id']}-{digest}.json"
    with tempfile.NamedTemporaryFile(dir=destination,delete=False) as f:
        temp = Path(f.name)
    try:
        with temp.open("wb") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(temp,result)
        except FileExistsError:
            if result.read_bytes() != payload:
                raise ValueError("候选记录摘要不匹配")
    finally:
        temp.unlink(missing_ok=True)
    print(f"{report['batch_id']} 组：{len(report['checks'])} 项检查，{len(report['facts'])} 条待核事实。候选文件 {result.name}")
    return result

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("result",type=Path)
    parser.add_argument("--out",type=Path,required=True,help="私有候选目录，和对考生发布的文件分开放置")
    args=parser.parse_args()
    stage(args.result,args.out)

