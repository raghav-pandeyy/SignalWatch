from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.sources.models import SourceStatus, SourceType


class PostgresSourceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(min_length=1, max_length=120)
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)
    sslmode: Literal["disable", "prefer", "require", "verify-full"] = "prefer"


class PostgresConnectionTestRequest(BaseModel):
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(min_length=1, max_length=120)
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)
    sslmode: Literal["disable", "prefer", "require", "verify-full"] = "prefer"


class ConnectionTestResponse(BaseModel):
    ok: bool
    message: str
    latency_ms: float


class DataSourceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    status: SourceStatus | None = None


class DataSourceOut(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    source_type: SourceType
    connection_config: dict
    status: SourceStatus
    last_tested_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


class DiscoveredColumn(BaseModel):
    name: str
    data_type: str
    is_nullable: bool


class DiscoveredTable(BaseModel):
    schema_name: str
    table_name: str
    columns: list[DiscoveredColumn]
