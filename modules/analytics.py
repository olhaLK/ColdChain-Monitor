import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from config import (
    DATA_DIR,
    TEMP_MIN,
    TEMP_MAX,
    HUMIDITY_MIN,
    HUMIDITY_MAX,
    VIBRATION_MAX,
    MEASUREMENT_INTERVAL_MIN
)

SENSOR_NAMES = {
    "temperature": "Температура, °C",
    "humidity": "Вологість, %",
    "vibration": "Вібрація, м/с²",
    "door_open": "Стан дверей"
}

ALERT_NAMES = {
    "temperature_alert": "Температура",
    "humidity_alert": "Вологість",
    "vibration_alert": "Вібрація",
    "door_alert": "Відкриття дверей"
}


def load_processed_data():
    """Завантаження оброблених сенсорних даних."""

    path = DATA_DIR / "processed_measurements.csv"

    if not path.exists():
        raise FileNotFoundError(
            "Файл оброблених даних не знайдено."
        )

    df = pd.read_csv(path)

    df["timestamp"] = pd.to_datetime(
        df["timestamp"]
    )

    return df.sort_values(
        ["vehicle_id", "timestamp"]
    ).reset_index(drop=True)


def calculate_stability(df):
    """Розрахунок стабільності температурного режиму."""

    valid = df["temperature"].dropna()

    if valid.empty:
        return np.nan

    normal = valid.between(
        TEMP_MIN,
        TEMP_MAX
    ).sum()

    return round(
        normal / len(valid) * 100,
        2
    )


def calculate_kpis(df):
    """Розрахунок ключових показників системи."""

    temperature_valid = (
        df["temperature"].notna().sum()
    )

    temperature_coverage = (
        temperature_valid / len(df) * 100
        if len(df) else 0
    )

    return {
        "vehicles": df["vehicle_id"].nunique(),

        "records": len(df),

        "avg_temperature": round(
            df["temperature"].mean(), 2
        ),

        "avg_humidity": round(
            df["humidity"].mean(), 2
        ),

        "alert_records": int(
            df["has_alert"].sum()
        ),

        "temperature_alerts": int(
            df["temperature_alert"].sum()
        ),

        "stability": calculate_stability(df),

        "temperature_coverage": round(
            temperature_coverage, 2
        ),

        "violation_minutes": int(
            df["temperature_alert"].sum()
            * MEASUREMENT_INTERVAL_MIN
        )
    }


def vehicle_summary(df):
    """Формування статистики за автомобілями."""

    results = []

    for vehicle_id, group in df.groupby(
        "vehicle_id"
    ):

        results.append({
            "Автомобіль": vehicle_id,

            "Кількість записів": len(group),

            "Середня температура, °C": round(
                group["temperature"].mean(), 2
            ),

            "Мін. температура, °C": round(
                group["temperature"].min(), 2
            ),

            "Макс. температура, °C": round(
                group["temperature"].max(), 2
            ),

            "Середня вологість, %": round(
                group["humidity"].mean(), 2
            ),

            "Записи з порушеннями": int(
                group["has_alert"].sum()
            ),

            "Температурні порушення, хв": int(
                group["temperature_alert"].sum()
                * MEASUREMENT_INTERVAL_MIN
            ),

            "Стабільність, %": (
                calculate_stability(group)
            )
        })

    return pd.DataFrame(results)


def detect_incidents(
    df,
    alert_column="temperature_alert"
):
    """Виявлення окремих послідовних інцидентів."""

    incidents = []

    expected_interval = pd.Timedelta(
        minutes=MEASUREMENT_INTERVAL_MIN
    )

    for vehicle_id, group in df.groupby(
        "vehicle_id"
    ):

        group = group.sort_values(
            "timestamp"
        ).copy()

        flags = group[alert_column].astype(bool)

        state_change = flags.ne(
            flags.shift()
        )

        time_gap = (
            group["timestamp"].diff()
            != expected_interval
        )

        group["incident_group"] = (
            state_change | time_gap
        ).cumsum()

        active = group[flags]

        for _, event in active.groupby(
            "incident_group"
        ):

            incidents.append({
                "Автомобіль": vehicle_id,

                "Тип порушення": ALERT_NAMES.get(
                    alert_column,
                    alert_column
                ),

                "Початок": event[
                    "timestamp"
                ].min(),

                "Останнє вимірювання": event[
                    "timestamp"
                ].max(),

                "Кількість вимірювань": len(event),

                "Тривалість, хв": (
                    len(event)
                    * MEASUREMENT_INTERVAL_MIN
                )
            })

    columns = [
        "Автомобіль",
        "Тип порушення",
        "Початок",
        "Останнє вимірювання",
        "Кількість вимірювань",
        "Тривалість, хв"
    ]

    return pd.DataFrame(
        incidents,
        columns=columns
    )


