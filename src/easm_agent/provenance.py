from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any, Literal

from easm_agent.assessment_codes import upgrade_criteria_codes
from easm_agent.azure import redact
from easm_agent.models import AssessmentProvenance


def digest(value: Any) -> str:
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def upgrade_criteria_snapshot(provenance: dict[str, Any]) -> str | None:
    """Translate only schema-defined code fields after checking the original snapshot hash."""
    snapshot = provenance["criteria_snapshot"]
    original_sha = provenance.get("criteria_sha256")
    if original_sha is not None and digest(snapshot) != original_sha:
        raise ValueError("criteria 기준 사본과 해시가 일치하지 않습니다.")
    snapshot = upgrade_criteria_codes(snapshot, legacy=True)
    provenance["criteria_snapshot"] = snapshot
    if original_sha is not None:
        provenance["criteria_sha256"] = digest(snapshot)
    return original_sha


def assessment_provenance(
    criteria: dict[str, Any], conventions: dict[str, Any],
    origin: Literal["evaluation", "saved_snapshot_reassessment"],
) -> AssessmentProvenance:
    snapshot = redact(criteria)
    convention_snapshot = redact(conventions)
    try:
        collector_version = version("easm-agent")
    except PackageNotFoundError:
        collector_version = "unavailable - package metadata not installed"
    package = Path(__file__).parent
    sources = {
        path.relative_to(package).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(package.rglob("*.py"))
    }
    return AssessmentProvenance(
        evaluated_at=datetime.now(UTC), origin=origin,
        criteria_snapshot=snapshot, criteria_sha256=digest(snapshot),
        conventions_snapshot=convention_snapshot, conventions_sha256=digest(convention_snapshot),
        collector_version=collector_version, collector_source_sha256=digest(sources),
    )
