import pandas as pd
import streamlit as st

from config import (
    DATA_DIR,
    DB_PATH,
    TEMP_MIN,
    TEMP_MAX,
    MEASUREMENT_INTERVAL_MIN
)

from modules.simulator import generate_sensor_data

from modules.edge_processing import process_sensor_data

from modules.database import (
    save_sensor_data,
    init_database,
    get_database_statistics,
    verify_database,
    read_query
)

from modules.analytics import (
    load_processed_data,
    calculate_kpis,
    vehicle_summary,
    data_quality_summary,
    detect_incidents,
    temperature_chart,
    humidity_chart,
    vibration_chart,
    filtering_chart,
    correlation_chart,
    stability_chart,
    alerts_chart,
    door_temperature_chart,
    ALERT_NAMES
)

from modules.compression import (
    run_compression_experiment,
    compression_size_chart,
    compression_time_chart,
    compression_savings_chart
)

from modules.firebase_service import (
    synchronize_data,
    download_package
)

from modules.compression import restore_cloud_package

st.set_page_config(
    page_title="ColdChain Monitor",
    page_icon="🚚",
    layout="wide",
    initial_sidebar_state="expanded"
)


st.markdown("""
<style>

.block-container {
    padding-top: 2rem;
    padding-bottom: 2rem;
    max-width: 1500px;
}

[data-testid="stMetric"] {
    border: 1px solid rgba(120, 130, 145, 0.25);
    padding: 18px;
    border-radius: 12px;
}

[data-testid="stMetricValue"] {
    font-size: 28px;
    font-weight: 650;
}

[data-testid="stMetricLabel"] {
    font-size: 14px;
}

h1, h2, h3 {
    letter-spacing: -0.5px;
}

</style>
""", unsafe_allow_html=True)


def run_simulation(hours=24, seed=42):
    """Запуск повного циклу локальної обробки."""

    raw = generate_sensor_data(
        hours=hours,
        seed=seed
    )

    processed = process_sensor_data(raw)

    raw.to_csv(
        DATA_DIR / "raw_measurements.csv",
        index=False,
        encoding="utf-8-sig"
    )

    processed.to_csv(
        DATA_DIR / "processed_measurements.csv",
        index=False,
        encoding="utf-8-sig"
    )

    save_sensor_data(raw, processed)

    return processed


def get_data():
    """Завантаження або створення даних."""

    processed_path = (
        DATA_DIR / "processed_measurements.csv"
    )

    raw_path = (
        DATA_DIR / "raw_measurements.csv"
    )

    if not processed_path.exists():
        return run_simulation()

    df = load_processed_data()

    if not DB_PATH.exists():

        if raw_path.exists():

            raw = pd.read_csv(raw_path)

            save_sensor_data(raw, df)

        else:
            return run_simulation()

    return df


def format_number(value, digits=2):
    """Форматування числових показників."""

    if pd.isna(value):
        return "Н/Д"

    return f"{value:.{digits}f}"


def show_chart(figure):
    """Відображення інтерактивного графіка."""

    st.plotly_chart(
        figure,
        use_container_width=True
    )


with st.sidebar:

    st.title("🚚 ColdChain")

    st.caption(
        "Система моніторингу холодового ланцюга"
    )

    st.divider()

    page = st.radio(
        "Навігація",
        [
            "Головна панель",
            "Моніторинг транспорту",
            "Периферійна обробка",
            "Аналітика",
            "База даних",
            "Стиснення даних",
            "Хмарна синхронізація"
        ]
    )

    st.divider()

    st.subheader("Параметри моделювання")

    hours = st.selectbox(
        "Тривалість симуляції",
        options=[12, 24, 48, 72],
        index=1,
        format_func=lambda x: f"{x} год."
    )

    seed = st.number_input(
        "Початкове значення генератора",
        min_value=0,
        max_value=999999,
        value=42,
        step=1
    )

    if st.button(
        "Запустити нову симуляцію",
        type="primary",
        use_container_width=True
    ):

        with st.spinner(
            "Генерування та обробка даних..."
        ):

            run_simulation(
                hours=int(hours),
                seed=int(seed)
            )

        st.session_state.pop("compression_results", None)
        st.session_state.pop("best_algorithm", None)
        st.session_state.pop("cloud_package", None)
        st.success("Симуляцію завершено!")
        st.session_state.pop("firebase_result", None)
        st.session_state.pop("firebase_downloaded", None)

    st.divider()

    st.caption(
        "ColdChain Monitor | IoT & Edge Computing"
    )

    st.caption(
        "Навчальний програмний прототип"
    )


