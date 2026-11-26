from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class SubmitRequest(BaseModel):
    comment: str = Field(default="提交法务审阅", min_length=2, max_length=1000)
    assigned_legal_id: str | None = None
    due_at: datetime | None = None

    @field_validator("comment")
    @classmethod
    def validate_comment(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("提交审批意见不能为空白")
        return value


class ApprovalCreate(BaseModel):
    decision: Literal["APPROVED", "REJECTED", "RETURNED"]
    comment: str = Field(min_length=2, max_length=2000)

    @field_validator("comment")
    @classmethod
    def validate_comment(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("审批意见不能为空白")
        return value


class RiskUpdate(BaseModel):
    status: Literal["OPEN", "ACCEPTED", "MITIGATED", "DISMISSED"]
    note: str = Field(default="", max_length=2000)

    @field_validator("note")
    @classmethod
    def trim_note(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def require_disposition_reason(self):
        if self.status != "OPEN" and len(self.note) < 2:
            raise ValueError("风险处置说明不能为空白")
        return self


class AssignmentUpdate(BaseModel):
    assigned_legal_id: str
    due_at: datetime | None = None


class ReminderCreate(BaseModel):
    message: str = Field(default="请尽快处理当前合同审批。", max_length=500)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=180)
    password: str = Field(min_length=1, max_length=200)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class RuleSetDraftCreate(BaseModel):
    base_version_id: str | None = None
    name: str = Field(min_length=2, max_length=180)
    notes: str = Field(default="", max_length=2000)
    rules: list[dict] | None = None


class RuleSetPublishRequest(BaseModel):
    notes: str = Field(default="", max_length=2000)


class RuleSetSimulationRequest(BaseModel):
    contract_ids: list[str] = Field(default_factory=list, max_length=200)


class RuleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    severity: Literal["HIGH", "MEDIUM", "LOW"] | None = None
    description: str | None = Field(default=None, min_length=2, max_length=4000)
    suggestion: str | None = Field(default=None, min_length=2, max_length=4000)
    approver_role: str | None = Field(default=None, min_length=1, max_length=32)
    active: bool | None = None
    config: dict | None = None
    sort_order: int | None = Field(default=None, ge=0, le=999)


class EvaluationRequest(BaseModel):
    dataset: str = Field(default="baseline.json", max_length=120)

    @field_validator("dataset")
    @classmethod
    def safe_dataset_name(cls, value: str) -> str:
        if "/" in value or "\\" in value or ".." in value:
            raise ValueError("dataset must be a file name inside the evaluation directory")
        return value
