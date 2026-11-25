from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import CurrentUser, DbSession, RuntimeSettings
from app.application.contract_service import ContractService
from app.application.serializers import contract_detail, contract_summary
from app.models import Approval, Contract, ContractVersion
from app.schemas import ApprovalCreate, RiskUpdate, SubmitRequest
from app.tools.comparison import compare_versions


router = APIRouter(prefix="/contracts", tags=["contracts"])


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
            selectinload(Contract.owner),
            selectinload(Contract.legal_owner),
        )
        .order_by(Contract.updated_at.desc())
    )
    if status:
        statement = statement.where(Contract.status == status)
    if contract_type:
        statement = statement.where(Contract.contract_type == contract_type)
    if actor.role == "submitter":
        statement = statement.where(Contract.owner_id == actor.id)
    contracts = list(db.scalars(statement))
    return [contract_summary(contract) for contract in contracts]


@router.post("", status_code=201)
def upload_contract(
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
    file: Annotated[UploadFile, File(...)],
    title: Annotated[str, Form()] = "",
    contract_type_hint: Annotated[str, Form()] = "auto",
) -> dict:
    content = file.file.read()
    if contract_type_hint.upper() not in {"AUTO", "NDA", "PROCUREMENT", "SERVICE"}:
        raise HTTPException(status_code=422, detail="合同类型参数无效")
    contract = ContractService(db, settings).create_contract(
        actor=actor,
        content=content,
        filename=file.filename or "contract.docx",
        mime_type=file.content_type,
        title=title,
        contract_type_hint=contract_type_hint,
    )
    return contract_detail(contract)


@router.get("/{contract_id}")
def get_contract(
    contract_id: str,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    contract = ContractService(db, settings).get_contract(contract_id)
    if actor.role == "submitter" and contract.owner_id != actor.id:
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


@router.post("/{contract_id}/versions")
def upload_version(
    contract_id: str,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
    file: Annotated[UploadFile, File(...)],
    title: Annotated[str | None, Form()] = None,
    contract_type_hint: Annotated[str, Form()] = "auto",
) -> dict:
    content = file.file.read()
    contract = ContractService(db, settings).add_version(
        contract_id=contract_id,
        actor=actor,
        content=content,
        filename=file.filename or "contract.docx",
        mime_type=file.content_type,
        title=title,
        contract_type_hint=contract_type_hint,
    )
    return contract_detail(contract)


@router.get("/{contract_id}/versions/{version_no}/comparison")
def compare_contract_versions(
    contract_id: str,
    version_no: int,
    db: DbSession,
    actor: CurrentUser,
    settings: RuntimeSettings,
) -> dict:
    contract = ContractService(db, settings).get_contract(contract_id)
    if actor.role == "submitter" and contract.owner_id != actor.id:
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
    if actor.role == "submitter" and contract.owner_id != actor.id:
        raise HTTPException(status_code=403, detail="无权下载该合同")
    version, path = service.get_version_file(
        contract_id,
        version_no,
    )
    return FileResponse(path, filename=version.filename, media_type=version.mime_type)
