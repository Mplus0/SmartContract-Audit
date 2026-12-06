"""从已有协同审计或教学案例发起修复，查询本地任务与正式实验。"""
import json
import threading
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.api.audit import valid_id
from backend.models import AuditInput
from backend.services.jobs import ROOT, RUNTIME, jobs, save_json
from backend.services.repair import execute, prepare, read_record
from backend.services.repair_checks import REQUIREMENTS, TEACHING, teaching_input

router = APIRouter(prefix="/api/repairs", tags=["repairs"])
ARCHIVE = ROOT / "experiments/results/ai-repair-v2"
TASKS = RUNTIME / "repairs"
pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="repair")
lock = threading.Lock()


def recover():
    for path in TASKS.glob("*/report.json"):
        record = read_record(path.parent)
        if record["status"] in ("queued", "running"):
            record.update(status="interrupted", error="服务已重启，保留已保存的阶段记录；中断时的用量可能未知。")
            save_json(path, record)


def public_record(folder):
    if not (folder / "report.json").is_file():
        raise HTTPException(404, "修复记录不存在")
    r = read_record(folder)
    stages = r["stages"]
    for name in ("before", "after", "generation"):
        meta = stages[name].pop("metadata", {})
        stages[name]["attempt_count"] = len(meta.get("attempts", []))
        stages[name]["cost"] = meta.get("cost")
    for field, file in (("original", "original.sol"), ("candidate", "candidate.sol"), ("diff", "changes.diff")):
        path = folder / file
        r[field] = path.read_bytes().decode("utf-8") if path.is_file() else None
    return r


@router.get("/history")
def history():
    path = ARCHIVE / "summary.json"
    return json.loads(path.read_bytes()) if path.is_file() else {"cases": [], "totals": {}}


@router.get("/history/{key}")
def historical_case(key: str):
    if key not in TEACHING:
        raise HTTPException(404, "教学案例不存在")
    return public_record(ARCHIVE/key)


@router.get("/jobs/{job_id}")
def get_job(job_id: str):
    return public_record(TASKS / valid_id(job_id))


class StartRepair(BaseModel):
    request_id: str
    case_id: str | None = None
    audit_id: str | None = None
    requirements: str = Field(default="", max_length=6000)


@router.post("", status_code=202)
def start(body: StartRepair):
    folder = TASKS / valid_id(body.request_id)
    if bool(body.case_id) == bool(body.audit_id):
        raise HTTPException(422, "请选择一条协同审计记录或一个教学案例")
    origin = {"audit_id": body.audit_id, "case_id": body.case_id, "user_requirements": body.requirements.strip()}
    with lock:
        if folder.exists():
            r = read_record(folder)
            if r["origin"] != origin:
                raise HTTPException(409, "此任务编号已用于不同请求")
            return {"id": body.request_id, "status": r["status"]}
        prior = None
        if body.case_id:
            if body.case_id not in TEACHING:
                raise HTTPException(404, "未知教学案例")
            contract = teaching_input(body.case_id)
            requirements = "\n".join(filter(None, (REQUIREMENTS[body.case_id], body.requirements.strip())))
        else:
            ident = valid_id(body.audit_id)
            try:
                audit_job = jobs.get(ident)
            except FileNotFoundError:
                raise HTTPException(404, "未找到协同审计任务")
            prior = (audit_job["methods"].get("collaborative") or {}).get("result")
            if not prior or prior["status"] != "success" or not prior["findings"]:
                raise HTTPException(422, "请先取得有目标发现的成功协同审计结果")
            data = audit_job["input"]
            contract = AuditInput(data["sample_id"], data["source"], data["file_name"], data["compiler_version"])
            requirements = body.requirements.strip()
            if not requirements:
                raise HTTPException(422, "请填写需要保留的原有功能")
        record = prepare(folder, contract, requirements, origin)
        pool.submit(execute, folder, prior)
        return {"id": body.request_id, "status": record["status"]}
