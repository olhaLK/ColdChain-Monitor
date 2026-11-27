import pytest

from modules import database
from modules.simulator import generate_sensor_data
from modules.edge_processing import process_sensor_data


@pytest.fixture(scope="module")
def test_db(tmp_path_factory):

    temp_dir = tmp_path_factory.mktemp(
        "coldchain_database"
    )

    original_path = database.DB_PATH

    database.DB_PATH = temp_dir / "test.db"

    try:
        raw = generate_sensor_data()
        processed = process_sensor_data(raw)

        database.save_sensor_data(
            raw,
            processed
        )

        yield database

    finally:
        database.DB_PATH = original_path


def test_database_integrity(test_db):
    """Перевірка цілісності бази даних."""

    integrity, errors = (
        test_db.verify_database()
    )

    assert integrity == "ok"

    assert len(errors) == 0


def test_vehicles_table(test_db):
    """Перевірка таблиці транспортних засобів."""

    result = test_db.read_query(
        "SELECT COUNT(*) AS total FROM vehicles"
    )

    assert result.iloc[0]["total"] == 5


def test_sensors_table(test_db):
    """Перевірка кількості сенсорів."""

    result = test_db.read_query(
        "SELECT COUNT(*) AS total FROM sensors"
    )

    assert result.iloc[0]["total"] == 20


def test_measurements_count(test_db):
    """Перевірка кількості вихідних вимірювань."""

    result = test_db.read_query(
        "SELECT COUNT(*) AS total "
        "FROM raw_measurements"
    )

    assert result.iloc[0]["total"] == 5760


def test_clean_measurements_count(test_db):
    """Перевірка кількості оброблених вимірювань."""

    result = test_db.read_query(
        "SELECT COUNT(*) AS total "
        "FROM clean_measurements"
    )

    assert result.iloc[0]["total"] == 5760
