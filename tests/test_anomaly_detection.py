import math

import pytest

from aiops.anomaly_detection import DetectorConfig, HybridAnomalyDetector
from aiops.models import MetricSeries, Severity


def test_stable_series_is_not_anomalous() -> None:
    detector = HybridAnomalyDetector()
    result = detector.detect(
        MetricSeries(
            service="orders-api",
            metric="error_rate",
            values=[0.01] * 12,
        )
    )
    assert result.severity is Severity.INFO
    assert result.anomalous is False
    assert result.combined_score < 0.55


def test_extreme_value_is_critical_and_explainable() -> None:
    detector = HybridAnomalyDetector()
    result = detector.detect(
        MetricSeries(
            service="orders-api",
            metric="request_latency_p95",
            values=[0.19, 0.2, 0.18, 0.21, 0.2, 0.22, 0.19, 0.2, 0.21, 0.2, 0.19, 2.4],
        )
    )
    assert result.severity is Severity.CRITICAL
    assert result.anomalous is True
    assert result.combined_score >= 0.78
    assert "robust deviations" in result.explanation


def test_detector_rejects_non_finite_values() -> None:
    detector = HybridAnomalyDetector()
    with pytest.raises(ValueError, match="finite"):
        detector.detect(
            MetricSeries(
                service="orders-api",
                metric="cpu",
                values=[0.1] * 11 + [math.inf],
            )
        )


def test_custom_threshold_changes_severity() -> None:
    detector = HybridAnomalyDetector(
        DetectorConfig(warning_threshold=0.05, critical_threshold=0.99)
    )
    result = detector.detect(
        MetricSeries(
            service="catalog-api",
            metric="latency",
            values=[1.0, 1.1, 0.9, 1.0, 1.05, 0.95, 1.0, 1.02, 0.98, 1.0, 1.0, 1.2],
        )
    )
    assert result.severity in {Severity.WARNING, Severity.CRITICAL}


@pytest.mark.parametrize(
    "config",
    [
        DetectorConfig(warning_threshold=True),
        DetectorConfig(warning_threshold=0.8, critical_threshold=0.7),
        DetectorConfig(critical_threshold=math.inf),
        DetectorConfig(contamination=0),
        DetectorConfig(contamination=0.51),
        DetectorConfig(random_state=True),
    ],
)
def test_detector_rejects_unsafe_configuration(config: DetectorConfig) -> None:
    with pytest.raises(ValueError):
        HybridAnomalyDetector(config)


def test_latency_improvement_does_not_open_an_incident() -> None:
    # The mirror image of the critical spike above: p95 latency collapses from ~0.2 s to 0.01 s.
    detector = HybridAnomalyDetector()
    result = detector.detect(
        MetricSeries(
            service="orders-api",
            metric="request_latency_p95",
            values=[0.19, 0.2, 0.18, 0.21, 0.2, 0.22, 0.19, 0.2, 0.21, 0.2, 0.19, 0.01],
        )
    )
    assert result.anomalous is False
    assert result.severity is Severity.INFO
    assert "non-harmful direction" in result.explanation


def test_throughput_drop_is_harmful_and_explicit_direction_overrides_the_name() -> None:
    detector = HybridAnomalyDetector()
    values = [100.0, 102, 98, 101, 99, 100, 103, 97, 100, 101, 99, 5]
    drop = detector.detect(
        MetricSeries(service="orders-api", metric="throughput_rps", values=values)
    )
    assert drop.severity is Severity.CRITICAL
    unusual_either_way = detector.detect(
        MetricSeries(
            service="orders-api",
            metric="request_latency_p95",
            values=[0.19, 0.2, 0.18, 0.21, 0.2, 0.22, 0.19, 0.2, 0.21, 0.2, 0.19, 0.01],
            harmful_direction="both",
        )
    )
    assert unusual_either_way.anomalous is True
