from app.modules.schema_drift.detector import diff_schemas


def test_schema_diff_detects_additions_removals_types_and_nullable():
    old = [
        {"name": "id", "data_type": "integer", "is_nullable": False},
        {"name": "amount", "data_type": "float", "is_nullable": True},
        {"name": "legacy", "data_type": "string", "is_nullable": True},
    ]
    new = [
        {"name": "id", "data_type": "integer", "is_nullable": True},
        {"name": "amount", "data_type": "string", "is_nullable": True},
        {"name": "currency", "data_type": "string", "is_nullable": False},
    ]

    diff, changed, breaking = diff_schemas(old, new)
    assert changed is True
    assert breaking is True
    assert diff["added_columns"] == [{"name": "currency", "data_type": "string"}]
    assert diff["removed_columns"] == [{"name": "legacy", "data_type": "string"}]
    assert diff["type_changes"] == [{"name": "amount", "old_type": "float", "new_type": "string"}]
    assert diff["nullable_changes"] == [
        {"name": "id", "old_nullable": False, "new_nullable": True}
    ]


def test_schema_diff_unchanged_and_non_breaking_addition():
    cols = [{"name": "id", "data_type": "integer", "is_nullable": False}]
    _, changed, breaking = diff_schemas(cols, cols)
    assert changed is False
    assert breaking is False

    cols_added = cols + [{"name": "note", "data_type": "string", "is_nullable": True}]
    _, changed2, breaking2 = diff_schemas(cols, cols_added)
    assert changed2 is True
    assert breaking2 is False
