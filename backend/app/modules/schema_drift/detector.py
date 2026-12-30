from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.datasets.models import MonitoredDataset, SchemaVersion


def diff_schemas(
    old_columns: list[dict[str, Any]],
    new_columns: list[dict[str, Any]],
) -> tuple[dict[str, Any], bool, bool]:
    """Compare old vs new column snapshots.

    Returns (diff_dict, has_changes, has_breaking_change).
    """
    old_map = {c["name"]: c for c in old_columns}
    new_map = {c["name"]: c for c in new_columns}

    added = [
        {"name": name, "data_type": new_map[name].get("data_type", "unknown")}
        for name in sorted(set(new_map) - set(old_map))
    ]
    removed = [
        {"name": name, "data_type": old_map[name].get("data_type", "unknown")}
        for name in sorted(set(old_map) - set(new_map))
    ]

    type_changes: list[dict[str, Any]] = []
    nullable_changes: list[dict[str, Any]] = []
    for name in sorted(set(old_map) & set(new_map)):
        old_type = str(old_map[name].get("data_type", ""))
        new_type = str(new_map[name].get("data_type", ""))
        if old_type != new_type:
            type_changes.append({"name": name, "old_type": old_type, "new_type": new_type})

        old_null = old_map[name].get("is_nullable")
        new_null = new_map[name].get("is_nullable")
        if old_null is not None and new_null is not None and old_null != new_null:
            nullable_changes.append(
                {"name": name, "old_nullable": bool(old_null), "new_nullable": bool(new_null)}
            )

    has_changes = bool(added or removed or type_changes or nullable_changes)
    has_breaking = bool(removed or type_changes)
    diff = {
        "added_columns": added,
        "removed_columns": removed,
        "type_changes": type_changes,
        "nullable_changes": nullable_changes,
    }
    return diff, has_changes, has_breaking


def detect_and_persist_schema_drift(
    db: Session,
    org_id: UUID,
    dataset: MonitoredDataset,
    observed_columns: list[dict[str, Any]],
) -> tuple[SchemaVersion | None, bool]:
    """Compare observed columns against latest SchemaVersion and persist if changed."""
    latest = db.scalar(
        select(SchemaVersion)
        .where(
            SchemaVersion.dataset_id == dataset.id,
            SchemaVersion.organization_id == org_id,
        )
        .order_by(SchemaVersion.version_number.desc())
    )

    if not latest:
        sv = SchemaVersion(
            organization_id=org_id,
            dataset_id=dataset.id,
            version_number=1,
            columns_snapshot=observed_columns,
            diff_from_previous=None,
            has_breaking_change=False,
        )
        db.add(sv)
        db.commit()
        db.refresh(sv)
        return sv, False

    diff, changed, breaking = diff_schemas(latest.columns_snapshot, observed_columns)
    if not changed:
        return latest, False

    sv = SchemaVersion(
        organization_id=org_id,
        dataset_id=dataset.id,
        version_number=latest.version_number + 1,
        columns_snapshot=observed_columns,
        diff_from_previous=diff,
        has_breaking_change=breaking,
    )
    db.add(sv)
    db.commit()
    db.refresh(sv)
    return sv, True
