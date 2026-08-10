#!/usr/bin/env python3
from __future__ import annotations

import json
from enum import StrEnum
from pathlib import Path

from uv_fleet.core import vocabulary as state_enums
from uv_fleet.core.models import explanation as explanation_enums
from uv_fleet.core.capabilities import capability_policies, fleet_supported_actions
from uv_fleet.core.vocabulary import FleetVerdict, OperationAction, ReadinessState, Verdict
from uv_fleet.core.models.explanation import ReasonCode, reason_semantics
from uv_fleet.core.policy import OPERATION_SCHEMA_VERSION

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "src" / "uv_fleet" / "engine" / "generated" / "state-vocabulary.json"


def enum_catalog(module: object) -> dict[str, dict[str, str]]:
    catalog: dict[str, dict[str, str]] = {}
    for name, value in vars(module).items():
        if isinstance(value, type) and issubclass(value, StrEnum) and value is not StrEnum:
            catalog[name] = {member.name: str(member.value) for member in value}
    return catalog


def payload() -> dict[str, object]:
    enums = enum_catalog(state_enums)
    enums.update(enum_catalog(explanation_enums))
    return {
        "operation_schema_version": OPERATION_SCHEMA_VERSION,
        "enums": dict(sorted(enums.items())),
        "semantics": {
            "verdict": {
                verdict.value: {
                    "needs_attention": verdict.needs_attention,
                    "successful": verdict.successful,
                }
                for verdict in Verdict
            },
            "readiness": {
                state.value: {
                    "can_update": state.can_update,
                    "needs_attention": state.needs_attention,
                }
                for state in ReadinessState
            },
            "fleet_verdict": {
                verdict.value: {
                    "needs_attention": verdict.needs_attention,
                    "successful": verdict.successful,
                }
                for verdict in FleetVerdict
            },
            "operation_action": {
                action.value: {
                    "fleet_supported": action in fleet_supported_actions(),
                    "capabilities": [
                        policy.descriptor.model_dump(mode="json")
                        for policy in capability_policies()
                        if policy.descriptor.action is action
                    ],
                }
                for action in OperationAction
            },
            "reason_code": {
                reason.value: {
                    "phase": reason_semantics(reason).phase.value,
                    "risk": reason_semantics(reason).risk.value,
                    "can_auto_fix": reason_semantics(reason).auto_fix_action is not None,
                    "auto_fix_action": (
                        reason_semantics(reason).auto_fix_action.value
                        if reason_semantics(reason).auto_fix_action is not None
                        else None
                    ),
                }
                for reason in ReasonCode
            },
        },
    }


def render() -> str:
    return json.dumps(payload(), indent=2, sort_keys=True) + "\n"


def main() -> int:
    OUTPUT.write_text(render(), encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
