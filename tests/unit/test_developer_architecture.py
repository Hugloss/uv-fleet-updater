from uv_fleet.services.developer import architecture_report


def test_architecture_report_describes_current_owners() -> None:
    report = architecture_report()
    assert "CapabilityExecutor" in report
    assert "LocalStateReadView" in report
    assert "CURRENT OWNERS" in report
    assert "durable coordination: LocalDatabase + Journal" in report
    assert "LARGEST APPLICATION SOURCES" in report


def test_architecture_rule_registry_explains_safety_reason() -> None:
    from uv_fleet.services.architecture_rules import architecture_rule_report, architecture_rules_report

    listing = architecture_rules_report()
    assert "EXEC-001" in listing
    assert "CAP-001" in listing

    explanation = architecture_rule_report("EXEC-001")
    assert "adapter may return after its lease is lost" in explanation
    assert "ExecutionCommitBoundary" in explanation


def test_architecture_rule_registry_rejects_unknown_rule() -> None:
    import pytest

    from uv_fleet.core.errors import InvalidRequest
    from uv_fleet.services.architecture_rules import architecture_rule

    with pytest.raises(InvalidRequest, match="Unknown architecture rule"):
        architecture_rule("missing-999")
