import gzip
import zlib
import bz2
import json
import base64
import hashlib
import time
import statistics

import pandas as pd
import plotly.express as px

from config import DATA_DIR

from modules.analytics import load_processed_data
from modules.database import get_connection, init_database


COMPRESSION_DIR = DATA_DIR / "compressed"

COMPRESSION_DIR.mkdir(
    parents=True,
    exist_ok=True
)


ALGORITHMS = {
    "gzip": {
        "compress": lambda data: gzip.compress(
            data, compresslevel=9, mtime=0
        ),
        "decompress": gzip.decompress,
        "extension": "gz"
    },

    "zlib": {
        "compress": lambda data: zlib.compress(
            data, level=9
        ),
        "decompress": zlib.decompress,
        "extension": "zlib"
    },

    "bzip2": {
        "compress": lambda data: bz2.compress(
            data, compresslevel=9
        ),
        "decompress": bz2.decompress,
        "extension": "bz2"
    }
}


def prepare_payload(df):
    """Формування оптимізованого JSON-пакета."""

    columns = [
        "timestamp",
        "vehicle_id",
        "cargo_type",
        "temperature",
        "humidity",
        "vibration",
        "door_open",
        "temperature_alert",
        "humidity_alert",
        "vibration_alert",
        "door_alert",
        "has_alert",
        "status"
    ]

    selected = df[columns].copy()

    records = json.loads(
        selected.to_json(
            orient="records",
            date_format="iso",
            force_ascii=False,
            double_precision=3
        )
    )

    payload = {
        "system": "ColdChain Monitor",
        "record_count": len(records),
        "records": records
    }

    return json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":")
    ).encode("utf-8")


def benchmark_compression(data, repeats=10):
    """Експериментальне порівняння алгоритмів."""

    results = []

    original_size = len(data)

    if original_size == 0:
        raise ValueError("Набір даних порожній.")

    if repeats < 1:
        raise ValueError(
            "Кількість повторень має бути не меншою за 1."
        )

    for name, algorithm in ALGORITHMS.items():

        compression_times = []
        decompression_times = []

        compressed_data = None

        for _ in range(repeats):

            start = time.perf_counter()

            compressed_data = algorithm[
                "compress"
            ](data)

            end = time.perf_counter()

            compression_times.append(
                (end - start) * 1000
            )

            start = time.perf_counter()

            restored_data = algorithm[
                "decompress"
            ](compressed_data)

            end = time.perf_counter()

            decompression_times.append(
                (end - start) * 1000
            )

            if restored_data != data:

                raise ValueError(
                    f"Помилка відновлення даних: {name}"
                )

        compressed_size = len(compressed_data)

        ratio = (
            original_size / compressed_size
        )

        savings = (
            1 - compressed_size / original_size
        ) * 100

        compression_time = statistics.mean(
            compression_times
        )

        decompression_time = statistics.mean(
            decompression_times
        )

        file_path = (
            COMPRESSION_DIR
            / f"payload.json.{algorithm['extension']}"
        )

        file_path.write_bytes(
            compressed_data
        )

        results.append({
            "algorithm": name,

            "original_size": original_size,

            "compressed_size": compressed_size,

            "compression_time": compression_time,

            "decompression_time": decompression_time,

            "compression_ratio": ratio,

            "savings_percent": savings,

            "integrity": True
        })

    return pd.DataFrame(results)


def select_best_algorithm(results):
    """Вибір алгоритму за розміром пакета."""

    ordered = results.sort_values(
        [
            "compressed_size",
            "compression_time"
        ]
    )

    return ordered.iloc[0]["algorithm"]


def save_compression_results(results):
    """Збереження результатів у SQLite."""

    init_database()

    columns = [
        "algorithm",
        "original_size",
        "compressed_size",
        "compression_time",
        "decompression_time",
        "compression_ratio",
        "savings_percent"
    ]

    with get_connection() as connection:

        results[columns].to_sql(
            "compression_results",
            connection,
            if_exists="append",
            index=False
        )


