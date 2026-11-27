import numpy as np
import pandas as pd

from modules.simulator import generate_sensor_data
from modules.edge_processing import process_sensor_data


def create_sample(temperatures):
    """Створення контрольного набору вимірювань."""

    count = len(temperatures)

    return pd.DataFrame({
        "timestamp": pd.date_range(
            "2026-01-01",
            periods=count,
            freq="5min"
        ),
        "vehicle_id": ["TR-001"] * count,
        "cargo_type": ["Тестовий вантаж"] * count,
        "temperature": temperatures,
        "humidity": [65.0] * count,
        "vibration": [0.5] * count,
        "door_open": [0] * count
    })


def test_record_preservation():
    """Перевірка збереження кількості записів."""

    raw = generate_sensor_data()

    processed = process_sensor_data(raw)

    assert len(raw) == len(processed)


def test_missing_values_reduction():
    """Перевірка зменшення кількості пропусків."""

    raw = generate_sensor_data()

    processed = process_sensor_data(raw)

    columns = [
        "temperature",
        "humidity",
        "vibration"
    ]

    before = raw[columns].isna().sum().sum()

    after = processed[columns].isna().sum().sum()

    assert after < before


def test_original_data_preservation():
    """Перевірка збереження вихідних показників."""

    raw = generate_sensor_data()

    processed = process_sensor_data(raw)

    for sensor in [
        "temperature",
        "humidity",
        "vibration"
    ]:
        pd.testing.assert_series_equal(
            raw[sensor],
            processed[f"{sensor}_raw"],
            check_names=False
        )


def test_interpolation():
    """Перевірка лінійної інтерполяції."""

    raw = create_sample([
        4.0, 4.0, np.nan, 6.0, 6.0
    ])

    processed = process_sensor_data(raw)

    assert processed.loc[2, "temperature"] == 5.0

    assert processed.loc[
        2, "temperature_interpolated"
    ]


def test_noise_filtering():
    """Перевірка усунення одиничного шумового викиду."""

    raw = create_sample([
        4.0, 4.0, 15.0, 4.0, 4.0
    ])

    processed = process_sensor_data(raw)

    assert processed.loc[2, "temperature"] == 4.0

    assert processed.loc[
        2, "temperature_filtered"
    ]


def test_real_violation_preservation():
    """Перевірка збереження тривалого порушення."""

    raw = create_sample([
        4.0, 4.0, 10.0, 10.0, 10.0, 4.0, 4.0
    ])

    processed = process_sensor_data(raw)

    assert processed["temperature_alert"].sum() == 3


def test_invalid_values():
    """Перевірка фізично некоректних показників."""

    raw = create_sample([
        4.0, 4.0, 150.0, 4.0, 4.0
    ])

    processed = process_sensor_data(raw)

    assert processed.loc[
        2, "temperature_invalid"
    ]

    assert processed.loc[2, "temperature"] == 4.0
