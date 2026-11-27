import sqlite3

import pandas as pd

from config import DATA_DIR, DB_PATH, VEHICLES

SENSOR_TYPES = {
    "temperature": ("Температура", "°C"),
    "humidity": ("Вологість", "%"),
    "vibration": ("Вібрація", "м/с²"),
    "door_open": ("Стан дверей", "0/1")
}


def get_connection():
    """Підключення до локальної бази даних."""

    connection = sqlite3.connect(DB_PATH)

    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def init_database():
    """Створення структури реляційної бази даних."""

    with get_connection() as connection:

        connection.executescript("""

        CREATE TABLE IF NOT EXISTS vehicles (
            vehicle_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            cargo_type TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS shipments (
            shipment_id TEXT PRIMARY KEY,
            vehicle_id TEXT NOT NULL,
            cargo_type TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,

            FOREIGN KEY (vehicle_id)
                REFERENCES vehicles(vehicle_id)
        );

        CREATE TABLE IF NOT EXISTS sensors (
            sensor_id TEXT PRIMARY KEY,
            vehicle_id TEXT NOT NULL,
            sensor_type TEXT NOT NULL,
            name TEXT NOT NULL,
            unit TEXT NOT NULL,

            FOREIGN KEY (vehicle_id)
                REFERENCES vehicles(vehicle_id)
        );

        CREATE TABLE IF NOT EXISTS raw_measurements (
            measurement_id INTEGER PRIMARY KEY AUTOINCREMENT,
            sensor_id TEXT NOT NULL,
            shipment_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            value REAL,

            UNIQUE (sensor_id, shipment_id, timestamp),

            FOREIGN KEY (sensor_id)
                REFERENCES sensors(sensor_id),

            FOREIGN KEY (shipment_id)
                REFERENCES shipments(shipment_id)
        );

        CREATE TABLE IF NOT EXISTS clean_measurements (
            clean_id INTEGER PRIMARY KEY AUTOINCREMENT,
            measurement_id INTEGER NOT NULL UNIQUE,
            value REAL,
            invalid INTEGER DEFAULT 0,
            interpolated INTEGER DEFAULT 0,
            filtered INTEGER DEFAULT 0,

            FOREIGN KEY (measurement_id)
                REFERENCES raw_measurements(measurement_id)
        );

        CREATE TABLE IF NOT EXISTS alerts (
            alert_id INTEGER PRIMARY KEY AUTOINCREMENT,
            shipment_id TEXT NOT NULL,
            sensor_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            event_type TEXT NOT NULL,
            value REAL,
            severity TEXT NOT NULL,

            FOREIGN KEY (shipment_id)
                REFERENCES shipments(shipment_id),

            FOREIGN KEY (sensor_id)
                REFERENCES sensors(sensor_id)
        );

        CREATE TABLE IF NOT EXISTS compression_results (
            result_id INTEGER PRIMARY KEY AUTOINCREMENT,
            algorithm TEXT NOT NULL,
            original_size INTEGER NOT NULL,
            compressed_size INTEGER NOT NULL,
            compression_time REAL NOT NULL,
            decompression_time REAL NOT NULL,
            compression_ratio REAL NOT NULL,
            savings_percent REAL NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );

        CREATE INDEX IF NOT EXISTS idx_measurement_time
        ON raw_measurements(timestamp);

        CREATE INDEX IF NOT EXISTS idx_measurement_sensor
        ON raw_measurements(sensor_id);

        CREATE INDEX IF NOT EXISTS idx_alert_time
        ON alerts(timestamp);

        """)


def to_sql_value(value):
    """Перетворення пропусків NaN у SQL NULL."""

    if pd.isna(value):
        return None

    return float(value)