df = get_data()

kpis = calculate_kpis(df)


if page == "Головна панель":

    st.title("Головна панель")

    st.caption(
        "Оперативний огляд стану холодового "
        "ланцюга та транспортних засобів"
    )

    st.info(
        "Дані сформовано шляхом програмного "
        "моделювання роботи IoT-сенсорів."
    )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Транспортні засоби",
        kpis["vehicles"]
    )

    col2.metric(
        "Середня температура",
        f"{format_number(kpis['avg_temperature'])} °C"
    )

    col3.metric(
        "Середня вологість",
        f"{format_number(kpis['avg_humidity'])} %"
    )

    col4.metric(
        "Стабільність температури",
        f"{format_number(kpis['stability'])} %"
    )

    col5, col6, col7, col8 = st.columns(4)

    col5.metric(
        "Записи телеметрії",
        kpis["records"]
    )

    col6.metric(
        "Записи з порушеннями",
        kpis["alert_records"]
    )

    col7.metric(
        "Температурні порушення",
        f"{kpis['violation_minutes']} хв"
    )

    col8.metric(
        "Повнота температурних даних",
        f"{kpis['temperature_coverage']} %"
    )

    st.divider()

    st.subheader("Стан транспортних засобів")

    latest = (
        df.sort_values("timestamp")
        .groupby("vehicle_id")
        .tail(1)
    )

    latest_table = latest[[
        "vehicle_id",
        "temperature",
        "humidity",
        "vibration",
        "door_open",
        "status"
    ]].copy()

    latest_table["door_open"] = (
        latest_table["door_open"].map({
            0: "Закриті",
            1: "Відкриті"
        })
    )

    latest_table = latest_table.rename(
        columns={
            "vehicle_id": "Автомобіль",
            "temperature": "Температура, °C",
            "humidity": "Вологість, %",
            "vibration": "Вібрація, м/с²",
            "door_open": "Двері",
            "status": "Стан"
        }
    )

    st.dataframe(
        latest_table,
        use_container_width=True,
        hide_index=True
    )

    show_chart(
        temperature_chart(df)
    )

    left, right = st.columns(2)

    with left:

        show_chart(
            stability_chart(df)
        )

    with right:

        show_chart(
            alerts_chart(df)
        )

    st.caption(
        f"Період даних: "
        f"{df['timestamp'].min():%d.%m.%Y %H:%M}"
        f" — "
        f"{df['timestamp'].max():%d.%m.%Y %H:%M}"
    )


