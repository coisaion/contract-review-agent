from __future__ import annotations

import hashlib
import re
import time
import uuid
from difflib import SequenceMatcher
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.application.audit import record_audit
from app.application.approval_service import ApprovalService
from app.config import Settings
from app.models import (
    Approval,
    ApprovalStep,
    Contract,
    ContractVersion,
    ProcessingJob,
    RiskFinding,
    Rule,
    User,
    utc_now,
)
from app.parsers.document_parser import DocumentParseError, parse_document
from app.services.rule_sets import RuleSetService
from app.tools.storage import UploadValidationError, store_upload
from app.workflow.review_agent import ReviewAgent


class ContractService:
    def __init__(self, db: Session, settings: Settings):
        self.db = db
        self.settings = settings
        self.agent = ReviewAgent()

    def _rules(self) -> list[Rule]:
        return list(self.db.scalars(select(Rule).order_by(Rule.sort_order)))

    def _load_contract(self, contract_id: str, *, for_update: bool = False) -> Contract:
        statement = (
            select(Contract)
            .where(Contract.id == contract_id)
            .options(
                selectinload(Contract.versions).selectinload(ContractVersion.risks),
                selectinload(Contract.approvals).selectinload(Approval.reviewer),
                selectinload(Contract.approval_steps).selectinload(ApprovalStep.assignee),
                selectinload(Contract.audit_events),
                selectinload(Contract.processing_jobs),
                selectinload(Contract.notifications),
                selectinload(Contract.owner),
                selectinload(Contract.legal_owner),
                selectinload(Contract.assigned_legal),
            )
            .execution_options(populate_existing=True)
        )
        if for_update:
            statement = statement.with_for_update()
        contract = self.db.scalar(statement)
        if contract is None:
            raise HTTPException(status_code=404, detail="合同不存在")
        return contract

    def _require_upload_role(self, actor: User) -> None:
        if actor.role not in {"submitter", "admin"}:
            raise HTTPException(status_code=403, detail="当前角色无上传权限")

    def _require_reviewer(self, actor: User) -> None:
        if actor.role not in {"legal", "legal_lead", "finance", "admin"}:
            raise HTTPException(status_code=403, detail="当前角色无法执行审批操作")

    def _parse_or_400(
        self,
        path: Path,
        filename: str,
        mime_type: str,
        *,
        deadline: float | None = None,
    ):
        try:
            return parse_document(
                path,
                filename,
                mime_type,
                ocr_enabled=self.settings.ocr_enabled,
                ocr_min_chars=self.settings.ocr_min_chars_per_page,
                max_document_pages=self.settings.max_document_pages,
                max_ocr_pages=self.settings.max_ocr_pages,
                max_docx_uncompressed_mb=self.settings.max_docx_uncompressed_mb,
                max_docx_members=self.settings.max_docx_members,
                deadline=deadline,
            )
        except DocumentParseError as exc:
            path.unlink(missing_ok=True)
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @staticmethod
    def _evidence_hash(finding: dict) -> str:
        value = re.sub(
            r"\s+",
            "",
            f"{finding.get('rule_code', '')}|{finding.get('quote', '')}|{finding.get('summary', '')}",
        )
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    @staticmethod
    def _similarity(left: str | None, right: str | None) -> float:
        left_norm = re.sub(r"\s+", "", left or "")
        right_norm = re.sub(r"\s+", "", right or "")
        if not left_norm or not right_norm:
            return 0.0
        return SequenceMatcher(None, left_norm, right_norm).ratio()

    def _persist_risks(
        self,
        version: ContractVersion,
        findings: list[dict],
        previous_version: ContractVersion | None = None,
    ) -> None:
        previous_risks = previous_version.risks if previous_version else []
        for finding in findings:
            evidence_hash = self._evidence_hash(finding)
            inherited = None
            for old in previous_risks:
                if old.rule_code != finding["rule_code"]:
                    continue
                same_hash = old.evidence_hash == evidence_hash
                similar = self._similarity(old.quote, finding.get("quote")) >= 0.72
                if same_hash or similar:
                    inherited = old
                    break
            risk = RiskFinding(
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
                evidence_hash=evidence_hash,
            )
            if inherited and inherited.status != "OPEN":
                risk.status = inherited.status
                risk.status_note = inherited.status_note
                risk.updated_by = inherited.updated_by
                risk.inherited_from_risk_id = inherited.id
                risk.inherited_from_version_id = inherited.version_id
                risk.inherited_at = utc_now()
            version.risks.append(risk)

    def _load_job(self, job_id: str) -> ProcessingJob:
        job = self.db.scalar(
            select(ProcessingJob)
            .where(ProcessingJob.id == job_id)
            .options(
                selectinload(ProcessingJob.version),
                selectinload(ProcessingJob.contract).selectinload(Contract.versions).selectinload(ContractVersion.risks),
            )
        )
        if job is None:
            raise HTTPException(status_code=404, detail="处理任务不存在")
        return job

    def process_job(self, job_id: str) -> Contract:
        job = self._load_job(job_id)
        if job.status == "COMPLETED":
            return self._load_contract(job.contract_id)
        job.status = "PARSING"
        job.started_at = utc_now()
        job.attempts += 1
        job.error = None
        job.progress = 10
        is_latest_version = job.version.version_no == job.contract.latest_version_no
        if is_latest_version:
            job.contract.processing_status = "PARSING"
        self.db.commit()

        version = job.version
        contract = job.contract
        path = Path(version.storage_path)
        hint = str(job.payload.get("contract_type_hint", "auto"))
        title = str(job.payload.get("title") or contract.title)
        deadline = time.monotonic() + self.settings.task_timeout_seconds
        try:
            job.status = "EXTRACTING"
            job.progress = 30
            if is_latest_version:
                contract.processing_status = "EXTRACTING"
            self.db.commit()
            document = self._parse_or_400(
                path,
                version.filename,
                version.mime_type,
                deadline=deadline,
            )
            if document.parse_mode in {"PDF_OCR", "PDF_MIXED"}:
                job.status = "OCR"
                job.progress = 50
                if is_latest_version:
                    contract.processing_status = "OCR_COMPLETE"
                self.db.commit()
            meta, fields = ReviewAgent().analyze(
                document,
                [],
                title=title,
                contract_type_hint=hint,
            ).meta, None
            contract_type = str(meta["contract_type"])
            rule_version = RuleSetService(self.db).published_version(contract_type)
            rules = RuleSetService(self.db).published_rules(contract_type)
            job.status = "CHECKING"
            job.progress = 70
            if is_latest_version:
                contract.processing_status = "CHECKING"
            self.db.commit()
            analysis = self.agent.analyze(
                document,
                rules,
                title=title,
                contract_type_hint=contract_type,
            )
            self._ensure_task_deadline(path, deadline)
            previous = max(
                (
                    item
                    for item in contract.versions
                    if item.version_no < version.version_no and item.full_text
                ),
                key=lambda item: item.version_no,
                default=None,
            )
            version.parse_mode = document.parse_mode
            version.page_count = document.page_count
            version.full_text = document.full_text
            version.pages = document.pages
            version.clauses = document.clauses
            version.extracted_fields = analysis.fields
            version.rule_results = analysis.rule_results
            version.rule_set_version_id = rule_version.id
            version.ocr_confidence = document.ocr_confidence
            version.ocr_page_count = document.ocr_page_count
            version.parse_warnings = document.warnings or []
            version.risk_score = analysis.risk_score
            if previous is not None:
                version.risks.clear()
            self._persist_risks(version, analysis.findings, previous)
            contract.latest_version_no = max(contract.latest_version_no, version.version_no)
            contract.page_count = document.page_count
            contract.contract_type = analysis.contract_type
            contract.counterparty = analysis.meta.get("counterparty")
            contract.amount = analysis.meta.get("amount")
            contract.currency = analysis.meta.get("currency")
            contract.risk_level = analysis.risk_level
            if is_latest_version:
                contract.processing_status = "COMPLETED"
                if contract.status == "PROCESSING":
                    contract.status = "DRAFT"
            job.status = "COMPLETED"
            job.progress = 100
            job.completed_at = utc_now()
            record_audit(
                self.db,
                actor_id=job.created_by,
                contract_id=contract.id,
                action="VERSION_ANALYZED",
                summary=f"完成 v{version.version_no} 解析、OCR 与规则检查",
                detail={
                    "job_id": job.id,
                    "parse_mode": document.parse_mode,
                    "ocr_page_count": document.ocr_page_count,
                    "rule_set_version_id": rule_version.id,
                    "risk_score": analysis.risk_score,
                    "finding_count": len(analysis.findings),
                },
            )
            self.db.commit()
            return self._load_contract(contract.id)
        except HTTPException as exc:
            if is_latest_version and not path.exists():
                self._recover_failed_processing(
                    job=job,
                    contract=contract,
                    version=version,
                    error=str(exc.detail),
                )
            else:
                job.status = "FAILED"
                job.error = str(exc.detail)
                job.progress = 0
                job.completed_at = utc_now()
                if is_latest_version:
                    contract.processing_status = "FAILED"
                self.db.commit()
            raise
        except Exception as exc:  # pragma: no cover - defensive job boundary
            error = f"{type(exc).__name__}: {exc}"
            if is_latest_version and not path.exists():
                self._recover_failed_processing(
                    job=job,
                    contract=contract,
                    version=version,
                    error=error,
                )
            else:
                job.status = "FAILED"
                job.error = error
                job.progress = 0
                job.completed_at = utc_now()
                if is_latest_version:
                    contract.processing_status = "FAILED"
                self.db.commit()
            raise

    @staticmethod
    def _ensure_task_deadline(path: Path, deadline: float) -> None:
        if time.monotonic() > deadline:
            path.unlink(missing_ok=True)
            raise HTTPException(status_code=422, detail="任务处理超时")

    def _recover_failed_processing(
        self,
        *,
        job: ProcessingJob,
        contract: Contract,
        version: ContractVersion,
        error: str,
    ) -> None:
        previous = max(
            (
                item
                for item in contract.versions
                if item.version_no < version.version_no
            ),
            key=lambda item: item.version_no,
            default=None,
        )
        if previous is None:
            contract_id = contract.id
            version_no = version.version_no
            record_audit(
                self.db,
                actor_id=job.created_by,
                contract_id=None,
                action="CONTRACT_PROCESSING_FAILED",
                summary=f"合同 v{version_no} 解析失败，未完成上传已撤销",
                detail={
                    "contract_id": contract_id,
                    "version_no": version_no,
                    "job_id": job.id,
                    "error": error,
                },
            )
            self.db.delete(contract)
            self.db.commit()
            return

        previous_status = str(job.payload.get("previous_status") or "DRAFT")
        previous_processing_status = str(
            job.payload.get("previous_processing_status") or "COMPLETED"
        )
        previous_title = job.payload.get("previous_title")
        contract.latest_version_no = previous.version_no
        contract.page_count = previous.page_count
        contract.status = previous_status
        contract.processing_status = previous_processing_status
        if previous_title:
            contract.title = str(previous_title)[:240]
        record_audit(
            self.db,
            actor_id=job.created_by,
            contract_id=contract.id,
            action="VERSION_PROCESSING_FAILED",
            summary=f"修订版本 v{version.version_no} 解析失败，已回滚到 v{previous.version_no}",
            detail={
                "failed_version_no": version.version_no,
                "restored_version_no": previous.version_no,
                "job_id": job.id,
                "error": error,
            },
        )
        self.db.delete(job)
        self.db.delete(version)
        self.db.commit()

    def create_upload(
        self,
        *,
        actor: User,
        content: bytes,
        filename: str,
        mime_type: str | None,
        title: str,
        contract_type_hint: str = "auto",
    ) -> tuple[Contract, ProcessingJob]:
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
        display_title = title.strip() or Path(stored.original_filename).stem
        contract = Contract(
            id=contract_id,
            title=display_title[:240],
            contract_type=(
                contract_type_hint.upper()
                if contract_type_hint.upper() in {"NDA", "PROCUREMENT", "SERVICE"}
                else "PROCUREMENT"
            ),
            status="PROCESSING",
            processing_status="QUEUED",
            risk_level="CLEAR",
            owner_id=actor.id,
            latest_version_no=1,
            page_count=0,
        )
        version = ContractVersion(
            id=f"ver_{uuid.uuid4().hex[:12]}",
            contract_id=contract_id,
            version_no=1,
            filename=stored.original_filename,
            mime_type=stored.mime_type,
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            storage_path=str(stored.path),
            parse_mode="PENDING",
            page_count=0,
            full_text="",
            pages=[],
            clauses=[],
            extracted_fields=[],
            rule_results=[],
            parse_warnings=[],
            risk_score=0,
            created_by=actor.id,
        )
        contract.versions.append(version)
        job = ProcessingJob(
            id=f"job_{uuid.uuid4().hex[:12]}",
            contract_id=contract_id,
            version_id=version.id,
            kind="FULL_REVIEW",
            status="QUEUED",
            payload={
                "title": display_title,
                "contract_type_hint": contract_type_hint,
            },
            created_by=actor.id,
        )
        contract.processing_jobs.append(job)
        self.db.add(contract)
        self.db.flush()
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract_id,
            action="CONTRACT_UPLOADED",
            summary=f"上传合同《{display_title}》，已进入解析队列",
            detail={"version_no": 1, "job_id": job.id, "filename": stored.original_filename},
        )
        self.db.commit()
        return self._load_contract(contract_id), job

    def create_version_upload(
        self,
        *,
        contract_id: str,
        actor: User,
        content: bytes,
        filename: str,
        mime_type: str | None,
        title: str | None = None,
        contract_type_hint: str = "auto",
    ) -> tuple[Contract, ProcessingJob]:
        contract = self._load_contract(contract_id, for_update=True)
        self._ensure_version_upload_allowed(contract, actor)
        previous_status = contract.status
        previous_processing_status = contract.processing_status
        previous_title = contract.title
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
        version = ContractVersion(
            id=f"ver_{uuid.uuid4().hex[:12]}",
            contract_id=contract.id,
            version_no=next_version,
            filename=stored.original_filename,
            mime_type=stored.mime_type,
            size_bytes=stored.size_bytes,
            sha256=stored.sha256,
            storage_path=str(stored.path),
            parse_mode="PENDING",
            page_count=0,
            full_text="",
            pages=[],
            clauses=[],
            extracted_fields=[],
            rule_results=[],
            parse_warnings=[],
            risk_score=0,
            created_by=actor.id,
        )
        contract.versions.append(version)
        contract.latest_version_no = next_version
        contract.status = "PROCESSING"
        contract.processing_status = "QUEUED"
        if title:
            contract.title = re.sub(r"\s+", " ", title).strip()[:240]
        job = ProcessingJob(
            id=f"job_{uuid.uuid4().hex[:12]}",
            contract_id=contract.id,
            version_id=version.id,
            kind="FULL_REVIEW",
            status="QUEUED",
            payload={
                "title": title or contract.title,
                "contract_type_hint": contract_type_hint,
                "previous_status": previous_status,
                "previous_processing_status": previous_processing_status,
                "previous_title": previous_title,
            },
            created_by=actor.id,
        )
        contract.processing_jobs.append(job)
        record_audit(
            self.db,
            actor_id=actor.id,
            contract_id=contract.id,
            action="VERSION_UPLOADED",
            summary=f"上传修订版本 v{next_version}，已进入重新审阅队列",
            detail={"version_no": next_version, "job_id": job.id, "filename": stored.original_filename},
        )
        try:
            self.db.commit()
        except IntegrityError as exc:
            self.db.rollback()
            stored.path.unlink(missing_ok=True)
            raise HTTPException(
                status_code=409,
                detail="合同版本已被其他请求更新，请刷新后重试",
            ) from exc
        return self._load_contract(contract.id), job

    def _ensure_version_upload_allowed(self, contract: Contract, actor: User) -> None:
        if actor.role != "admin" and actor.id != contract.owner_id:
            raise HTTPException(status_code=403, detail="仅提交人或管理员可上传修订版本")
        if contract.status == "PENDING_REVIEW":
            raise HTTPException(
                status_code=409,
                detail="合同正在审批中，不能上传修订版本；请先完成审批或退回修订",
            )
        if contract.status == "PROCESSING" or contract.processing_status in {
            "QUEUED",
            "PARSING",
            "EXTRACTING",
            "OCR",
            "OCR_COMPLETE",
            "CHECKING",
        }:
            raise HTTPException(status_code=409, detail="合同已有处理中的版本，请等待处理完成")
        active_job = next(
            (
                item
                for item in contract.processing_jobs
                if item.status in {"QUEUED", "PARSING", "EXTRACTING", "OCR", "CHECKING"}
            ),
            None,
        )
        if active_job is not None:
            raise HTTPException(status_code=409, detail="合同已有未完成的解析任务，请稍后重试")

    def preflight_version_upload(self, contract_id: str, actor: User) -> None:
        contract = self._load_contract(contract_id)
        self._ensure_version_upload_allowed(contract, actor)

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
        rule_version = RuleSetService(self.db).published_version(analysis.contract_type)

        contract = Contract(
            id=contract_id,
            title=display_title[:240],
            contract_type=analysis.contract_type,
            counterparty=analysis.meta.get("counterparty"),
            amount=analysis.meta.get("amount"),
            currency=analysis.meta.get("currency"),
            status="DRAFT",
            processing_status="COMPLETED",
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
            rule_set_version_id=rule_version.id,
            parse_warnings=document.warnings or [],
            ocr_confidence=document.ocr_confidence,
            ocr_page_count=document.ocr_page_count,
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
        rule_version = RuleSetService(self.db).published_version(analysis.contract_type)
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
            rule_set_version_id=rule_version.id,
            parse_warnings=document.warnings or [],
            ocr_confidence=document.ocr_confidence,
            ocr_page_count=document.ocr_page_count,
            risk_score=analysis.risk_score,
            created_by=actor.id,
        )
        previous = max(
            (
                item
                for item in contract.versions
                if item.version_no < next_version and item.full_text
            ),
            key=lambda item: item.version_no,
            default=None,
        )
        self._persist_risks(version, analysis.findings, previous)
        contract.versions.append(version)
        contract.latest_version_no = next_version
        contract.page_count = document.page_count
        contract.contract_type = analysis.contract_type
        contract.counterparty = analysis.meta.get("counterparty")
        contract.amount = analysis.meta.get("amount")
        contract.currency = analysis.meta.get("currency")
        contract.risk_level = analysis.risk_level
        contract.status = "DRAFT"
        contract.processing_status = "COMPLETED"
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

    def submit_for_review(
        self,
        contract_id: str,
        actor: User,
        comment: str,
        assigned_legal_id: str | None = None,
        due_at=None,
    ) -> Contract:
        contract = self._load_contract(contract_id, for_update=True)
        ApprovalService(self.db).submit(
            contract=contract,
            actor=actor,
            comment=comment,
            assigned_legal_id=assigned_legal_id,
            due_at=due_at,
        )
        return self._load_contract(contract.id)

    def decide(
        self,
        contract_id: str,
        actor: User,
        decision: str,
        comment: str,
    ) -> Contract:
        contract = self._load_contract(contract_id, for_update=True)
        ApprovalService(self.db).decide(
            contract=contract,
            actor=actor,
            decision=decision,
            comment=comment,
        )
        return self._load_contract(contract.id)

    def assign(
        self,
        contract_id: str,
        actor: User,
        assigned_legal_id: str,
        due_at=None,
    ) -> Contract:
        contract = self._load_contract(contract_id, for_update=True)
        ApprovalService(self.db).assign(
            contract=contract,
            actor=actor,
            assigned_legal_id=assigned_legal_id,
            due_at=due_at,
        )
        return self._load_contract(contract.id)

    def remind(self, contract_id: str, actor: User, message: str) -> Contract:
        contract = self._load_contract(contract_id)
        ApprovalService(self.db).remind(contract=contract, actor=actor, message=message)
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
        contract = self._load_contract(contract_id, for_update=True)
        if contract.status in {"APPROVED", "REJECTED"}:
            raise HTTPException(
                status_code=409,
                detail="合同已形成最终审批结论，不能修改风险处置状态",
            )
        if contract.processing_status in {
            "QUEUED",
            "PARSING",
            "EXTRACTING",
            "OCR",
            "OCR_COMPLETE",
            "CHECKING",
        }:
            raise HTTPException(status_code=409, detail="合同仍在处理中，不能修改风险处置")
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
