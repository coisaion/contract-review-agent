from __future__ import annotations

import uuid
from types import SimpleNamespace

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.application.audit import record_audit
from app.constants import ROLE_ADMIN
from app.models import (
    Contract,
    ContractVersion,
    Rule,
    RuleSet,
    RuleSetVersion,
    RuleSimulationRun,
    User,
    utc_now,
)
from app.parsers.document_parser import parse_plain_text
from app.workflow.review_agent import ReviewAgent


RULE_SET_NAMES = {
    "NDA": "保密协议规则集",
    "PROCUREMENT": "采购合同规则集",
    "SERVICE": "服务合同规则集",
}


def rule_snapshot_from_rule(rule: Rule) -> dict:
    return {
        "id": rule.id,
        "code": rule.code,
        "contract_type": rule.contract_type,
        "name": rule.name,
        "category": rule.category,
        "severity": rule.severity,
        "description": rule.description,
        "suggestion": rule.suggestion,
        "approver_role": rule.approver_role,
        "active": rule.active,
        "config": rule.config,
        "sort_order": rule.sort_order,
    }


def snapshot_to_rule(snapshot: dict) -> SimpleNamespace:
    return SimpleNamespace(
        id=snapshot.get("id"),
        code=snapshot["code"],
        contract_type=snapshot.get("contract_type", ""),
        name=snapshot["name"],
        category=snapshot.get("category", "其他"),
        severity=snapshot.get("severity", "MEDIUM"),
        description=snapshot.get("description", ""),
        suggestion=snapshot.get("suggestion", ""),
        approver_role=snapshot.get("approver_role", "法务"),
        active=bool(snapshot.get("active", True)),
        config=snapshot.get("config", {}),
        sort_order=int(snapshot.get("sort_order", 0)),
    )


def seed_rule_sets(db: Session, *, admin_id: str | None = None) -> None:
    admin = db.get(User, admin_id or "user-admin")
    if admin is None:
        admin = db.scalar(
            select(User)
            .where(User.role == ROLE_ADMIN, User.is_active.is_(True))
            .order_by(User.created_at)
            .limit(1)
        )
    if admin is None:
        return
    existing_types = set(db.scalars(select(RuleSet.contract_type)))
    rules = list(db.scalars(select(Rule).order_by(Rule.sort_order)))
    for contract_type, name in RULE_SET_NAMES.items():
        if contract_type in existing_types:
            continue
        rule_set = RuleSet(
            id=f"rset_{contract_type.lower()}",
            contract_type=contract_type,
            name=name,
        )
        version = RuleSetVersion(
            id=f"rsetv_{contract_type.lower()}_v1",
            rule_set_id=rule_set.id,
            version_no=1,
            name="初始发布基线",
            status="PUBLISHED",
            rules=[
                rule_snapshot_from_rule(rule)
                for rule in rules
                if rule.contract_type == contract_type
            ],
            notes="从 V1 默认规则迁移",
            created_by=admin.id,
            published_at=utc_now(),
        )
        rule_set.published_version_id = version.id
        db.add(rule_set)
        db.add(version)
    db.commit()


