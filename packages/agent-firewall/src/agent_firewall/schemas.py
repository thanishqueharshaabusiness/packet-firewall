"""Agent Firewall contract. Change only with explicit approval (see codeplan.md)."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, computed_field, model_validator


class ActionRiskLevel(str, Enum):
    READ_ONLY = "read_only"  # Local lookup with no network egress
    INTERNAL_WRITE = "internal_write"  # Draft or scratch state only
    EXTERNAL_ACTION = "external_action"  # Sends data out, changes production, moves money


class ToolCallRequest(BaseModel):
    """What the agent asks for. Extra keys are rejected, so it cannot declare its own risk."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    call_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolSpec(BaseModel):
    """Server-side facts about one tool, written by the developer. Defaults fail closed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    risk_level: ActionRiskLevel = ActionRiskLevel.EXTERNAL_ACTION
    output_is_untrusted: bool = True
    output_is_sensitive: bool = True


class ToolRegistry(BaseModel):
    """Built once at startup by the host application. Never exposed to the agent."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: str
    tools: tuple[ToolSpec, ...]

    @model_validator(mode="after")
    def _unique_names(self) -> ToolRegistry:
        if len({t.name for t in self.tools}) != len(self.tools):
            raise ValueError("tool names must be unique")
        return self

    def is_known(self, tool_name: str) -> bool:
        return any(t.name == tool_name for t in self.tools)

    def spec_for(self, tool_name: str) -> ToolSpec:
        """Exact-name lookup. Unknown tools get ToolSpec's fail-closed defaults."""
        return next((t for t in self.tools if t.name == tool_name), ToolSpec(name=tool_name))


class SessionTaintState(BaseModel):
    """The two sticky Rule of Two flags. The third, action risk, is looked up per call.

    There is no method that lowers a flag. The session store must replace state only
    with the result of merged_with(), never with a freshly built object.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    session_id: str
    has_untrusted_input: bool = False
    untrusted_sources: tuple[str, ...] = ()
    has_sensitive_data: bool = False
    sensitive_tags: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _evidence_implies_flag(self) -> SessionTaintState:
        if self.untrusted_sources and not self.has_untrusted_input:
            raise ValueError("untrusted_sources set but has_untrusted_input is False")
        if self.sensitive_tags and not self.has_sensitive_data:
            raise ValueError("sensitive_tags set but has_sensitive_data is False")
        return self

    def merged_with(self, other: SessionTaintState) -> SessionTaintState:
        """OR the flags together, so taint can only go up."""
        if other.session_id != self.session_id:
            raise ValueError("cannot merge taint from a different session")
        return SessionTaintState(
            session_id=self.session_id,
            has_untrusted_input=self.has_untrusted_input or other.has_untrusted_input,
            untrusted_sources=tuple(
                dict.fromkeys(self.untrusted_sources + other.untrusted_sources)
            ),
            has_sensitive_data=self.has_sensitive_data or other.has_sensitive_data,
            sensitive_tags=tuple(dict.fromkeys(self.sensitive_tags + other.sensitive_tags)),
        )


class InjectionScanResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    source_id: str
    text_snippet: str = Field(..., description="Attacker-controlled; escape before display")
    injection_probability: float = Field(..., ge=0.0, le=1.0)
    threshold: float = Field(..., ge=0.0, le=1.0)
    classifier_version: str
    matched_patterns: tuple[str, ...] = ()

    @computed_field
    @property
    def flagged_malicious(self) -> bool:
        return self.injection_probability >= self.threshold


class GuardOutcome(str, Enum):
    ALLOW = "allow"
    HOLD_FOR_APPROVAL = "hold_for_approval"
    BLOCK = "block"


class GuardTrigger(str, Enum):
    RULE_OF_TWO = "rule_of_two"
    CLASSIFIER = "classifier"
    UNKNOWN_TOOL = "unknown_tool"


class GuardDecision(BaseModel):
    """One audit-log entry. Written for every call, including allowed ones."""

    model_config = ConfigDict(frozen=True)

    decision_id: str
    timestamp: AwareDatetime
    call_id: str
    tool_name: str
    arguments_digest: str = Field(..., description="Keyed hash; raw arguments may hold PII")
    tool_known: bool
    risk_level: ActionRiskLevel = Field(..., description="Looked up in ToolRegistry")
    registry_version: str
    outcome: GuardOutcome
    triggers: tuple[GuardTrigger, ...] = ()
    reason: str
    taint_snapshot: SessionTaintState
    scan_result: InjectionScanResult | None = None

    @computed_field
    @property
    def allowed(self) -> bool:
        return self.outcome is GuardOutcome.ALLOW

    @model_validator(mode="after")
    def _security_invariants(self) -> GuardDecision:
        external = self.risk_level is ActionRiskLevel.EXTERNAL_ACTION
        if not self.tool_known and not external:
            raise ValueError("unknown tools must be recorded as external_action")
        taint = self.taint_snapshot
        rule_of_two = external and taint.has_untrusted_input and taint.has_sensitive_data
        if rule_of_two and self.allowed:
            raise ValueError("Rule of Two: this call can never be recorded as allowed")
        if rule_of_two != (GuardTrigger.RULE_OF_TWO in self.triggers):
            raise ValueError("rule_of_two trigger does not match the recorded facts")
        return self


class HumanApproval(BaseModel):
    """A person's answer to one held call. Valid once, for the exact same arguments."""

    model_config = ConfigDict(frozen=True)

    approval_id: str
    decision_id: str
    arguments_digest: str
    approver_id: str
    approved: bool
    timestamp: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def _expires_later(self) -> HumanApproval:
        if self.expires_at <= self.timestamp:
            raise ValueError("expires_at must be after timestamp")
        return self
