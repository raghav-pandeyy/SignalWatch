import random

from app.modules.anomalies.detector import (
    detect_multivariate_isolation_forest,
    detect_univariate_anomaly,
)


def test_insufficient_baseline_does_not_flag_anomaly():
    history = [1000.0, 1020.0, 990.0, 1010.0]  # < 7 observations
    res = detect_univariate_anomaly("row_count", 100.0, history)
    assert res.is_anomaly is False
    assert res.detection_method == "insufficient_baseline"


def test_synthetic_anomaly_evaluation_precision_recall_fpr():
    """Evaluate detector on synthetic normal + injected anomaly scenarios."""
    rng = random.Random(42)
    base_history = [10000.0 + rng.gauss(0, 250) for _ in range(30)]

    cases: list[tuple[str, float, list[float], bool]] = []

    # 30 normal observations -> should NOT trigger excessive false positives
    for _ in range(30):
        obs = 10000.0 + rng.gauss(0, 250)
        cases.append(("row_count", obs, base_history, False))

    # Injected anomalies:
    # 1. Sudden row-count drops
    cases.append(("row_count", 2000.0, base_history, True))
    cases.append(("row_count", 5000.0, base_history, True))
    # 2. Sudden row-count spikes
    cases.append(("row_count", 20000.0, base_history, True))
    cases.append(("row_count", 15000.0, base_history, True))
    # 3. Unexpected NULL increases
    null_history = [0.5 + rng.uniform(-0.2, 0.2) for _ in range(15)]
    cases.append(("null_percentage", 25.0, null_history, True))
    cases.append(("null_percentage", 10.0, null_history, True))
    # 4. Numeric mean shifts & gradual drift endpoint
    mean_history = [100.0 + rng.gauss(0, 5) for _ in range(15)]
    cases.append(("column_mean", 180.0, mean_history, True))
    cases.append(("column_mean", 130.0, mean_history, True))
    # 5. Zero-variance baseline sudden jump (0% -> 15% nulls)
    zero_var_nulls = [0.0] * 10
    cases.append(("null_percentage", 15.0, zero_var_nulls, True))

    tp = fp = tn = fn = 0
    for metric, obs, hist, expected in cases:
        res = detect_univariate_anomaly(metric, obs, hist)
        if expected and res.is_anomaly:
            tp += 1
        elif not expected and res.is_anomaly:
            fp += 1
        elif not expected and not res.is_anomaly:
            tn += 1
        else:
            fn += 1

    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0

    assert precision >= 0.88
    assert recall == 1.0
    assert fpr <= 0.05


def test_isolation_forest_multivariate_detection():
    rng = random.Random(7)
    normal_vectors = [
        [10000.0 + rng.gauss(0, 150), 0.5 + rng.uniform(-0.1, 0.1), 50.0 + rng.gauss(0, 2)]
        for _ in range(40)
    ]
    normal_res = detect_multivariate_isolation_forest(normal_vectors, [10020.0, 0.5, 50.5])
    assert normal_res.detection_method == "isolation_forest"
    assert normal_res.is_anomaly is False

    anomalous_res = detect_multivariate_isolation_forest(normal_vectors, [1500.0, 45.0, 250.0])
    assert anomalous_res.is_anomaly is True
