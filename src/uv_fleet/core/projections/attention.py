from __future__ import annotations

from uv_fleet.core.vocabulary import FleetScope, RiskLevel
from uv_fleet.core.models.attention import AttentionGroup, AttentionRepository, FleetAttention
from uv_fleet.core.models.explanation import ReasonCode, reason_semantics
from uv_fleet.core.models.fleet import FleetRepository


def build_fleet_attention(repositories: list[FleetRepository]) -> FleetAttention:
    """Group current unresolved repository guidance; resolved issues disappear automatically."""
    groups: dict[ReasonCode, list[AttentionRepository]] = {}
    included = [repo for repo in repositories if repo.scope is FleetScope.INCLUDED]
    healthy = 0
    healthy_codes = {ReasonCode.READY, ReasonCode.DEPENDENCIES_UPDATED, ReasonCode.NO_UPDATES, ReasonCode.REVIEW_PREPARED}
    for repo in included:
        explanation = repo.guidance
        if explanation.reason_code in healthy_codes:
            healthy += 1
            continue
        item = AttentionRepository(
            repository=repo.repository,
            reason_code=explanation.reason_code,
            phase=explanation.phase,
            risk=explanation.risk,
            can_auto_fix=explanation.can_auto_fix,
            auto_fix_action=explanation.auto_fix_action,
        )
        groups.setdefault(explanation.reason_code, []).append(item)
    risk_order = {RiskLevel.HIGH: 0, RiskLevel.MEDIUM: 1, RiskLevel.LOW: 2, RiskLevel.NONE: 3}
    projected: list[AttentionGroup] = []
    for reason_code, items in groups.items():
        semantics = reason_semantics(reason_code)
        all_fixable = all(item.can_auto_fix for item in items)
        projected.append(
            AttentionGroup(
                reason_code=reason_code,
                phase=semantics.phase,
                risk=semantics.risk,
                repositories=sorted(items, key=lambda item: item.repository.name.lower()),
                can_auto_fix=all_fixable and semantics.auto_fix_action is not None,
                auto_fix_action=semantics.auto_fix_action if all_fixable else None,
            )
        )
    projected.sort(key=lambda group: (risk_order[group.risk], group.reason_code.value))
    return FleetAttention(healthy=healthy, action_required=sum(len(g.repositories) for g in projected), groups=projected)