elif page == "Моніторинг транспорту":

    st.title("Моніторинг транспорту")

    st.caption(
        "Детальний аналіз умов "
        "транспортування вантажу"
    )

    vehicle_id = st.selectbox(
        "Оберіть транспортний засіб",
        sorted(df["vehicle_id"].unique())
    )

    selected = df[
        df["vehicle_id"] == vehicle_id
    ].sort_values("timestamp")

    latest = selected.iloc[-1]

    st.subheader(
        f"Транспортний засіб {vehicle_id}"
    )

    if latest["status"] == "Норма":

        st.success(
            "Стан за останнім вимірюванням: норма"
        )

    else:

        st.warning(
            f"Стан за останнім вимірюванням: "
            f"{latest['status']}"
        )

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Температура",
        f"{format_number(latest['temperature'])} °C"
    )

    col2.metric(
        "Вологість",
        f"{format_number(latest['humidity'])} %"
    )

    col3.metric(
        "Вібрація",
        f"{format_number(latest['vibration'])} м/с²"
    )

    col4.metric(
        "Двері",
        "Відкриті"
        if latest["door_open"] == 1
        else "Закриті"
    )

    tab1, tab2, tab3, tab4 = st.tabs([
        "Температура",
        "Вологість",
        "Вібрація",
        "Телеметрія"
    ])

    with tab1:

        show_chart(
            temperature_chart(selected)
        )

    with tab2:

        show_chart(
            humidity_chart(selected)
        )

    with tab3:

        show_chart(
            vibration_chart(selected)
        )

    with tab4:

        st.dataframe(
            selected[[
                "timestamp",
                "temperature",
                "humidity",
                "vibration",
                "door_open",
                "status"
            ]],
            hide_index=True,
            use_container_width=True
        )

    st.subheader("Історія порушень")

    events = pd.concat([
        detect_incidents(selected, column)
        for column in ALERT_NAMES
    ], ignore_index=True)

    if events.empty:

        st.info(
            "У вибраному періоді "
            "порушень не виявлено."
        )

    else:

        st.dataframe(
            events.sort_values(
                "Початок",
                ascending=False
            ),
            hide_index=True,
            use_container_width=True
        )


elif page == "Периферійна обробка":

    st.title("Периферійна обробка даних")

    st.caption(
        "Edge Computing: валідація, "
        "інтерполяція та фільтрація"
    )

    quality = data_quality_summary(df)

    col1, col2, col3, col4 = st.columns(4)

    col1.metric(
        "Початкові пропуски",
        int(quality["Пропуски до"].sum())
    )

    col2.metric(
        "Відновлено значень",
        int(quality["Відновлено"].sum())
    )

    col3.metric(
        "Відфільтровано значень",
        int(quality["Відфільтровано"].sum())
    )

    col4.metric(
        "Залишкові пропуски",
        int(quality["Пропуски після"].sum())
    )

    st.subheader("Оцінювання якості даних")

    st.dataframe(
        quality,
        use_container_width=True,
        hide_index=True
    )

    st.subheader(
        "Порівняння вихідних та оброблених даних"
    )

    left, right = st.columns(2)

    with left:

        vehicle_id = st.selectbox(
            "Транспортний засіб",
            sorted(df["vehicle_id"].unique()),
            index=1
        )

    with right:

        sensor = st.selectbox(
            "Сенсор",
            [
                "temperature",
                "humidity",
                "vibration"
            ],
            format_func=lambda x: {
                "temperature": "Температура",
                "humidity": "Вологість",
                "vibration": "Вібрація"
            }[x]
        )

    show_chart(
        filtering_chart(
            df,
            vehicle_id=vehicle_id,
            sensor=sensor
        )
    )

    st.subheader("Скориговані вимірювання")

    corrected = df[
        (df["vehicle_id"] == vehicle_id)
        & (
            df[f"{sensor}_filtered"]
            | df[f"{sensor}_interpolated"]
        )
    ]

    st.dataframe(
        corrected[[
            "timestamp",
            f"{sensor}_raw",
            sensor,
            f"{sensor}_filtered",
            f"{sensor}_interpolated"
        ]],
        use_container_width=True,
        hide_index=True
    )

    st.info(
        "Тривалі фізичні відхилення не повинні "
        "автоматично усуватися як вимірювальний шум. "
        "Для коригування використовуються "
        "ознаки ізольованих відхилень."
    )


