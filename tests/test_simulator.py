import pandas as pd

from modules.simulator import generate_sensor_data


def test_record_count():
    """Перевірка кількості згенерованих записів."""

    df = generate_sensor_data(hours=24)

    assert len(df) == 1440


def test_vehicle_count():
    """Перевірка кількості автомобілів."""

    df = generate_sensor_data()

    assert df["vehicle_id"].nunique() == 5


def test_sensor_columns():
    """Перевірка структури сенсорних даних."""

    df = generate_sensor_data()

    required_columns = {
        "timestamp",
        "vehicle_id",
        "temperature",
        "humidity",
        "vibration",
        "door_open"
    }

    assert required_columns.issubset(df.columns)


def test_missing_values():
    """Перевірка моделювання пропущених значень."""

    df = generate_sensor_data()

    columns = [
        "temperature",
        "humidity",
        "vibration"
    ]

    assert df[columns].isna().sum().sum() > 0


def test_unique_measurements():
    """Перевірка відсутності дублювання записів."""

    df = generate_sensor_data()

    assert not df.duplicated(
        ["vehicle_id", "timestamp"]
    ).any()


def test_door_values():
    """Перевірка допустимих станів дверей."""

    df = generate_sensor_data()

    assert df["door_open"].isin([0, 1]).all()