def create_cloud_package(data, algorithm_name):
    """Формування пакета для передавання у Firebase."""

    algorithm = ALGORITHMS[algorithm_name]

    compressed = algorithm["compress"](data)

    encoded = base64.b64encode(
        compressed
    ).decode("ascii")

    package = {
        "system": "ColdChain Monitor",

        "algorithm": algorithm_name,

        "encoding": "base64",

        "original_size": len(data),

        "compressed_size": len(compressed),

        "base64_size": len(encoded),

        "sha256": hashlib.sha256(
            data
        ).hexdigest(),

        "data": encoded
    }

    package_path = (
        COMPRESSION_DIR
        / "cloud_package.json"
    )

    with open(
        package_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            package,
            file,
            ensure_ascii=False,
            indent=2
        )

    return package


def restore_cloud_package(package):
    """Відновлення та перевірка хмарного пакета."""

    algorithm_name = package["algorithm"]

    compressed = base64.b64decode(
        package["data"],
        validate=True
    )

    restored = ALGORITHMS[
        algorithm_name
    ]["decompress"](compressed)

    checksum = hashlib.sha256(
        restored
    ).hexdigest()

    if checksum != package["sha256"]:

        raise ValueError(
            "Контрольна сума даних не збігається."
        )

    return json.loads(
        restored.decode("utf-8")
    )


def compression_size_chart(results):
    """Порівняння розмірів після стиснення."""

    fig = px.bar(
        results,
        x="algorithm",
        y="compressed_size",
        color="algorithm",
        text_auto=True,
        title="Порівняння розмірів стиснених даних",
        labels={
            "algorithm": "Алгоритм",
            "compressed_size": "Розмір, байт"
        },
        template="plotly_white"
    )

    fig.update_layout(showlegend=False)

    return fig


def compression_time_chart(results):
    """Порівняння часу стиснення та відновлення."""

    fig = px.bar(
        results,
        x="algorithm",
        y=[
            "compression_time",
            "decompression_time"
        ],
        barmode="group",
        title="Швидкодія алгоритмів стиснення",
        labels={
            "algorithm": "Алгоритм",
            "value": "Час, мс",
            "variable": "Операція"
        },
        template="plotly_white"
    )

    fig.for_each_trace(
        lambda trace: trace.update(
            name={
                "compression_time": "Стиснення",
                "decompression_time": "Відновлення"
            }.get(trace.name, trace.name)
        )
    )

    return fig


def compression_savings_chart(results):
    """Порівняння економії обсягу даних."""

    fig = px.bar(
        results,
        x="algorithm",
        y="savings_percent",
        color="algorithm",
        text_auto=".2f",
        title="Зменшення обсягу даних",
        labels={
            "algorithm": "Алгоритм",
            "savings_percent": "Економія, %"
        },
        template="plotly_white"
    )

    fig.update_layout(showlegend=False)

    return fig


def run_compression_experiment(df, repeats=10):
    """Запуск повного циклу дослідження."""

    payload = prepare_payload(df)

    original_path = (
        COMPRESSION_DIR / "payload.json"
    )

    original_path.write_bytes(payload)

    results = benchmark_compression(
        payload,
        repeats=repeats
    )

    best_algorithm = select_best_algorithm(
        results
    )

    results.to_csv(
        COMPRESSION_DIR
        / "compression_results.csv",
        index=False,
        encoding="utf-8-sig"
    )

    save_compression_results(results)

    package = create_cloud_package(
        payload,
        best_algorithm
    )

    restored = restore_cloud_package(package)

    if restored["record_count"] != len(df):

        raise ValueError(
            "Кількість відновлених записів не збігається."
        )

    return results, best_algorithm, package


if __name__ == "__main__":

    df = load_processed_data()

    results, best, package = (
        run_compression_experiment(df)
    )

    print("=" * 80)
    print("ColdChain Monitor — стиснення даних")
    print("=" * 80)

    print("\nРЕЗУЛЬТАТИ ЕКСПЕРИМЕНТУ")

    print(
        results.round(3).to_string(
            index=False
        )
    )

    print(
        "\nОптимальний алгоритм:",
        best
    )

    print(
        "Початковий розмір:",
        package["original_size"],
        "байт"
    )

    print(
        "Стиснений розмір:",
        package["compressed_size"],
        "байт"
    )

    print(
        "Розмір після Base64:",
        package["base64_size"],
        "байт"
    )

    print(
        "Перевірка відновлення: успішно"
    )

    print(
        "\nРезультати збережено:",
        COMPRESSION_DIR
    )