def save_sensor_data(raw, processed):
    """Збереження вихідних та оброблених даних."""

    init_database()

    raw = raw.copy()
    processed = processed.copy()

    raw["timestamp"] = pd.to_datetime(
        raw["timestamp"]
    )

    processed["timestamp"] = pd.to_datetime(
        processed["timestamp"]
    )

    merged = raw.merge(
        processed,
        on=["vehicle_id", "timestamp"],
        suffixes=("_original", ""),
        validate="one_to_one"
    )

    if len(merged) != len(raw) or len(merged) != len(processed):
        raise ValueError(
            "Вихідні та оброблені дані не збігаються."
        )

    with get_connection() as connection:

        cursor = connection.cursor()

        for table in [
            "alerts",
            "clean_measurements",
            "raw_measurements",
            "sensors",
            "shipments",
            "vehicles"
        ]:
            cursor.execute(f"DELETE FROM {table}")

        for vehicle in VEHICLES:

            vehicle_id = vehicle["vehicle_id"]

            cursor.execute(
                """
                INSERT INTO vehicles
                (vehicle_id, name, cargo_type)
                VALUES (?, ?, ?)
                """,
                (
                    vehicle_id,
                    vehicle["name"],
                    vehicle["cargo_type"]
                )
            )

            vehicle_data = raw[
                raw["vehicle_id"] == vehicle_id
            ]

            shipment_id = f"SHIP-{vehicle_id}"

            cursor.execute(
                """
                INSERT INTO shipments
                (
                    shipment_id,
                    vehicle_id,
                    cargo_type,
                    start_time,
                    end_time
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    shipment_id,
                    vehicle_id,
                    vehicle["cargo_type"],
                    str(vehicle_data["timestamp"].min()),
                    str(vehicle_data["timestamp"].max())
                )
            )

            for sensor_type, info in SENSOR_TYPES.items():

                sensor_name, unit = info

                sensor_id = f"{vehicle_id}-{sensor_type}"

                cursor.execute(
                    """
                    INSERT INTO sensors
                    (
                        sensor_id,
                        vehicle_id,
                        sensor_type,
                        name,
                        unit
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        sensor_id,
                        vehicle_id,
                        sensor_type,
                        sensor_name,
                        unit
                    )
                )

        for _, row in merged.iterrows():

            vehicle_id = row["vehicle_id"]
            shipment_id = f"SHIP-{vehicle_id}"
            timestamp = str(row["timestamp"])

            for sensor_type in SENSOR_TYPES:

                sensor_id = f"{vehicle_id}-{sensor_type}"

                original_value = row[
                    f"{sensor_type}_original"
                ]

                clean_value = row[sensor_type]

                cursor.execute(
                    """
                    INSERT INTO raw_measurements
                    (
                        sensor_id,
                        shipment_id,
                        timestamp,
                        value
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        sensor_id,
                        shipment_id,
                        timestamp,
                        to_sql_value(original_value)
                    )
                )

                measurement_id = cursor.lastrowid

                cursor.execute(
                    """
                    INSERT INTO clean_measurements
                    (
                        measurement_id,
                        value,
                        invalid,
                        interpolated,
                        filtered
                    )
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (
                        measurement_id,
                        to_sql_value(clean_value),
                        int(row.get(
                            f"{sensor_type}_invalid", False
                        )),
                        int(row.get(
                            f"{sensor_type}_interpolated", False
                        )),
                        int(row.get(
                            f"{sensor_type}_filtered", False
                        ))
                    )
                )

            alert_types = {
                "temperature_alert": (
                    "temperature",
                    "Порушення температурного режиму"
                ),
                "humidity_alert": (
                    "humidity",
                    "Порушення рівня вологості"
                ),
                "vibration_alert": (
                    "vibration",
                    "Надмірна вібрація"
                ),
                "door_alert": (
                    "door_open",
                    "Тривале відкриття дверей"
                )
            }

            for alert_column, info in alert_types.items():

                if bool(row[alert_column]):

                    sensor_type, event_type = info

                    sensor_id = (
                        f"{vehicle_id}-{sensor_type}"
                    )

                    severity = (
                        "critical"
                        if row["alert_count"] >= 2
                        else "warning"
                    )

                    cursor.execute(
                        """
                        INSERT INTO alerts
                        (
                            shipment_id,
                            sensor_id,
                            timestamp,
                            event_type,
                            value,
                            severity
                        )
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            shipment_id,
                            sensor_id,
                            timestamp,
                            event_type,
                            to_sql_value(row[sensor_type]),
                            severity
                        )
                    )

        connection.commit()


def read_query(query, params=None):
    """Отримання результатів SQL-запиту."""

    with get_connection() as connection:

        return pd.read_sql_query(
            query,
            connection,
            params=params
        )


def get_database_statistics():
    """Підрахунок записів у таблицях."""

    tables = [
        "vehicles",
        "shipments",
        "sensors",
        "raw_measurements",
        "clean_measurements",
        "alerts",
        "compression_results"
    ]

    statistics = []

    with get_connection() as connection:

        for table in tables:

            count = connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            statistics.append({
                "Таблиця": table,
                "Кількість записів": count
            })

    return pd.DataFrame(statistics)


def verify_database():
    """Перевірка цілісності бази даних."""

    with get_connection() as connection:

        integrity = connection.execute(
            "PRAGMA integrity_check"
        ).fetchone()[0]

        foreign_key_errors = connection.execute(
            "PRAGMA foreign_key_check"
        ).fetchall()

    return integrity, foreign_key_errors


if __name__ == "__main__":

    raw_path = DATA_DIR / "raw_measurements.csv"

    processed_path = (
        DATA_DIR / "processed_measurements.csv"
    )

    if not raw_path.exists() or not processed_path.exists():

        print("Помилка: файли вимірювань не знайдено.")

        print("Спочатку запустіть:")
        print("python -m modules.simulator")
        print("python -m modules.edge_processing")

        raise SystemExit(1)

    raw_data = pd.read_csv(raw_path)

    processed_data = pd.read_csv(processed_path)

    save_sensor_data(raw_data, processed_data)

    print("=" * 65)
    print("ColdChain Monitor — SQLite")
    print("=" * 65)

    print("\nСТРУКТУРА БАЗИ ДАНИХ")
    print("-" * 65)

    print(
        get_database_statistics().to_string(index=False)
    )

    print("\nСТАТИСТИКА ТЕМПЕРАТУРИ ЗА АВТОМОБІЛЯМИ")
    print("-" * 65)

    temperature_statistics = read_query("""
        SELECT
            v.vehicle_id,
            COUNT(c.value) AS measurements,
            ROUND(AVG(c.value), 2) AS avg_temperature,
            ROUND(MIN(c.value), 2) AS min_temperature,
            ROUND(MAX(c.value), 2) AS max_temperature
        FROM clean_measurements c
        JOIN raw_measurements r
            ON c.measurement_id = r.measurement_id
        JOIN sensors s
            ON r.sensor_id = s.sensor_id
        JOIN vehicles v
            ON s.vehicle_id = v.vehicle_id
        WHERE s.sensor_type = 'temperature'
        GROUP BY v.vehicle_id
        ORDER BY v.vehicle_id
    """)

    print(
        temperature_statistics.to_string(index=False)
    )

    print("\nСТАТИСТИКА ПОРУШЕНЬ")
    print("-" * 65)

    alert_statistics = read_query("""
        SELECT
            event_type,
            COUNT(*) AS total
        FROM alerts
        GROUP BY event_type
        ORDER BY total DESC
    """)

    print(
        alert_statistics.to_string(index=False)
    )

    integrity, fk_errors = verify_database()

    print("\nПЕРЕВІРКА ЦІЛІСНОСТІ")
    print("-" * 65)

    print(f"Цілісність бази даних: {integrity}")
    print(f"Помилки зовнішніх ключів: {len(fk_errors)}")

    print(f"\nБазу даних збережено: {DB_PATH}")