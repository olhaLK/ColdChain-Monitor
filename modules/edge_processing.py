import numpy as np
import pandas as pd

from config import (
    DATA_DIR,
    TEMP_MIN,
    TEMP_MAX,
    HUMIDITY_MIN,
    HUMIDITY_MAX,
    VIBRATION_MAX,
    DOOR_OPEN_MAX_MIN,
    MEASUREMENT_INTERVAL_MIN
)

SENSOR_COLUMNS = [
    "temperature",
    "humidity",
    "vibration"
]

PHYSICAL_LIMITS = {
    "temperature": (-40, 60),
    "humidity": (0, 100),
    "vibration": (0, 50)
}

NOISE_THRESHOLDS = {
    "temperature": 3.0,
    "humidity": 10.0,
    "vibration": 2.0
}


def process_sensor_data(df):
    """Периферійна обробка сенсорних даних."""

    processed = df.copy()

    processed["timestamp"] = pd.to_datetime(
        processed["timestamp"]
    )

    processed = processed.sort_values(
        ["vehicle_id", "timestamp"]
    ).reset_index(drop=True)

    for column in SENSOR_COLUMNS:

        processed[f"{column}_raw"] = processed[column]

        processed[f"{column}_interpolated"] = False
        processed[f"{column}_filtered"] = False
        processed[f"{column}_invalid"] = False

    frames = []

    for vehicle_id, group in processed.groupby(
        "vehicle_id"
    ):

        group = group.copy()

        for column in SENSOR_COLUMNS:

            lower, upper = PHYSICAL_LIMITS[column]

            invalid_mask = (
                (group[column] < lower)
                | (group[column] > upper)
            )

            group.loc[
                invalid_mask,
                f"{column}_invalid"
            ] = True

            group.loc[invalid_mask, column] = np.nan

            missing_mask = group[column].isna()

            group[column] = group[column].interpolate(
                method="linear",
                limit=3,
                limit_area="inside"
            )

            restored_mask = (
                missing_mask & group[column].notna()
            )

            group.loc[
                restored_mask,
                f"{column}_interpolated"
            ] = True

            rolling_median = group[column].rolling(
                window=5,
                center=True,
                min_periods=3
            ).median()

            difference = (
                group[column] - rolling_median
            ).abs()

            noise_mask = (
                difference > NOISE_THRESHOLDS[column]
            )

            previous = group[column].shift(1)
            following = group[column].shift(-1)

            isolated_spike = (
                (previous - following).abs()
                < NOISE_THRESHOLDS[column]
            )

            filter_mask = (
                noise_mask
                & isolated_spike
                & rolling_median.notna()
                & (group["door_open"] == 0)
            )

            group.loc[filter_mask, column] = (
                rolling_median[filter_mask]
            )

            group.loc[
                filter_mask,
                f"{column}_filtered"
            ] = True

            group[column] = group[column].round(3)

        frames.append(group)

    processed = pd.concat(
        frames,
        ignore_index=True
    )

    processed["temperature_alert"] = (
        (processed["temperature"] < TEMP_MIN)
        | (processed["temperature"] > TEMP_MAX)
    )

    processed["humidity_alert"] = (
        (processed["humidity"] < HUMIDITY_MIN)
        | (processed["humidity"] > HUMIDITY_MAX)
    )

    processed["vibration_alert"] = (
        processed["vibration"] > VIBRATION_MAX
    )

    processed["door_duration_min"] = 0

    for vehicle_id, group in processed.groupby(
        "vehicle_id"
    ):

        duration = 0

        for index, row in group.iterrows():

            if row["door_open"] == 1:
                duration += MEASUREMENT_INTERVAL_MIN
            else:
                duration = 0

            processed.loc[
                index, "door_duration_min"
            ] = duration

    processed["door_alert"] = (
        processed["door_duration_min"]
        > DOOR_OPEN_MAX_MIN
    )

    alert_columns = [
        "temperature_alert",
        "humidity_alert",
        "vibration_alert",
        "door_alert"
    ]

    processed["alert_count"] = (
        processed[alert_columns].sum(axis=1)
    )

    processed["has_alert"] = (
        processed["alert_count"] > 0
    )

    processed["data_missing"] = (
        processed[SENSOR_COLUMNS].isna().any(axis=1)
    )

    processed["status"] = np.select(
        [
            processed["alert_count"] >= 2,
            processed["has_alert"],
            processed["data_missing"]
        ],
        [
            "Критичний стан",
            "Попередження",
            "Недостатньо даних"
        ],
        default="Норма"
    )

    return processed.sort_values(
        ["timestamp", "vehicle_id"]
    ).reset_index(drop=True)


def print_processing_statistics(raw, processed):
    """Виведення результатів периферійної обробки."""

    print("=" * 65)
    print("ColdChain Monitor — Edge Computing")
    print("=" * 65)

    print(f"\nКількість записів: {len(processed)}")

    print("\nЯКІСТЬ СЕНСОРНИХ ДАНИХ")
    print("-" * 65)

    statistics = []

    for column in SENSOR_COLUMNS:

        statistics.append({
            "Сенсор": column,
            "Пропуски до": raw[column].isna().sum(),
            "Пропуски після": processed[column].isna().sum(),
            "Відновлено": processed[
                f"{column}_interpolated"
            ].sum(),
            "Некоректні": processed[
                f"{column}_invalid"
            ].sum(),
            "Відфільтровано": processed[
                f"{column}_filtered"
            ].sum()
        })

    print(
        pd.DataFrame(statistics).to_string(index=False)
    )

    print("\nВИЯВЛЕНІ ПОРУШЕННЯ")
    print("-" * 65)

    print(
        "Температурні:",
        processed["temperature_alert"].sum()
    )

    print(
        "Вологість:",
        processed["humidity_alert"].sum()
    )

    print(
        "Вібрація:",
        processed["vibration_alert"].sum()
    )

    print(
        "Відкриття дверей:",
        processed["door_alert"].sum()
    )

    print("\nСТАН ТРАНСПОРТНИХ ЗАСОБІВ")
    print("-" * 65)

    summary = processed.groupby("vehicle_id").agg(
        avg_temperature=("temperature", "mean"),
        max_temperature=("temperature", "max"),
        avg_humidity=("humidity", "mean"),
        alert_records=("has_alert", "sum")
    ).round(2)

    print(summary.to_string())

    print("\nЗАГАЛЬНИЙ СТАН ЗАПИСІВ")
    print("-" * 65)

    print(processed["status"].value_counts())


if __name__ == "__main__":

    input_path = DATA_DIR / "raw_measurements.csv"

    if not input_path.exists():

        print("Помилка: файл вихідних даних не знайдено.")
        print("Запустіть python -m modules.simulator")

        raise SystemExit(1)

    raw_data = pd.read_csv(input_path)

    processed_data = process_sensor_data(raw_data)

    output_path = DATA_DIR / "processed_measurements.csv"

    processed_data.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig"
    )

    print_processing_statistics(
        raw_data,
        processed_data
    )

    print(f"\nФайл збережено: {output_path}")
