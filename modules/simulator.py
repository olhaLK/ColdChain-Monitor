import numpy as np
import pandas as pd

from config import (
    RANDOM_SEED,
    VEHICLES,
    SIMULATION_HOURS,
    MEASUREMENT_INTERVAL_MIN,
    MISSING_RATE,
    NOISE_RATE,
    DATA_DIR
)


def generate_sensor_data(
    hours=SIMULATION_HOURS,
    interval=MEASUREMENT_INTERVAL_MIN,
    seed=RANDOM_SEED
):
    """Моделювання сенсорних даних холодового ланцюга."""

    rng = np.random.default_rng(seed)

    periods = int(hours * 60 / interval)

    timestamps = pd.date_range(
        end=pd.Timestamp.now().floor("min"),
        periods=periods,
        freq=f"{interval}min"
    )

    frames = []

    for vehicle in VEHICLES:

        time_axis = np.arange(periods)

        temperature = (
            4.5
            + 0.7 * np.sin(2 * np.pi * time_axis / periods)
            + rng.normal(0, 0.25, periods)
        )

        humidity = rng.normal(65, 3, periods)

        vibration = np.abs(
            rng.normal(0.5, 0.2, periods)
        )

        door_open = np.zeros(periods, dtype=int)

        scenario = np.full(
            periods, "normal", dtype=object
        )

        door_start = periods // 4
        door_end = min(door_start + 4, periods)

        door_open[door_start:door_end] = 1

        temperature[door_start:door_end] += np.linspace(
            0.5, 4.0, door_end - door_start
        )

        scenario[door_start:door_end] = "door_open"

        if vehicle["vehicle_id"] == "TR-002":

            start = periods // 2
            end = min(start + 24, periods)

            temperature[start:end] += 6.0
            scenario[start:end] = "temperature_violation"

        if vehicle["vehicle_id"] == "TR-003":

            start = periods // 3
            end = min(start + 20, periods)

            humidity[start:end] += 25.0
            scenario[start:end] = "high_humidity"

        if vehicle["vehicle_id"] == "TR-004":

            start = periods // 2
            end = min(start + 8, periods)

            vibration[start:end] += 5.0
            scenario[start:end] = "high_vibration"

        frame = pd.DataFrame({
            "timestamp": timestamps,
            "vehicle_id": vehicle["vehicle_id"],
            "cargo_type": vehicle["cargo_type"],
            "temperature": temperature,
            "humidity": humidity,
            "vibration": vibration,
            "door_open": door_open,
            "scenario": scenario
        })

        frame["data_quality"] = "valid"

        for column, noise_scale in [
            ("temperature", 5.0),
            ("humidity", 12.0),
            ("vibration", 2.0)
        ]:

            noise_mask = rng.random(periods) < NOISE_RATE

            frame.loc[noise_mask, column] += rng.normal(
                0, noise_scale, noise_mask.sum()
            )

            frame.loc[noise_mask, "data_quality"] = "noisy"

            missing_mask = (
                rng.random(periods) < MISSING_RATE
            )

            frame.loc[missing_mask, column] = np.nan

            frame.loc[
                missing_mask, "data_quality"
            ] = "missing"

        frames.append(frame)

    result = pd.concat(
        frames, ignore_index=True
    )

    return result.sort_values(
        ["timestamp", "vehicle_id"]
    ).reset_index(drop=True)


if __name__ == "__main__":

    df = generate_sensor_data()

    output_path = DATA_DIR / "raw_measurements.csv"

    df.to_csv(
        output_path,
        index=False,
        encoding="utf-8-sig"
    )

    print("=" * 60)
    print("ColdChain Monitor — симулятор IoT")
    print("=" * 60)

    print(f"\nКількість записів: {len(df)}")

    print(
        f"Кількість автомобілів: "
        f"{df['vehicle_id'].nunique()}"
    )

    print("\nПерші 10 записів:")
    print(df.head(10).to_string(index=False))

    print("\nПропущені значення:")
    print(df.isna().sum())

    print("\nЯкість даних:")
    print(df["data_quality"].value_counts())

    print("\nСценарії моделювання:")
    print(df["scenario"].value_counts())

    print(f"\nФайл збережено: {output_path}")