def data_quality_summary(df):
    """Порівняння якості даних до та після обробки."""

    results = []

    for sensor in [
        "temperature",
        "humidity",
        "vibration"
    ]:

        results.append({
            "Сенсор": SENSOR_NAMES[sensor],

            "Пропуски до": int(
                df[f"{sensor}_raw"].isna().sum()
            ),

            "Пропуски після": int(
                df[sensor].isna().sum()
            ),

            "Відновлено": int(
                df[f"{sensor}_interpolated"].sum()
            ),

            "Відфільтровано": int(
                df[f"{sensor}_filtered"].sum()
            ),

            "Некоректні": int(
                df[f"{sensor}_invalid"].sum()
            )
        })

    return pd.DataFrame(results)


def temperature_chart(df):
    """Графік температури транспортних засобів."""

    fig = px.line(
        df,
        x="timestamp",
        y="temperature",
        color="vehicle_id",
        title="Динаміка температури",
        labels={
            "timestamp": "Час",
            "temperature": "Температура, °C",
            "vehicle_id": "Автомобіль"
        },
        template="plotly_white"
    )

    fig.add_hline(
        y=TEMP_MAX,
        line_dash="dash",
        line_color="red",
        annotation_text="Верхня межа"
    )

    fig.add_hline(
        y=TEMP_MIN,
        line_dash="dash",
        line_color="blue",
        annotation_text="Нижня межа"
    )

    return fig


def humidity_chart(df):
    """Графік відносної вологості."""

    fig = px.line(
        df,
        x="timestamp",
        y="humidity",
        color="vehicle_id",
        title="Динаміка відносної вологості",
        labels={
            "timestamp": "Час",
            "humidity": "Вологість, %",
            "vehicle_id": "Автомобіль"
        },
        template="plotly_white"
    )

    fig.add_hline(
        y=HUMIDITY_MAX,
        line_dash="dash",
        line_color="red"
    )

    fig.add_hline(
        y=HUMIDITY_MIN,
        line_dash="dash",
        line_color="blue"
    )

    return fig


def vibration_chart(df):
    """Графік механічних впливів."""

    fig = px.line(
        df,
        x="timestamp",
        y="vibration",
        color="vehicle_id",
        title="Динаміка рівня вібрації",
        labels={
            "timestamp": "Час",
            "vibration": "Вібрація, м/с²",
            "vehicle_id": "Автомобіль"
        },
        template="plotly_white"
    )

    fig.add_hline(
        y=VIBRATION_MAX,
        line_dash="dash",
        line_color="red",
        annotation_text="Допустима межа"
    )

    return fig


def filtering_chart(
    df,
    vehicle_id="TR-002",
    sensor="temperature"
):
    """Порівняння вихідних та очищених даних."""

    selected = df[
        df["vehicle_id"] == vehicle_id
    ].sort_values("timestamp")

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=selected["timestamp"],
        y=selected[f"{sensor}_raw"],
        mode="lines",
        name="Вихідні дані",
        line=dict(
            color="#94a3b8",
            width=1
        )
    ))

    fig.add_trace(go.Scatter(
        x=selected["timestamp"],
        y=selected[sensor],
        mode="lines",
        name="Оброблені дані",
        line=dict(
            color="#2563eb",
            width=2
        )
    ))

    fig.update_layout(
        title=f"Результати фільтрації — {vehicle_id}",
        xaxis_title="Час",
        yaxis_title=SENSOR_NAMES[sensor],
        template="plotly_white"
    )

    return fig


def correlation_chart(df):
    """Побудова кореляційної матриці."""

    columns = [
        "temperature",
        "humidity",
        "vibration",
        "door_open"
    ]

    correlation = df[columns].corr()

    correlation = correlation.rename(
        index=SENSOR_NAMES,
        columns=SENSOR_NAMES
    )

    fig = px.imshow(
        correlation,
        text_auto=".2f",
        color_continuous_scale="RdBu_r",
        zmin=-1,
        zmax=1,
        title="Кореляційна матриця сенсорних показників",
        aspect="auto"
    )

    return fig