elif page == "Аналітика":

    st.title("Аналітика холодового ланцюга")

    st.caption(
        "Статистичне дослідження умов "
        "транспортування та стану вантажів"
    )

    st.subheader(
        "Порівняльна статистика автомобілів"
    )

    summary = vehicle_summary(df)

    st.dataframe(
        summary,
        use_container_width=True,
        hide_index=True
    )

    left, right = st.columns(2)

    with left:

        show_chart(
            correlation_chart(df)
        )

    with right:

        show_chart(
            door_temperature_chart(df)
        )

    left, right = st.columns(2)

    with left:

        show_chart(
            stability_chart(df)
        )

    with right:

        show_chart(
            alerts_chart(df)
        )

    st.subheader(
        "Аналіз зареєстрованих інцидентів"
    )

    alert_type = st.selectbox(
        "Тип порушення",
        list(ALERT_NAMES.keys()),
        format_func=lambda x: ALERT_NAMES[x]
    )

    incidents = detect_incidents(
        df,
        alert_column=alert_type
    )

    c1, c2 = st.columns(2)

    c1.metric(
        "Кількість інцидентів",
        len(incidents)
    )

    c2.metric(
        "Сумарна тривалість",
        f"{int(incidents['Тривалість, хв'].sum())} хв"
    )

    st.dataframe(
        incidents,
        use_container_width=True,
        hide_index=True
    )

    st.download_button(
        label="Завантажити статистичний звіт CSV",
        data=summary.to_csv(
            index=False
        ).encode("utf-8-sig"),
        file_name="coldchain_statistics.csv",
        mime="text/csv"
    )

    st.caption(
        "Тривалість інцидентів оцінюється "
        "за кількістю послідовних вимірювань."
    )


elif page == "База даних":

    st.title("Локальна база даних SQLite")

    st.caption(
        "Реляційне зберігання та контроль "
        "цілісності сенсорної інформації"
    )

    init_database()

    integrity, fk_errors = verify_database()

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Таблиці",
        len(get_database_statistics())
    )

    col2.metric(
        "Цілісність",
        integrity
    )

    col3.metric(
        "Помилки зовнішніх ключів",
        len(fk_errors)
    )

    st.subheader("Структура бази даних")

    st.dataframe(
        get_database_statistics(),
        hide_index=True,
        use_container_width=True
    )

    st.subheader("Перегляд записів")

    table = st.selectbox(
        "Оберіть таблицю",
        [
            "vehicles",
            "shipments",
            "sensors",
            "raw_measurements",
            "clean_measurements",
            "alerts",
            "compression_results"
        ]
    )

    limit = st.select_slider(
        "Кількість записів",
        options=[10, 50, 100, 500, 1000],
        value=50
    )

    records = read_query(
        f"SELECT * FROM {table} LIMIT ?",
        params=(limit,)
    )

    st.dataframe(
        records,
        use_container_width=True,
        hide_index=True
    )

    st.subheader(
        "Температурна статистика на основі SQL"
    )

    sql = """
        SELECT
            s.vehicle_id AS vehicle,
            COUNT(c.value) AS measurements,
            ROUND(AVG(c.value), 2) AS average,
            ROUND(MIN(c.value), 2) AS minimum,
            ROUND(MAX(c.value), 2) AS maximum
        FROM clean_measurements c
        JOIN raw_measurements r
            ON c.measurement_id = r.measurement_id
        JOIN sensors s
            ON r.sensor_id = s.sensor_id
        WHERE s.sensor_type = 'temperature'
        GROUP BY s.vehicle_id
        ORDER BY s.vehicle_id
    """

    st.code(
        sql,
        language="sql"
    )

    st.dataframe(
        read_query(sql),
        use_container_width=True,
        hide_index=True
    )

