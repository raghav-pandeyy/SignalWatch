from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.ensemble import IsolationForest

MIN_BASELINE_OBSERVATIONS = 7
MIN_ISOLATION_FOREST_OBSERVATIONS = 30


@dataclass
class BaselineStats:
    count: int
    established: bool
    mean: float
    std: float
    median: float
    q25: float
    q75: float
    iqr: float


@dataclass
class AnomalyResult:
    is_anomaly: bool
    metric_name: str
    observed_value: float
    expected_baseline: float
    deviation_score: float
    severity: str
    detection_method: str
    supporting_evidence: dict[str, Any]


def compute_baseline(history: list[float]) -> BaselineStats:
    """Compute interpretable baseline statistics from historical metric observations."""
    n = len(history)
    if n == 0:
        return BaselineStats(0, False, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    arr = np.asarray(history, dtype=float)
    q25, median, q75 = np.percentile(arr, [25, 50, 75])
    std = float(np.std(arr, ddof=1)) if n > 1 else 0.0
    return BaselineStats(
        count=n,
        established=n >= MIN_BASELINE_OBSERVATIONS,
        mean=round(float(np.mean(arr)), 4),
        std=round(std, 4),
        median=round(float(median), 4),
        q25=round(float(q25), 4),
        q75=round(float(q75), 4),
        iqr=round(float(q75 - q25), 4),
    )


def _severity_from_z(abs_z: float) -> str:
    if abs_z >= 4.5:
        return "CRITICAL"
    if abs_z >= 3.5:
        return "HIGH"
    if abs_z >= 2.5:
        return "MEDIUM"
    return "LOW"


def detect_univariate_anomaly(
    metric_name: str,
    observed_value: float,
    history: list[float],
    z_threshold: float = 3.0,
) -> AnomalyResult:
    """Detect univariate anomalies using Rolling Z-Score, IQR, and Percentage Deviation."""
    baseline = compute_baseline(history)
    if not baseline.established:
        return AnomalyResult(
            is_anomaly=False,
            metric_name=metric_name,
            observed_value=observed_value,
            expected_baseline=baseline.median,
            deviation_score=0.0,
            severity="LOW",
            detection_method="insufficient_baseline",
            supporting_evidence={
                "reason": f"Baseline requires {MIN_BASELINE_OBSERVATIONS} observations (have {baseline.count}).",
                "baseline_count": baseline.count,
            },
        )

    evidence = {
        "baseline_count": baseline.count,
        "mean": baseline.mean,
        "std": baseline.std,
        "median": baseline.median,
        "q25": baseline.q25,
        "q75": baseline.q75,
        "iqr": baseline.iqr,
    }

    # Case 1: Non-zero standard deviation -> Z-score + IQR check
    if baseline.std > 1e-9:
        z_score = (observed_value - baseline.mean) / baseline.std
        abs_z = abs(z_score)
        iqr_low = baseline.q25 - 1.5 * baseline.iqr
        iqr_high = baseline.q75 + 1.5 * baseline.iqr
        iqr_flag = baseline.iqr > 0 and (observed_value < iqr_low or observed_value > iqr_high)

        abs_diff = abs(observed_value - baseline.mean)
        pct_dev = (abs_diff / max(abs(baseline.mean), 1.0)) * 100.0
        is_null_metric = "null" in metric_name
        practically_significant = (abs_diff >= 2.0) if is_null_metric else (pct_dev >= 10.0)

        if (abs_z >= z_threshold and practically_significant) or abs_z >= 5.0:
            method = "z_score_and_iqr" if iqr_flag else "z_score"
            return AnomalyResult(
                is_anomaly=True,
                metric_name=metric_name,
                observed_value=round(observed_value, 4),
                expected_baseline=baseline.mean,
                deviation_score=round(abs_z, 3),
                severity=_severity_from_z(abs_z),
                detection_method=method,
                supporting_evidence={**evidence, "z_score": round(z_score, 3)},
            )
        return AnomalyResult(
            is_anomaly=False,
            metric_name=metric_name,
            observed_value=round(observed_value, 4),
            expected_baseline=baseline.mean,
            deviation_score=round(abs_z, 3),
            severity="LOW",
            detection_method="z_score",
            supporting_evidence={**evidence, "z_score": round(z_score, 3)},
        )

    # Case 2: Zero-variance baseline -> Percentage / absolute deviation fallback
    abs_diff = abs(observed_value - baseline.median)
    pct_dev = (abs_diff / max(abs(baseline.median), 1.0)) * 100.0
    is_null_metric = "null" in metric_name
    triggered = (abs_diff >= 5.0) if is_null_metric else (pct_dev >= 25.0)
    return AnomalyResult(
        is_anomaly=triggered,
        metric_name=metric_name,
        observed_value=round(observed_value, 4),
        expected_baseline=baseline.median,
        deviation_score=round(pct_dev, 2),
        severity="HIGH" if (triggered and pct_dev >= 50.0) else ("MEDIUM" if triggered else "LOW"),
        detection_method="percentage_deviation",
        supporting_evidence={**evidence, "pct_deviation": round(pct_dev, 2)},
    )


def detect_multivariate_isolation_forest(
    history_vectors: list[list[float]],
    current_vector: list[float],
    metric_label: str = "multivariate_profile",
) -> AnomalyResult:
    """Run Isolation Forest on multivariate observations when N >= 30."""
    if len(history_vectors) < MIN_ISOLATION_FOREST_OBSERVATIONS:
        return AnomalyResult(
            is_anomaly=False,
            metric_name=metric_label,
            observed_value=0.0,
            expected_baseline=0.0,
            deviation_score=0.0,
            severity="LOW",
            detection_method="insufficient_baseline_iforest",
            supporting_evidence={"baseline_count": len(history_vectors)},
        )

    X_train = np.asarray(history_vectors, dtype=float)
    X_curr = np.asarray([current_vector], dtype=float)
    model = IsolationForest(contamination=0.05, random_state=42)
    model.fit(X_train)
    pred = int(model.predict(X_curr)[0])  # -1 = anomaly, 1 = normal
    score = float(-model.score_samples(X_curr)[0])
    is_anom = pred == -1
    return AnomalyResult(
        is_anomaly=is_anom,
        metric_name=metric_label,
        observed_value=round(score, 4),
        expected_baseline=0.5,
        deviation_score=round(score, 4),
        severity="HIGH" if is_anom else "LOW",
        detection_method="isolation_forest",
        supporting_evidence={"baseline_count": len(history_vectors), "iforest_score": round(score, 4)},
    )
