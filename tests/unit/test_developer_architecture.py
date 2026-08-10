from uv_fleet.services.developer import architecture_report


def test_architecture_report_describes_current_and_removed_paths() -> None:
    report = architecture_report()
    assert "CapabilityExecutor" in report
    assert "LocalStateReadView" in report
    assert "tests/legacy-test.sh" in report
    assert "useOverviewData.ts" in report
    assert "LARGEST APPLICATION SOURCES" in report