elif page == "Стиснення даних":

    st.title("Стиснення IoT-даних")

    st.caption(
        "Експериментальне порівняння алгоритмів "
        "gzip, zlib та bzip2"
    )

    st.info(
        "Усі алгоритми забезпечують стиснення "
        "без втрати інформації. Для порівняння "
        "використовується однаковий JSON-пакет."
    )

    repeats = st.selectbox(
        "Кількість повторень експерименту",
        options=[5, 10, 20],
        index=1
    )

    if st.button(
        "Провести експеримент",
        type="primary"
    ):

        with st.spinner(
            "Виконується стиснення даних..."
        ):

            results, best, package = (
                run_compression_experiment(
                    df,
                    repeats=repeats
                )
            )

            st.session_state[
                "compression_results"
            ] = results

            st.session_state[
                "best_algorithm"
            ] = best

            st.session_state[
                "cloud_package"
            ] = package

        st.success(
            "Експеримент успішно завершено!"
        )

    if "compression_results" in st.session_state:

        results = st.session_state[
            "compression_results"
        ]

        best = st.session_state[
            "best_algorithm"
        ]

        package = st.session_state[
            "cloud_package"
        ]

        best_row = results[
            results["algorithm"] == best
        ].iloc[0]

        col1, col2, col3, col4 = st.columns(4)

        col1.metric(
            "Початковий обсяг",
            f"{package['original_size'] / 1024:.2f} КіБ"
        )

        col2.metric(
            "Стиснений обсяг",
            f"{package['compressed_size'] / 1024:.2f} КіБ"
        )

        col3.metric(
            "Економія обсягу",
            f"{best_row['savings_percent']:.2f}%"
        )

        col4.metric(
            "Оптимальний алгоритм",
            best
        )

        st.subheader(
            "Порівняльна таблиця результатів"
        )

        display_results = results.rename(
            columns={
                "algorithm": "Алгоритм",
                "original_size": "Початковий розмір, Б",
                "compressed_size": "Стиснений розмір, Б",
                "compression_time": "Стиснення, мс",
                "decompression_time": "Відновлення, мс",
                "compression_ratio": "Коефіцієнт",
                "savings_percent": "Економія, %",
                "integrity": "Цілісність"
            }
        )

        st.dataframe(
            display_results.round(3),
            use_container_width=True,
            hide_index=True
        )

        left, right = st.columns(2)

        with left:

            show_chart(
                compression_size_chart(results)
            )

        with right:

            show_chart(
                compression_time_chart(results)
            )

        show_chart(
            compression_savings_chart(results)
        )

        st.subheader(
            "Підготовка пакета для Firebase"
        )

        st.success(
            "Цілісність відновлених даних "
            "успішно перевірено."
        )

        st.write(
            "Обраний алгоритм:",
            best
        )

        st.write(
            "Розмір після кодування Base64:",
            package["base64_size"],
            "байт"
        )

        st.write(
            "Контрольна сума SHA-256:"
        )

        st.code(
            package["sha256"],
            language="text"
        )

        st.download_button(
            "Завантажити результати експерименту",
            data=results.to_csv(
                index=False
            ).encode("utf-8-sig"),
            file_name="compression_results.csv",
            mime="text/csv"
        )

        st.caption(
            "Оптимальний алгоритм обирається "
            "за мінімальним розміром стиснених даних. "
            "Швидкодія оцінюється окремо."
        )

    else:

        st.warning(
            "Для отримання результатів "
            "запустіть експеримент."
        )

