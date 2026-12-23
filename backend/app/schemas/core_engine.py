from datetime import datetime
from typing import Any
from pydantic import BaseModel, Field


class PolicyCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    agent_name: str = Field(default="*", max_length=128)
    tool_name: str = Field(default="*", max_length=128)
    action: str = Field(pattern="^(allow|block|approve)$")
    risk_level: str = Field(pattern="^(low|medium|high)$", default="medium")
    is_active: bool = True


class PolicyResponse(BaseModel):
    id: str
    workspace_id: str
    name: str
    agent_name: str
    tool_name: str
    action: str
    risk_level: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ApprovalDecisionRequest(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    decision_note: str | None = None
    edited_payload: dict[str, Any] | None = None


class ApprovalResponse(BaseModel):
    id: str
    agent_name: str
    tool_name: str
    action_type: str
    channel: str
    recipient: str | None
    risk_level: str
    status: str
    payload: dict[str, Any]
    content_hash: str
    scheduled_for: datetime | None
    decided_by: str | None
    decided_at: datetime | None
    decision_note: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class AuditEventResponse(BaseModel):
    id: str
    actor_type: str
    actor_id: str
    event_type: str
    resource_type: str
    resource_id: str | None
    details: dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class KillSwitchRequest(BaseModel):
    active: bool


class AgentRegistryResponse(BaseModel):
    id: str
    agent_name: str
    product_key: str
    motive: str
    allowed_tools: list[str]
    is_enabled: bool

    model_config = {"from_attributes": True}


class UsageSummaryResponse(BaseModel):
    total_calls: int
    total_tokens: int
    total_cost_usd: float
    simulated_calls: int
    records: list[dict[str, Any]]


class MemoryCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    category: str = Field(default="general", max_length=64)
    content: str = Field(min_length=2, max_length=5000)


class MemoryUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    category: str | None = Field(default=None, max_length=64)
    content: str | None = Field(default=None, min_length=2, max_length=5000)


class MemoryResponse(BaseModel):
    id: str
    title: str
    category: str
    content: str
    source: str
    created_at: datetime
    updated_at: datetime
    similarity: float | None = None

    model_config = {"from_attributes": True}


class PlanGoalRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = ""
    target_metric: str = "qualified_leads"
    target_value: int = Field(ge=1, default=50)
    deadline_days: int = Field(ge=1, le=365, default=30)


class PlannedTaskSchema(BaseModel):
    temp_id: str
    title: str
    agent_name: str
    input_payload: dict[str, Any]
    depends_on: list[str]
    expected_output: str
    risk_level: str


class PlanGoalResponse(BaseModel):
    goal: dict[str, Any]
    tasks: list[PlannedTaskSchema]


class SaveGoalPlanRequest(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = ""
    target_metric: str = "qualified_leads"
    target_value: int = Field(ge=1, default=50)
    deadline_days: int = Field(ge=1, le=365, default=30)
    tasks: list[PlannedTaskSchema]
    accept_plan: bool = False
