from pydantic import BaseModel


class DashboardSummaryOut(BaseModel):
    total_datasets: int
    healthy_datasets: int
    warning_datasets: int
    critical_datasets: int
    open_incidents: int
    critical_incidents: int
    total_sources: int
    active_sources: int
    overall_quality_score: float
    recent_job_count: int
    recent_anomaly_count: int


class CheckTrendPoint(BaseModel):
    date: str
    passed: int
    failed: int


class SeverityCountPoint(BaseModel):
    severity: str
    count: int


class DashboardTrendsOut(BaseModel):
    check_history: list[CheckTrendPoint]
    incident_severity_distribution: list[SeverityCountPoint]
