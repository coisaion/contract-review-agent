from __future__ import annotations

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession, RuntimeSettings
from app.application.contract_service import ContractService
from app.application.serializers import contract_detail, contract_summary
from app.application.report_service import ReportService
from app.auth.permissions import can_view_contract
from app.models import Approval, ApprovalStep, Contract, ContractVersion, ProcessingJob
from app.schemas import (
    ApprovalCreate,
    AssignmentUpdate,
    ReminderCreate,
    RiskUpdate,
    SubmitRequest,
)
from app.tasks.runner import enqueue_processing_job
from app.tools.comparison import compare_versions


router = APIRouter(prefix="/contracts", tags=["contracts"])
UPLOAD_CHUNK_SIZE = 1024 * 1024


def _read_upload_limited(file: UploadFile, request: Request, settings) -> bytes:
    limit = settings.max_upload_mb * 1024 * 1024
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > limit + (2 * 1024 * 1024):
                raise HTTPException(
                    status_code=413,
                    detail=f"文件大小不能超过 {settings.max_upload_mb} MB",
                )
        except ValueError:
            pass
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = file.file.read(UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise HTTPException(
                status_code=413,
                detail=f"文件大小不能超过 {settings.max_upload_mb} MB",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.get("")
def list_contracts(
    db: DbSession,
    actor: CurrentUser,
    status: str | None = None,
    contract_type: str | None = None,
) -> list[dict]:
    statement = (
        select(Contract)
        .options(
            selectinload(Contract.versions).selectinload(ContractVersion.risks),
            selectinload(Contract.approval_steps).selectinload(ApprovalStep.assignee),
            selectinload(Contract.owner),
            selectinload(Contract.legal_owner),
            selectinload(Contract.assigned_legal),
        )
        .order_by(Contract.updated_at.desc())
    )
    if status:
        statement = statement.where(Contract.status == status)
    if contract_type:
        statement = statement.where(Contract.contract_type == contract_type)
    if actor.role == "submitter":
        statement = statement.where(Contract.owner_id == actor.id)
    elif actor.role == "legal":
        statement = statement.where(Contract.assigned_legal_id == actor.id)
    elif actor.role == "finance":
        statement = statement.where(
            Contract.approval_steps.any(ApprovalStep.assignee_id == actor.id)
        )
    contracts = list(db.scalars(statement))
    return [contract_summary(contract) for contract in contracts]


@router.post("", status_code=201)
def upload_contract(
    request: Request,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
    file: Annotated[UploadFile, File(...)],
    title: Annotated[str, Form()] = "",
    contract_type_hint: Annotated[str, Form()] = "auto",
) -> dict:
    content = _read_upload_limited(file, request, settings)
    if contract_type_hint.upper() not in {"AUTO", "NDA", "PROCUREMENT", "SERVICE"}:
        raise HTTPException(status_code=422, detail="合同类型参数无效")
    service = ContractService(db, settings)
    contract, job = service.create_upload(
        actor=actor,
        content=content,
        filename=file.filename or "contract.docx",
        mime_type=file.content_type,
        title=title,
        contract_type_hint=contract_type_hint,
    )
    enqueue_processing_job(job.id, settings)
    refreshed = service.get_contract(contract.id)
    return contract_detail(refreshed)


@router.get("/{contract_id}")
def get_contract(
    contract_id: str,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    contract = ContractService(db, settings).get_contract(contract_id)
    if not can_view_contract(actor, contract):
        raise HTTPException(status_code=403, detail="无权查看该合同")
    return contract_detail(contract)


@router.post("/{contract_id}/submit")
def submit_contract(
    contract_id: str,
    payload: SubmitRequest,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    contract = ContractService(db, settings).submit_for_review(
        contract_id,
        actor,
        payload.comment,
        assigned_legal_id=payload.assigned_legal_id,
        due_at=payload.due_at,
    )
    return contract_detail(contract)


@router.post("/{contract_id}/approvals", status_code=201)
def decide_contract(
    contract_id: str,
    payload: ApprovalCreate,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    contract = ContractService(db, settings).decide(
        contract_id,
        actor,
        payload.decision,
        payload.comment,
    )
    return contract_detail(contract)


@router.patch("/{contract_id}/risks/{risk_id}")
def update_risk(
    contract_id: str,
    risk_id: str,
    payload: RiskUpdate,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    contract = ContractService(db, settings).update_risk(
        contract_id,
        risk_id,
        actor,
        payload.status,
        payload.note,
    )
    return contract_detail(contract)


@router.patch("/{contract_id}/assignment")
def assign_contract(
    contract_id: str,
    payload: AssignmentUpdate,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    contract = ContractService(db, settings).assign(
        contract_id,
        actor,
        payload.assigned_legal_id,
        payload.due_at,
    )
    return contract_detail(contract)


@router.post("/{contract_id}/remind")
def remind_contract(
    contract_id: str,
    payload: ReminderCreate,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    contract = ContractService(db, settings).remind(
        contract_id,
        actor,
        payload.message,
    )
    return contract_detail(contract)


@router.post("/{contract_id}/versions")
def upload_version(
    request: Request,
    contract_id: str,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
    file: Annotated[UploadFile, File(...)],
    title: Annotated[str | None, Form()] = None,
    contract_type_hint: Annotated[str, Form()] = "auto",
) -> dict:
    service = ContractService(db, settings)
    service.preflight_version_upload(contract_id, actor)
    content = _read_upload_limited(file, request, settings)
    contract, job = service.create_version_upload(
        contract_id=contract_id,
        actor=actor,
        content=content,
        filename=file.filename or "contract.docx",
        mime_type=file.content_type,
        title=title,
        contract_type_hint=contract_type_hint,
    )
    enqueue_processing_job(job.id, settings)
    return contract_detail(service.get_contract(contract.id))


@router.get("/{contract_id}/versions/{version_no}/comparison")
def compare_contract_versions(
    contract_id: str,
    version_no: int,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    contract = ContractService(db, settings).get_contract(contract_id)
    if not can_view_contract(actor, contract):
        raise HTTPException(status_code=403, detail="无权查看该合同")
    versions = sorted(contract.versions, key=lambda item: item.version_no)
    target = next((item for item in versions if item.version_no == version_no), None)
    if target is None:
        raise HTTPException(status_code=404, detail="合同版本不存在")
    previous = next((item for item in reversed(versions) if item.version_no < version_no), None)
    if previous is None:
        raise HTTPException(status_code=409, detail="首个版本没有可比较的历史版本")
    return compare_versions(previous, target)


@router.get("/{contract_id}/versions/{version_no}/file")
def download_version(
    contract_id: str,
    version_no: int,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> FileResponse:
    service = ContractService(db, settings)
    contract = service.get_contract(contract_id)
    if not can_view_contract(actor, contract):
        raise HTTPException(status_code=403, detail="无权下载该合同")
    version, path = service.get_version_file(
        contract_id,
        version_no,
    )
    return FileResponse(path, filename=version.filename, media_type=version.mime_type)


@router.post("/{contract_id}/processing/{job_id}/retry")
def retry_processing(
    contract_id: str,
    job_id: str,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    contract = ContractService(db, settings).get_contract(contract_id)
    if not can_view_contract(actor, contract):
        raise HTTPException(status_code=403, detail="无权操作该合同")
    job = db.get(ProcessingJob, job_id)
    if job is None or job.contract_id != contract_id:
        raise HTTPException(status_code=404, detail="处理任务不存在")
    if job.status != "FAILED":
        raise HTTPException(status_code=409, detail="仅失败任务可以重试")
    if not Path(job.version.storage_path).exists():
        raise HTTPException(
            status_code=409,
            detail="失败任务的原文件已清理，不能重试，请重新上传合同版本",
        )
    claimed = db.execute(
        update(ProcessingJob)
        .where(
            ProcessingJob.id == job_id,
            ProcessingJob.contract_id == contract_id,
            ProcessingJob.status == "FAILED",
        )
        .values(
            status="QUEUED",
            error=None,
            progress=0,
            completed_at=None,
        )
        .execution_options(synchronize_session=False)
    ).rowcount
    if claimed != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="任务已被其他请求重新入队")
    if job.version.version_no == contract.latest_version_no:
        contract.processing_status = "QUEUED"
    db.commit()
    enqueue_processing_job(job.id, settings)
    return contract_detail(ContractService(db, settings).get_contract(contract_id))


@router.get("/{contract_id}/reports/{kind}")
def export_report(
    contract_id: str,
    kind: str,
    background_tasks: BackgroundTasks,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
    output_format: str = "pdf",
) -> FileResponse:
    if kind not in {"review", "memo"}:
        raise HTTPException(status_code=422, detail="报告类型必须为 review 或 memo")
    if output_format not in {"pdf", "docx"}:
        raise HTTPException(status_code=422, detail="导出格式必须为 pdf 或 docx")
    service = ContractService(db, settings)
    contract = service.get_contract(contract_id)
    if not can_view_contract(actor, contract):
        raise HTTPException(status_code=403, detail="无权导出该合同")
    if kind == "memo" and contract.latest_version_no < 2:
        raise HTTPException(status_code=409, detail="至少需要两个版本才能生成修订备忘录")
    try:
        path, filename = ReportService(db, settings).generate(
            contract=contract,
            actor=actor,
            kind=kind,
            output_format=output_format,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    media_type = (
        "application/pdf"
        if output_format == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    background_tasks.add_task(path.unlink, missing_ok=True)
    return FileResponse(
        path,
        filename=filename,
        media_type=media_type,
        background=background_tasks,
    )
