from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class SubmitRequest(BaseModel):
    comment: str = Field(default="提交法务审阅", max_length=1000)


class ApprovalCreate(BaseModel):
    decision: Literal["APPROVED", "REJECTED", "RETURNED"]
    comment: str = Field(min_length=2, max_length=2000)


class RiskUpdate(BaseModel):
    status: Literal["OPEN", "ACCEPTED", "MITIGATED", "DISMISSED"]
    note: str = Field(default="", max_length=2000)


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
