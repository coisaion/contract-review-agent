from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.application.audit import record_audit
from app.config import Settings
from app.models import Approval, Contract, ContractVersion, RiskFinding, Rule, User
from app.parsers.document_parser import DocumentParseError, parse_document
from app.tools.storage import UploadValidationError, store_upload
from app.workflow.review_agent import ReviewAgent


class ContractService:
    def __init__(self, db: Session, settings: Settings):
        self.db = db
        self.settings = settings
        self.agent = ReviewAgent()

    def _rules(self) -> list[Rule]:
        return list(self.db.scalars(select(Rule).order_by(Rule.sort_order)))

    def _load_contract(self, contract_id: str) -> Contract:
        contract = self.db.scalar(
            select(Contract)
            .where(Contract.id == contract_id)
            .options(
                selectinload(Contract.versions).selectinload(ContractVersion.risks),
                selectinload(Contract.approvals).selectinload(Approval.reviewer),
                selectinload(Contract.audit_events),
                selectinload(Contract.owner),
                selectinload(Contract.legal_owner),
            )
            .execution_options(populate_existing=True)
        )
        if contract is None:
            raise HTTPException(status_code=404, detail="合同不存在")
        return contract

    def _require_upload_role(self, actor: User) -> None:
        if actor.role not in {"submitter", "admin"}:
            raise HTTPException(status_code=403, detail="当前角色无上传权限")

    def _require_reviewer(self, actor: User) -> None:
        if actor.role not in {"legal", "admin"}:
            raise HTTPException(status_code=403, detail="当前角色无法执行审批操作")

    def _parse_or_400(self, path: Path, filename: str, mime_type: str):
        try:
            return parse_document(path, filename, mime_type)
        except DocumentParseError as exc:
            if path.exists():
                path.unlink(missing_ok=True)
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    def _persist_risks(self, version: ContractVersion, findings: list[dict]) -> None:
        for finding in findings:
            version.risks.append(
                RiskFinding(
                    id=f"rsk_{uuid.uuid4().hex[:12]}",
                    rule_code=finding["rule_code"],
                    title=finding["title"],
                    severity=finding["severity"],
                    summary=finding["summary"],
                    quote=finding["quote"] or None,
                    page=int(finding["page"] or 1),
                    clause_ref=finding["clause_ref"],
                    suggestion=finding["suggestion"],
                    approver_role=finding["approver_role"],
                    status="OPEN",
                )
            )

    def create_contract(
        self,
        *,
        actor: User,
        content: bytes,
        filename: str,
        mime_type: str | None,
        title: str,
        contract_type_hint: str = "auto",
    ) -> Contract:
        self._require_upload_role(actor)
        contract_id = f"ctr_{uuid.uuid4().hex[:12]}"
        try:
            stored = store_upload(
                content=content,
                filename=filename,
                mime_type=mime_type,
                root=self.settings.data_dir / "uploads",
                contract_id=contract_id,
                version_no=1,
                max_upload_mb=self.settings.max_upload_mb,
            )
        except UploadValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        document = self._parse_or_400(stored.path, stored.original_filename, stored.mime_type)
        display_title = title.strip() or Path(stored.original_filename).stem
        analysis = self.agent.analyze(
            document,
            self._rules(),
            title=display_title,
            contract_type_hint=contract_type_hint,
        )

        contract = Contract(
            id=contract_id,
            title=display_title[:240],
            contract_type=analysis.contract_type,
            counterparty=analysis.meta.get("counterparty"),
            amount=analysis.meta.get("amount"),
            currency=analysis.meta.get("currency"),
            status="DRAFT",
            risk_level=analysis.risk_level,
            owner_id=actor.id,
            latest_version_no=1,
            page_count=document.page_count,
        )
        version = ContractVersion(
            id=f"ver_{uuid.uuid4().hex[:12]}",
            contract_id=contract_id,
            version_no=1,
            filename=stored.original_filename,
            mime_type=document.mime_type,
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            storage_path=str(stored.path),
            parse_mode=document.parse_mode,
            page_count=document.page_count,
            full_text=document.full_text,
            pages=document.pages,
            clauses=document.clauses,
            extracted_fields=analysis.fields,
            rule_results=analysis.rule_results,
            risk_score=analysis.risk_score,
            created_by=actor.id,
        )
        contract.versions.append(version)
        self._persist_risks(version, analysis.findings)
        self.db.add(contract)
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract_id,
            action="CONTRACT_UPLOADED",
            summary=f"上传合同《{display_title}》并完成规则审阅",
            detail={
                "version_no": 1,
                "filename": stored.original_filename,
                "contract_type": analysis.contract_type,
                "risk_score": analysis.risk_score,
                "risk_level": analysis.risk_level,
                "finding_count": len(analysis.findings),
            },
        )
        self.db.commit()
        return self._load_contract(contract_id)

    def add_version(
        self,
        *,
        contract_id: str,
        actor: User,
        content: bytes,
        filename: str,
        mime_type: str | None,
        title: str | None = None,
        contract_type_hint: str = "auto",
    ) -> Contract:
        contract = self._load_contract(contract_id)
        if actor.role != "admin" and actor.id != contract.owner_id:
            raise HTTPException(status_code=403, detail="仅提交人或管理员可上传修订版本")
        next_version = contract.latest_version_no + 1
        try:
            stored = store_upload(
                content=content,
                filename=filename,
                mime_type=mime_type,
                root=self.settings.data_dir / "uploads",
                contract_id=contract.id,
                version_no=next_version,
                max_upload_mb=self.settings.max_upload_mb,
            )
        except UploadValidationError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        document = self._parse_or_400(stored.path, stored.original_filename, stored.mime_type)
        analysis = self.agent.analyze(
            document,
            self._rules(),
            title=title or contract.title,
            contract_type_hint=contract_type_hint,
        )
        version = ContractVersion(
            id=f"ver_{uuid.uuid4().hex[:12]}",
            contract_id=contract.id,
            version_no=next_version,
            filename=stored.original_filename,
            mime_type=document.mime_type,
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            storage_path=str(stored.path),
            parse_mode=document.parse_mode,
            page_count=document.page_count,
            full_text=document.full_text,
            pages=document.pages,
            clauses=document.clauses,
            extracted_fields=analysis.fields,
            rule_results=analysis.rule_results,
            risk_score=analysis.risk_score,
            created_by=actor.id,
        )
        self._persist_risks(version, analysis.findings)
        contract.versions.append(version)
        contract.latest_version_no = next_version
        contract.page_count = document.page_count
        contract.contract_type = analysis.contract_type
        contract.counterparty = analysis.meta.get("counterparty")
        contract.amount = analysis.meta.get("amount")
        contract.currency = analysis.meta.get("currency")
        contract.risk_level = analysis.risk_level
        contract.status = "DRAFT"
        if title:
            contract.title = re.sub(r"\s+", " ", title).strip()[:240]
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract.id,
            action="VERSION_UPLOADED",
            summary=f"上传修订版本 v{next_version}，重新执行规则审阅",
            detail={
                "version_no": next_version,
                "filename": stored.original_filename,
                "risk_score": analysis.risk_score,
                "finding_count": len(analysis.findings),
            },
        )
        self.db.commit()
        return self._load_contract(contract.id)

    def submit_for_review(self, contract_id: str, actor: User, comment: str) -> Contract:
        contract = self._load_contract(contract_id)
        if actor.role != "admin" and actor.id != contract.owner_id:
            raise HTTPException(status_code=403, detail="仅提交人或管理员可提交审批")
        if contract.status == "PENDING_REVIEW":
            raise HTTPException(status_code=409, detail="合同已在审批中")
        if contract.status == "APPROVED":
            raise HTTPException(status_code=409, detail="已批准合同请先上传修订版本")
        contract.status = "PENDING_REVIEW"
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract.id,
            action="APPROVAL_SUBMITTED",
            summary=f"提交法务审批：{comment}",
            detail={"version_no": contract.latest_version_no, "comment": comment},
        )
        self.db.commit()
        return self._load_contract(contract.id)

    def decide(
        self,
        contract_id: str,
        actor: User,
        decision: str,
        comment: str,
    ) -> Contract:
        self._require_reviewer(actor)
        contract = self._load_contract(contract_id)
        if contract.status != "PENDING_REVIEW":
            raise HTTPException(status_code=409, detail="当前合同不在待审批状态")
        current_version = sorted(contract.versions, key=lambda item: item.version_no)[-1]
        approval = Approval(
            id=f"apr_{uuid.uuid4().hex[:12]}",
            contract_id=contract.id,
            version_id=current_version.id,
            reviewer_id=actor.id,
            decision=decision,
            comment=comment,
        )
        contract.approvals.append(approval)
        self.db.add(approval)
        contract.status = {
            "APPROVED": "APPROVED",
            "REJECTED": "REJECTED",
            "RETURNED": "CHANGES_REQUESTED",
        }[decision]
        contract.legal_owner_id = actor.id
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract.id,
            action=f"APPROVAL_{decision}",
            summary=f"{actor.name} {'批准' if decision == 'APPROVED' else '退回' if decision == 'RETURNED' else '拒绝'}合同",
            detail={
                "version_no": current_version.version_no,
                "decision": decision,
                "comment": comment,
            },
        )
        self.db.commit()
        return self._load_contract(contract.id)

    def update_risk(
        self,
        contract_id: str,
        risk_id: str,
        actor: User,
        status: str,
        note: str,
    ) -> Contract:
        self._require_reviewer(actor)
        contract = self._load_contract(contract_id)
        risk = next((item for item in contract.versions[-1].risks if item.id == risk_id), None)
        if risk is None:
            raise HTTPException(status_code=404, detail="风险项不存在或不属于当前版本")
        old_status = risk.status
        risk.status = status
        risk.status_note = note
        risk.updated_by = actor.id
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract.id,
            action="RISK_STATUS_UPDATED",
            summary=f"更新风险「{risk.title}」状态为 {status}",
            detail={
                "risk_id": risk.id,
                "rule_code": risk.rule_code,
                "from": old_status,
                "to": status,
                "note": note,
            },
        )
        self.db.commit()
        return self._load_contract(contract.id)

    def get_contract(self, contract_id: str) -> Contract:
        return self._load_contract(contract_id)

    def get_version_file(
        self,
        contract_id: str,
        version_no: int,
    ) -> tuple[ContractVersion, Path]:
        contract = self._load_contract(contract_id)
        version = next(
            (item for item in contract.versions if item.version_no == version_no),
            None,
        )
        if version is None:
            raise HTTPException(status_code=404, detail="合同版本不存在")
        path = Path(version.storage_path).resolve()
        upload_root = (self.settings.data_dir / "uploads").resolve()
        if upload_root not in path.parents or not path.exists():
            raise HTTPException(status_code=404, detail="原始文件不存在")
        return version, path