class RuleSetService:
    ALLOWED_CHECKERS = {
        "contains_any",
        "contains_all_groups",
        "excludes_any",
        "payment_days",
        "liability_cap",
        "renewal_notice",
        "governing_law",
        "confidentiality_term",
    }

    def __init__(self, db: Session):
        self.db = db

    def list_rule_sets(self) -> list[dict]:
        rule_sets = list(
            self.db.scalars(
                select(RuleSet)
                .options(selectinload(RuleSet.versions))
                .order_by(RuleSet.contract_type)
            )
        )
        return [self._rule_set_dict(item) for item in rule_sets]

    def _get_set(self, contract_type: str) -> RuleSet:
        rule_set = self.db.scalar(
            select(RuleSet)
            .where(RuleSet.contract_type == contract_type.upper())
            .options(selectinload(RuleSet.versions))
        )
        if rule_set is None:
            raise HTTPException(status_code=404, detail="规则集不存在")
        return rule_set

    def _get_version(self, version_id: str) -> RuleSetVersion:
        version = self.db.get(RuleSetVersion, version_id)
        if version is None:
            raise HTTPException(status_code=404, detail="规则集版本不存在")
        return version

    def published_version(self, contract_type: str) -> RuleSetVersion:
        rule_set = self._get_set(contract_type)
        candidates = list(
            self.db.scalars(
                select(RuleSetVersion)
                .where(RuleSetVersion.rule_set_id == rule_set.id)
                .order_by(RuleSetVersion.version_no.desc())
            )
        )
        preferred = next(
            (item for item in candidates if item.id == rule_set.published_version_id),
            None,
        )
        ordered = ([preferred] if preferred else []) + [
            item for item in candidates if item is not preferred
        ]
        for version in ordered:
            if version.status not in {"PUBLISHED", "ARCHIVED"}:
                continue
            if self._snapshot_is_usable(contract_type, version.rules):
                return version
        raise HTTPException(status_code=500, detail="规则集没有可用的生产版本，已阻止合同审阅")

    def published_rules(self, contract_type: str) -> list[SimpleNamespace]:
        version = self.published_version(contract_type)
        return [
            snapshot_to_rule(item)
            for item in version.rules
            if item.get("contract_type") in {contract_type, None, ""}
            and item.get("active", True)
        ]

    def create_draft(
        self,
        *,
        contract_type: str,
        actor: User,
        name: str,
        notes: str,
        rules: list[dict] | None = None,
        base_version_id: str | None = None,
    ) -> dict:
        rule_set = self._get_set(contract_type)
        if base_version_id:
            base = self._get_version(base_version_id)
            if base.rule_set_id != rule_set.id:
                raise HTTPException(status_code=422, detail="基础版本不属于该规则集")
            snapshot = list(base.rules)
        else:
            snapshot = list(self.published_version(contract_type).rules)
        if rules is not None:
            snapshot = rules
        next_no = max((item.version_no for item in rule_set.versions), default=0) + 1
        version = RuleSetVersion(
            id=f"rsetv_{uuid.uuid4().hex[:12]}",
            rule_set_id=rule_set.id,
            version_no=next_no,
            name=name,
            status="DRAFT",
            rules=snapshot,
            notes=notes,
            created_by=actor.id,
        )
        self._validate_rule_snapshot(version, snapshot)
        self.db.add(version)
        record_audit(
            self.db,
            actor_id=actor.id,
            action="RULE_SET_DRAFT_CREATED",
            summary=f"创建规则集草稿「{name}」",
            detail={"contract_type": contract_type, "version_id": version.id},
        )
        self.db.commit()
        return self._version_dict(version)

    def update_draft(
        self,
        version_id: str,
        *,
        actor: User,
        changes: dict,
    ) -> dict:
        version = self._get_version(version_id)
        if version.status != "DRAFT":
            raise HTTPException(status_code=409, detail="只有草稿规则集可以修改")
        allowed = {"name", "notes", "rules"}
        for key, value in changes.items():
            if key not in allowed:
                continue
            if value is None:
                raise HTTPException(status_code=422, detail=f"{key} 不能为 null")
            if key == "rules":
                if not isinstance(value, list) or not value:
                    raise HTTPException(status_code=422, detail="规则列表不能为空")
                self._validate_rule_snapshot(version, value)
            setattr(version, key, value)
        record_audit(
            self.db,
            actor_id=actor.id,
            action="RULE_SET_DRAFT_UPDATED",
            summary=f"更新规则集草稿「{version.name}」",
            detail={"version_id": version.id, "changed": list(changes)},
        )
        self.db.commit()
        return self._version_dict(version)

    def simulate(
        self,
        version_id: str,
        *,
        actor: User,
        contract_ids: list[str] | None = None,
    ) -> dict:
        version = self._get_version(version_id)
        if version.status not in {"DRAFT", "TESTING"}:
            raise HTTPException(status_code=409, detail="只有草稿或测试版本可以模拟")
        rule_set = self.db.get(RuleSet, version.rule_set_id)
        current_version = self.published_version(rule_set.contract_type)
        statement = (
            select(Contract)
            .where(Contract.contract_type == rule_set.contract_type)
            .options(selectinload(Contract.versions))
            .order_by(Contract.updated_at.desc())
        )
        if contract_ids:
            statement = statement.where(Contract.id.in_(contract_ids))
        contracts = list(self.db.scalars(statement))
        agent = ReviewAgent()
        results: list[dict] = []
        added = removed = changed = 0
        for contract in contracts:
            if not contract.versions:
                continue
            latest = max(contract.versions, key=lambda item: item.version_no)
            if not latest.full_text:
                continue
            document = parse_plain_text(
                latest.full_text,
                f"{contract.id}-v{latest.version_no}.txt",
            )
            before = agent.analyze(
                document,
                [snapshot_to_rule(item) for item in current_version.rules],
                title=contract.title,
                contract_type_hint=contract.contract_type,
            )
            after = agent.analyze(
                document,
                [snapshot_to_rule(item) for item in version.rules],
                title=contract.title,
                contract_type_hint=contract.contract_type,
            )
            before_map = {item["rule_code"]: item for item in before.findings}
            after_map = {item["rule_code"]: item for item in after.findings}
            new_codes = sorted(set(after_map) - set(before_map))
            fixed_codes = sorted(set(before_map) - set(after_map))
            severity_changes = [
                {
                    "rule_code": code,
                    "from": before_map[code]["severity"],
                    "to": after_map[code]["severity"],
                }
                for code in sorted(set(before_map) & set(after_map))
                if before_map[code]["severity"] != after_map[code]["severity"]
            ]
            added += len(new_codes)
            removed += len(fixed_codes)
            changed += len(severity_changes)
            results.append(
                {
                    "contract_id": contract.id,
                    "title": contract.title,
                    "version_no": latest.version_no,
                    "before_codes": sorted(before_map),
                    "after_codes": sorted(after_map),
                    "new_findings": new_codes,
                    "resolved_findings": fixed_codes,
                    "severity_changes": severity_changes,
                }
            )
        if not results:
            raise HTTPException(
                status_code=409,
                detail="没有可模拟的历史合同，当前规则集不能发布",
            )
        run = RuleSimulationRun(
            id=f"rsim_{uuid.uuid4().hex[:12]}",
            rule_set_version_id=version.id,
            contract_type=rule_set.contract_type,
            status="COMPLETED",
            summary={
                "contracts_checked": len(results),
                "new_findings": added,
                "resolved_findings": removed,
                "severity_changes": changed,
            },
            results=results,
            created_by=actor.id,
        )
        version.status = "TESTING"
        self.db.add(run)
        record_audit(
            self.db,
            actor_id=actor.id,
            action="RULE_SET_SIMULATED",
            summary=f"模拟规则集「{version.name}」，检查 {len(results)} 份历史合同",
            detail={"version_id": version.id, "run_id": run.id, "summary": run.summary},
        )
        self.db.commit()
        return self._simulation_dict(run)

    def publish(
        self,
        version_id: str,
        *,
        actor: User,
        notes: str = "",
    ) -> dict:
        version = self._get_version(version_id)
        if version.status not in {"DRAFT", "TESTING"}:
            raise HTTPException(status_code=409, detail="当前规则集版本不可发布")
        simulation = self.db.scalar(
            select(RuleSimulationRun)
            .where(RuleSimulationRun.rule_set_version_id == version.id)
            .order_by(RuleSimulationRun.created_at.desc())
            .limit(1)
        )
        if simulation is None:
            raise HTTPException(status_code=409, detail="发布前必须完成历史合同模拟")
        if int(simulation.summary.get("contracts_checked", 0)) < 1:
            raise HTTPException(status_code=409, detail="模拟未覆盖任何历史合同，不能发布")
        self._validate_rule_snapshot(version, version.rules)
        rule_set = self.db.get(RuleSet, version.rule_set_id)
        previous_id = rule_set.published_version_id
        if previous_id:
            previous = self.db.get(RuleSetVersion, previous_id)
            if previous:
                previous.status = "ARCHIVED"
        version.status = "PUBLISHED"
        version.published_at = utc_now()
        if notes:
            version.notes = notes
        rule_set.published_version_id = version.id
        record_audit(
            self.db,
            actor_id=actor.id,
            action="RULE_SET_PUBLISHED",
            summary=f"发布规则集「{version.name}」v{version.version_no}",
            detail={
                "contract_type": rule_set.contract_type,
                "version_id": version.id,
                "simulation_id": simulation.id,
            },
        )
        self.db.commit()
        return self._version_dict(version)

    def _validate_rule_snapshot(self, version: RuleSetVersion, rules: list[dict]) -> None:
        if not isinstance(rules, list) or not rules:
            raise HTTPException(status_code=422, detail="规则集至少需要一条有效规则")
        rule_set = self.db.get(RuleSet, version.rule_set_id)
        codes: set[str] = set()
        active_count = 0
        for rule in rules:
            if not isinstance(rule, dict):
                raise HTTPException(status_code=422, detail="每条规则必须是对象")
            for field in ("code", "name", "severity", "config"):
                if field not in rule:
                    raise HTTPException(status_code=422, detail=f"规则缺少字段：{field}")
            if rule["code"] in codes:
                raise HTTPException(status_code=422, detail=f"规则编码重复：{rule['code']}")
            codes.add(rule["code"])
            if rule["severity"] not in {"HIGH", "MEDIUM", "LOW"}:
                raise HTTPException(status_code=422, detail="规则严重级别无效")
            if not isinstance(rule["config"], dict):
                raise HTTPException(status_code=422, detail="规则 config 必须是对象")
            active_value = rule.get("active", True)
            if not isinstance(active_value, bool):
                raise HTTPException(status_code=422, detail="规则 active 必须是布尔值")
            checker = rule["config"].get("checker")
            if checker not in self.ALLOWED_CHECKERS:
                raise HTTPException(status_code=422, detail=f"未知规则检查器：{checker}")
            rule["contract_type"] = rule_set.contract_type
            rule["active"] = active_value
            rule.setdefault("sort_order", 0)
            if active_value:
                active_count += 1
        if active_count < 1:
            raise HTTPException(status_code=422, detail="规则集至少需要一条启用规则")

    def _snapshot_is_usable(self, contract_type: str, rules: list[dict]) -> bool:
        if not isinstance(rules, list) or not rules:
            return False
        codes: set[str] = set()
        active_count = 0
        for rule in rules:
            if not isinstance(rule, dict):
                return False
            if not all(key in rule for key in ("code", "name", "severity", "config")):
                return False
            if rule["code"] in codes or rule["severity"] not in {"HIGH", "MEDIUM", "LOW"}:
                return False
            if rule.get("contract_type") not in {None, "", contract_type}:
                return False
            if not isinstance(rule["config"], dict):
                return False
            if rule["config"].get("checker") not in self.ALLOWED_CHECKERS:
                return False
            active_value = rule.get("active", True)
            if not isinstance(active_value, bool):
                return False
            if active_value:
                active_count += 1
            codes.add(rule["code"])
        return active_count >= 1

    def _rule_set_dict(self, rule_set: RuleSet) -> dict:
        return {
            "id": rule_set.id,
            "contract_type": rule_set.contract_type,
            "name": rule_set.name,
            "published_version_id": rule_set.published_version_id,
            "versions": [self._version_dict(item, include_rules=False) for item in rule_set.versions],
        }

    def _version_dict(self, version: RuleSetVersion, *, include_rules: bool = True) -> dict:
        payload = {
            "id": version.id,
            "rule_set_id": version.rule_set_id,
            "version_no": version.version_no,
            "name": version.name,
            "status": version.status,
            "notes": version.notes,
            "created_by": version.created_by,
            "created_at": version.created_at.isoformat(),
            "published_at": version.published_at.isoformat() if version.published_at else None,
            "rule_count": len(version.rules),
        }
        if include_rules:
            payload["rules"] = version.rules
        return payload

    def _simulation_dict(self, run: RuleSimulationRun) -> dict:
        return {
            "id": run.id,
            "rule_set_version_id": run.rule_set_version_id,
            "contract_type": run.contract_type,
            "status": run.status,
            "summary": run.summary,
            "results": run.results,
            "created_by": run.created_by,
            "created_at": run.created_at.isoformat(),
        }