elif page == "Хмарна синхронізація":

    st.title("Хмарна синхронізація")

    st.caption(
        "Інтеграція ColdChain Monitor "
        "з Firebase Realtime Database"
    )

    st.info(
        "Система виконує стиснення сенсорних "
        "даних, передавання до хмарної бази, "
        "зворотне завантаження та перевірку "
        "цілісності інформації."
    )

    st.subheader("Керування синхронізацією")

    left, right = st.columns(2)

    with left:

        upload_button = st.button(
            "Передати дані у Firebase",
            type="primary",
            width="stretch"
        )

    with right:

        download_button = st.button(
            "Завантажити дані з Firebase",
            width="stretch"
        )

    if upload_button:

        st.session_state.pop(
            "firebase_result", None
        )

        st.session_state.pop(
            "firebase_downloaded", None
        )

        try:

            with st.spinner(
                "Виконується хмарна синхронізація..."
            ):

                result = synchronize_data(
                    df,
                    repeats=10
                )

                st.session_state[
                    "firebase_result"
                ] = result

            st.success(
                "Дані успішно передано до Firebase. "
                "Зворотне завантаження та перевірку "
                "цілісності виконано."
            )

        except Exception as error:

            st.error(
                f"Помилка синхронізації: {error}"
            )

    if "firebase_result" in st.session_state:

        result = st.session_state[
            "firebase_result"
        ]

        st.subheader(
            "Результати хмарної синхронізації"
        )

        col1, col2, col3, col4 = st.columns(4)

        col1.metric(
            "Передано записів",
            result["record_count"]
        )

        col2.metric(
            "Алгоритм стиснення",
            result["algorithm"]
        )

        col3.metric(
            "Початковий обсяг",
            f"{result['original_size'] / 1024:.2f} КіБ"
        )

        col4.metric(
            "Стиснений обсяг",
            f"{result['compressed_size'] / 1024:.2f} КіБ"
        )

        savings = (
            1 - result["compressed_size"]
            / result["original_size"]
        ) * 100

        cloud_savings = (
            1 - result["base64_size"]
            / result["original_size"]
        ) * 100

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Ефективність стиснення",
            f"{savings:.2f}%"
        )

        col2.metric(
            "Обсяг Base64",
            f"{result['base64_size'] / 1024:.2f} КіБ"
        )

        col3.metric(
            "Економія після Base64",
            f"{cloud_savings:.2f}%"
        )

        st.subheader("Параметри хмарного пакета")

        metadata = pd.DataFrame({
            "Параметр": [
                "Шлях до даних",
                "Час синхронізації (UTC)",
                "Алгоритм стиснення",
                "Кодування",
                "Цілісність даних"
            ],

            "Значення": [
                result["database_path"],
                result["uploaded_at"],
                result["algorithm"],
                "Base64",
                "Підтверджено"
            ]
        })

        st.dataframe(
            metadata,
            hide_index=True,
            width="stretch"
        )

        st.write("Контрольна сума SHA-256:")

        st.code(
            result["sha256"],
            language="text"
        )

        st.success(
            "Контрольна сума SHA-256 збігається. "
            "Дані відновлено без втрат."
        )

    if download_button:

        st.session_state.pop(
            "firebase_downloaded", None
        )

        try:

            with st.spinner(
                "Завантаження даних із Firebase..."
            ):

                package = download_package()

                restored = restore_cloud_package(
                    package
                )

                cloud_df = pd.DataFrame(
                    restored["records"]
                )

                if len(cloud_df) != restored["record_count"]:
                    raise ValueError(
                        "Кількість записів не збігається."
                    )

                cloud_df["timestamp"] = pd.to_datetime(
                    cloud_df["timestamp"]
                )

                st.session_state[
                    "firebase_downloaded"
                ] = cloud_df

            st.success(
                "Дані успішно завантажено "
                "та розпаковано."
            )

        except Exception as error:

            st.error(
                f"Помилка завантаження: {error}"
            )

    if "firebase_downloaded" in st.session_state:

        cloud_df = st.session_state[
            "firebase_downloaded"
        ]

        st.divider()

        st.subheader(
            "Дані, отримані з хмарного середовища"
        )

        col1, col2, col3 = st.columns(3)

        col1.metric(
            "Отримано записів",
            len(cloud_df)
        )

        col2.metric(
            "Транспортні засоби",
            cloud_df["vehicle_id"].nunique()
        )

        col3.metric(
            "Середня температура",
            f"{cloud_df['temperature'].mean():.2f} °C"
        )

        st.dataframe(
            cloud_df,
            hide_index=True,
            width="stretch"
        )

        show_chart(
            temperature_chart(cloud_df)
        )

        st.download_button(
            "Завантажити відновлені дані CSV",

            data=cloud_df.to_csv(
                index=False
            ).encode("utf-8-sig"),

            file_name="firebase_measurements.csv",

            mime="text/csv"
        )

    st.caption(
        "Хмарне середовище зберігає останній "
        "синхронізований пакет сенсорних даних. "
        "Доступ здійснюється через Firebase Admin SDK."
    )


st.divider()

st.caption(
    "ColdChain Monitor — програмне моделювання "
    "IoT-системи моніторингу холодового ланцюга. "
    "Усі сенсорні дані є синтетичними."
)