def stability_chart(df):
    """Порівняння стабільності холодового ланцюга."""

    summary = vehicle_summary(df)

    fig = px.bar(
        summary,
        x="Автомобіль",
        y="Стабільність, %",
        color="Стабільність, %",
        text_auto=".2f",
        color_continuous_scale="RdYlGn",
        range_color=[0, 100],
        title="Стабільність температурного режиму",
        template="plotly_white"
    )

    fig.update_yaxes(range=[0, 105])

    return fig


def alerts_chart(df):
    """Розподіл порушень за типами."""

    summary = pd.DataFrame({
        "Тип порушення": list(
            ALERT_NAMES.values()
        ),

        "Кількість записів": [
            int(df[column].sum())
            for column in ALERT_NAMES
        ]
    })

    fig = px.bar(
        summary,
        x="Тип порушення",
        y="Кількість записів",
        color="Тип порушення",
        text_auto=True,
        title="Розподіл виявлених порушень",
        template="plotly_white"
    )

    fig.update_layout(showlegend=False)

    return fig


def door_temperature_chart(df):
    """Порівняння температури залежно від стану дверей."""

    selected = df.copy()

    selected["door_state"] = (
        selected["door_open"].map({
            0: "Закриті",
            1: "Відкриті"
        })
    )

    return px.box(
        selected,
        x="door_state",
        y="temperature",
        color="door_state",
        title="Температура залежно від стану дверей",
        labels={
            "door_state": "Стан дверей",
            "temperature": "Температура, °C"
        },
        template="plotly_white"
    )


def export_analytics(df):
    """Збереження таблиць та інтерактивних графіків."""

    output_dir = DATA_DIR / "analytics"

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    vehicle_summary(df).to_csv(
        output_dir / "vehicle_summary.csv",
        index=False,
        encoding="utf-8-sig"
    )

    data_quality_summary(df).to_csv(
        output_dir / "data_quality.csv",
        index=False,
        encoding="utf-8-sig"
    )

    all_incidents = pd.concat([
        detect_incidents(df, column)
        for column in ALERT_NAMES
    ], ignore_index=True)

    all_incidents.to_csv(
        output_dir / "incidents.csv",
        index=False,
        encoding="utf-8-sig"
    )

    charts = {
        "temperature": temperature_chart(df),
        "humidity": humidity_chart(df),
        "vibration": vibration_chart(df),
        "filtering": filtering_chart(df),
        "correlation": correlation_chart(df),
        "stability": stability_chart(df),
        "alerts": alerts_chart(df),
        "door_temperature": door_temperature_chart(df)
    }

    for name, figure in charts.items():

        figure.write_html(
            str(output_dir / f"{name}.html")
        )

    return output_dir


if __name__ == "__main__":

    df = load_processed_data()

    kpis = calculate_kpis(df)

    print("=" * 70)
    print("ColdChain Monitor — аналітика")
    print("=" * 70)

    print("\nКЛЮЧОВІ ПОКАЗНИКИ")

    print(
        "Кількість автомобілів:",
        kpis["vehicles"]
    )

    print(
        "Кількість записів:",
        kpis["records"]
    )

    print(
        "Середня температура:",
        kpis["avg_temperature"],
        "°C"
    )

    print(
        "Середня вологість:",
        kpis["avg_humidity"],
        "%"
    )

    print(
        "Записи з порушеннями:",
        kpis["alert_records"]
    )

    print(
        "Стабільність температурного режиму:",
        kpis["stability"],
        "%"
    )

    print(
        "Повнота температурних даних:",
        kpis["temperature_coverage"],
        "%"
    )

    print(
        "Сумарна тривалість температурних порушень:",
        kpis["violation_minutes"],
        "хв"
    )

    print("\nСТАТИСТИКА ЗА АВТОМОБІЛЯМИ")

    print(
        vehicle_summary(df).to_string(index=False)
    )

    print("\nЯКІСТЬ ДАНИХ")

    print(
        data_quality_summary(df).to_string(index=False)
    )

    incidents = detect_incidents(df)

    print("\nТЕМПЕРАТУРНІ ІНЦИДЕНТИ")

    print(
        incidents.to_string(index=False)
    )

    print(
        "\nКількість температурних інцидентів:",
        len(incidents)
    )

    output_dir = export_analytics(df)

    print(
        f"\nАналітичні результати збережено: "
        f"{output_dir}"
    )
