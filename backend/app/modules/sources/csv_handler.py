import csv
import io
from datetime import datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings

_NULL_TOKENS = {"", "null", "none", "na", "n/a", "nan"}
_BOOL_TOKENS = {"true", "false", "yes", "no", "0", "1"}


def _infer_scalar_type(value: str) -> str:
    v = value.strip()
    if v.lower() in _NULL_TOKENS:
        return "null"
    if v.lower() in _BOOL_TOKENS:
        # Check integer before boolean for 0/1 unless mixed with true/false
        if v in {"0", "1"}:
            return "integer"
        return "boolean"
    try:
        int(v)
        return "integer"
    except ValueError:
        pass
    try:
        float(v)
        return "float"
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y/%m/%d"):
        try:
            datetime.strptime(v[:19], fmt)
            return "datetime"
        except ValueError:
            continue
    return "string"


def _merge_column_types(observed: set[str]) -> str:
    non_null = observed - {"null"}
    if not non_null:
        return "string"
    if non_null == {"integer"}:
        return "integer"
    if non_null.issubset({"integer", "float"}):
        return "float"
    if non_null == {"boolean"}:
        return "boolean"
    if non_null == {"datetime"}:
        return "datetime"
    return "string"


async def validate_and_parse_csv(file: UploadFile) -> tuple[bytes, list[dict[str, Any]], int]:
    """Validate uploaded CSV file, parse headers & sample rows, and infer column schema."""
    settings = get_settings()
    filename = (file.filename or "").strip()
    if not filename.lower().endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv files are supported.",
        )

    raw_bytes = await file.read(settings.MAX_CSV_UPLOAD_BYTES + 1)
    if len(raw_bytes) == 0:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded CSV file is empty.")
    if len(raw_bytes) > settings.MAX_CSV_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"CSV file exceeds maximum allowed size of {settings.MAX_CSV_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )
    if b"\x00" in raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid binary content in CSV file.",
        )

    try:
        text_content = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV file must be valid UTF-8 text.",
        ) from exc

    reader = csv.reader(io.StringIO(text_content))
    try:
        headers = next(reader)
    except StopIteration as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="CSV file has no header row.") from exc

    cleaned_headers = [h.strip() for h in headers]
    if not cleaned_headers or any(h == "" for h in cleaned_headers):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV header contains empty column names.",
        )
    if len(set(cleaned_headers)) != len(cleaned_headers):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV header contains duplicate column names.",
        )

    col_types: list[set[str]] = [set() for _ in cleaned_headers]
    col_nullable: list[bool] = [False for _ in cleaned_headers]
    row_count = 0

    for row in reader:
        row_count += 1
        if row_count <= 1000:
            for idx, col_name in enumerate(cleaned_headers):
                val = row[idx] if idx < len(row) else ""
                inferred = _infer_scalar_type(val)
                if inferred == "null":
                    col_nullable[idx] = True
                col_types[idx].add(inferred)

    columns_schema = [
        {
            "name": col_name,
            "data_type": _merge_column_types(col_types[idx]),
            "is_nullable": col_nullable[idx],
        }
        for idx, col_name in enumerate(cleaned_headers)
    ]
    return raw_bytes, columns_schema, row_count


def save_csv_bytes(org_id: UUID, source_id: UUID, raw_bytes: bytes) -> str:
    """Persist validated CSV bytes under a UUID-named path inside UPLOAD_DIR."""
    base_dir = Path(get_settings().UPLOAD_DIR).resolve()
    target_dir = (base_dir / str(org_id) / str(source_id)).resolve()
    if not str(target_dir).startswith(str(base_dir)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid storage path.")
    target_dir.mkdir(parents=True, exist_ok=True)
    file_path = target_dir / f"{uuid4()}.csv"
    file_path.write_bytes(raw_bytes)
    return str(file_path)
