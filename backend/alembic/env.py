from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.core.db import Base
from app.modules.ai_investigation.models import IncidentInvestigation  # noqa: F401
from app.modules.anomalies.models import AnomalyDetection, MetricObservation  # noqa: F401
from app.modules.auth.models import Organization, OrganizationMembership, RefreshToken, User  # noqa: F401
from app.modules.datasets.models import MonitoredDataset, SchemaVersion  # noqa: F401
from app.modules.incidents.models import (  # noqa: F401
    Incident,
    IncidentAssignment,
    IncidentComment,
)
from app.modules.notifications.models import Notification  # noqa: F401
from app.modules.profiling.models import ColumnProfile, ProfilingRun  # noqa: F401
from app.modules.rules.models import QualityCheckRun, QualityRule  # noqa: F401
from app.modules.sources.models import DataSource  # noqa: F401
from app.workers.models import ScheduledJob  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_url() -> str:
    return get_settings().DATABASE_URL


def run_migrations_offline() -> None:
    url = get_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_url()
    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
