from __future__ import annotations

from collections import defaultdict

from uv_fleet.core.errors import SecurityRunNotFound
from uv_fleet.core.vocabulary import FleetScope, OperationAction, ResultFreshness, UvRecipeId
from uv_fleet.core.models.security import FleetSbomBundle, FleetSbomDocument, FleetSecurityFinding, FleetSecuritySummary
from uv_fleet.core.models.target import UvRecipeTarget
from uv_fleet.runtime.state import LocalState
from uv_fleet.services.repositories import RepositoryService


class SecurityService:
    """Aggregate UV audit/SBOM facts without persisting a second security database."""

    def __init__(self, repositories: RepositoryService, state: LocalState) -> None:
        self._repositories = repositories
        self._state = state

    def summary(self) -> FleetSecuritySummary:
        state = self._state.read_view()
        included = [entry for entry in self._repositories.list(state) if entry.scope is FleetScope.INCLUDED]
        target = UvRecipeTarget(recipe=UvRecipeId.AUDIT)
        audited = clean = stale = 0
        affected_ids: set[str] = set()
        grouped: dict[tuple[str, str | None], dict[str, object]] = defaultdict(lambda: {
            "aliases": set(), "fixed": set(), "summary": None, "repositories": {}
        })
        for entry in included:
            current = state.journal.current(entry.repository.path, OperationAction.RECIPE, target)
            if current is None:
                continue
            if current.freshness is ResultFreshness.STALE:
                stale += 1
                continue
            audited += 1
            recipe = current.report.recipe
            findings = recipe.findings if recipe is not None else []
            if not findings:
                clean += 1
                continue
            affected_ids.add(entry.repository.repository_id)
            for finding in findings:
                key = (finding.advisory_id, finding.package)
                row = grouped[key]
                row["aliases"].update(finding.aliases)  # type: ignore[union-attr]
                row["fixed"].update(finding.fixed_versions)  # type: ignore[union-attr]
                row["summary"] = row["summary"] or finding.summary
                row["repositories"][entry.repository.repository_id] = entry.repository  # type: ignore[index]
        findings = [
            FleetSecurityFinding(
                advisory_id=advisory,
                package=package,
                aliases=sorted(row["aliases"]),  # type: ignore[arg-type]
                fixed_versions=sorted(row["fixed"]),  # type: ignore[arg-type]
                summary=row["summary"] if isinstance(row["summary"], str) else None,
                repositories=sorted(row["repositories"].values(), key=lambda item: item.name.casefold()),  # type: ignore[union-attr]
            )
            for (advisory, package), row in grouped.items()
        ]
        findings.sort(key=lambda item: (item.advisory_id, item.package or ""))
        latest = state.journal.latest_run_detail(OperationAction.RECIPE, target)
        return FleetSecuritySummary(
            durable_revision=state.durable_revision,
            journal_revision=state.journal.revision,
            repositories=len(included),
            audited=audited,
            clean=clean,
            affected_repositories=len(affected_ids),
            stale=stale,
            findings=findings,
            latest_audit_run_id=latest.run.fleet_run_id if latest else None,
        )

    def sbom_bundle(self, fleet_run_id: str) -> FleetSbomBundle:
        state = self._state.read_view()
        detail = state.journal.run_detail(fleet_run_id)
        target = UvRecipeTarget(recipe=UvRecipeId.SBOM)
        if detail is None or detail.run.action is not OperationAction.RECIPE or detail.run.target != target:
            raise SecurityRunNotFound(f"Unknown SBOM fleet run: {fleet_run_id}")
        documents: list[FleetSbomDocument] = []
        for report in detail.operations:
            recipe = report.recipe
            if recipe is None or not isinstance(recipe.structured_output, dict):
                continue
            documents.append(
                FleetSbomDocument(
                    repository=report.repository,
                    operation_id=report.provenance.operation_id,
                    component_count=recipe.sbom_component_count or 0,
                    document=recipe.structured_output,
                )
            )
        return FleetSbomBundle(
            fleet_run_id=fleet_run_id,
            journal_revision=state.journal.revision,
            documents=documents,
        )
