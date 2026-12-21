import itertools
from datetime import datetime

import pytest
from pydantic import ValidationError

from agent_firewall.schemas import (
    ActionRiskLevel,
    GuardDecision,
    HumanApproval,
    SessionTaintState,
    ToolCallRequest,
    ToolRegistry,
    ToolSpec,
)

REGISTRY = ToolRegistry(
    version="1",
    tools=(
        ToolSpec(
            name="lookup",
            risk_level="read_only",
            output_is_untrusted=False,
            output_is_sensitive=False,
        ),
    ),
)


def taint(untrusted, sensitive):
    return SessionTaintState(
        session_id="s", has_untrusted_input=untrusted, has_sensitive_data=sensitive
    )


def decision(now, untrusted, sensitive, risk, outcome, **kw):
    external = risk == "external_action"
    triggers = ("rule_of_two",) if untrusted and sensitive and external else ()
    base = {
        "decision_id": "d",
        "timestamp": now,
        "call_id": "c",
        "tool_name": "t",
        "arguments_digest": "h",
        "tool_known": True,
        "risk_level": risk,
        "registry_version": "1",
        "outcome": outcome,
        "triggers": triggers,
        "reason": "r",
        "taint_snapshot": taint(untrusted, sensitive),
    }
    return GuardDecision(**{**base, **kw})


def test_agent_cannot_declare_risk():
    with pytest.raises(ValidationError):
        ToolCallRequest(call_id="1", tool_name="x", risk_level="read_only")


def test_unknown_tools_fail_closed():
    for name in ("nope", "Lookup", "lookup "):
        assert REGISTRY.spec_for(name).risk_level is ActionRiskLevel.EXTERNAL_ACTION
    assert REGISTRY.spec_for("lookup").risk_level is ActionRiskLevel.READ_ONLY


def test_registry_and_taint_are_frozen():
    with pytest.raises(ValidationError):
        REGISTRY.tools = ()
    t = taint(True, True)
    with pytest.raises(ValidationError):
        t.has_untrusted_input = False


@pytest.mark.parametrize("flags", list(itertools.product([False, True], repeat=4)))
def test_taint_only_goes_up(flags):
    merged = taint(*flags[:2]).merged_with(taint(*flags[2:]))
    assert merged.has_untrusted_input == (flags[0] or flags[2])
    assert merged.has_sensitive_data == (flags[1] or flags[3])


def test_cannot_merge_other_session():
    other = SessionTaintState(session_id="other")
    with pytest.raises(ValueError):
        taint(False, False).merged_with(other)


@pytest.mark.parametrize("flags", list(itertools.product([False, True], repeat=3)))
def test_rule_of_two_cannot_be_logged_as_allowed(now, flags):
    untrusted, sensitive, external = flags
    risk = "external_action" if external else "read_only"
    if all(flags):
        with pytest.raises(ValidationError):
            decision(now, *flags[:2], risk, "allow")
        assert not decision(now, *flags[:2], risk, "hold_for_approval").allowed
    else:
        assert decision(now, untrusted, sensitive, risk, "allow").allowed


def test_unknown_tool_must_be_logged_external_and_timestamps_aware(now):
    with pytest.raises(ValidationError):
        decision(now, False, False, "read_only", "allow", tool_known=False)
    with pytest.raises(ValidationError):
        decision(now, False, False, "read_only", "allow", timestamp=datetime(2026, 12, 21))


def test_decision_roundtrip_and_approval_expiry(now):
    d = decision(now, True, True, "external_action", "block")
    assert GuardDecision.model_validate_json(d.model_dump_json()) == d
    with pytest.raises(ValidationError):
        HumanApproval(
            approval_id="a",
            decision_id="d",
            arguments_digest="h",
            approver_id="me",
            approved=True,
            timestamp=now,
            expires_at=now,
        )
