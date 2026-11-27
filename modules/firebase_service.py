import json
from datetime import datetime, timezone

import firebase_admin
from firebase_admin import credentials, db

from config import (
    DATA_DIR,
    FIREBASE_DATABASE_URL,
    FIREBASE_CREDENTIALS_PATH,
    FIREBASE_DATA_PATH
)

from modules.compression import (
    run_compression_experiment,
    restore_cloud_package
)

from modules.analytics import load_processed_data


def initialize_firebase():
    """Ініціалізація підключення до Firebase."""

    if not FIREBASE_CREDENTIALS_PATH.exists():

        raise FileNotFoundError(
            "Файл ключа Firebase не знайдено: "
            f"{FIREBASE_CREDENTIALS_PATH}"
        )

    try:

        return firebase_admin.get_app()

    except ValueError:

        cred = credentials.Certificate(
            str(FIREBASE_CREDENTIALS_PATH)
        )

        return firebase_admin.initialize_app(
            cred,
            {
                "databaseURL": FIREBASE_DATABASE_URL,
                "httpTimeout": 30
            }
        )


def upload_package(package):
    """Передавання стиснених даних у Firebase."""

    app = initialize_firebase()

    restored = restore_cloud_package(package)

    cloud_data = {
        **package,

        "uploaded_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "record_count": restored["record_count"]
    }

    reference = db.reference(
        FIREBASE_DATA_PATH,
        app=app
    )

    reference.set(cloud_data)

    return cloud_data


def download_package():
    """Завантаження пакета з Firebase."""

    app = initialize_firebase()

    reference = db.reference(
        FIREBASE_DATA_PATH,
        app=app
    )

    package = reference.get()

    if package is None:

        raise ValueError(
            "У Firebase відсутні сенсорні дані."
        )

    return package


def synchronize_data(df, repeats=10):
    """Повний цикл хмарної синхронізації."""

    results, best, package = (
        run_compression_experiment(
            df,
            repeats=repeats
        )
    )

    uploaded = upload_package(package)

    downloaded = download_package()

    restored = restore_cloud_package(
        downloaded
    )

    original = restore_cloud_package(
        package
    )

    if restored != original:

        raise ValueError(
            "Завантажені дані не відповідають "
            "початковому набору."
        )

    if restored["record_count"] != len(df):

        raise ValueError(
            "Кількість записів не збігається."
        )

    output_dir = DATA_DIR / "firebase"

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        output_dir / "downloaded_data.json",
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            restored,
            file,
            ensure_ascii=False,
            indent=2
        )

    return {
        "algorithm": best,

        "original_size": package["original_size"],

        "compressed_size": package["compressed_size"],

        "base64_size": package["base64_size"],

        "record_count": restored["record_count"],

        "uploaded_at": uploaded["uploaded_at"],

        "sha256": package["sha256"],

        "integrity": True,

        "database_path": FIREBASE_DATA_PATH
    }


if __name__ == "__main__":

    print("=" * 65)
    print("ColdChain Monitor — Firebase")
    print("=" * 65)

    try:

        df = load_processed_data()

        print("\nПідключення до Firebase...")

        initialize_firebase()

        print("Ініціалізацію виконано успішно.")

        print("\nСтиснення та передавання даних...")

        result = synchronize_data(df)

        print("\nРЕЗУЛЬТАТИ ХМАРНОЇ СИНХРОНІЗАЦІЇ")
        print("-" * 65)

        print(
            "Алгоритм:",
            result["algorithm"]
        )

        print(
            "Початковий розмір:",
            result["original_size"],
            "байт"
        )

        print(
            "Стиснений розмір:",
            result["compressed_size"],
            "байт"
        )

        print(
            "Розмір Base64:",
            result["base64_size"],
            "байт"
        )

        print(
            "Кількість відновлених записів:",
            result["record_count"]
        )

        print(
            "Шлях у Firebase:",
            result["database_path"]
        )

        print(
            "Час синхронізації:",
            result["uploaded_at"]
        )

        print(
            "SHA-256:",
            result["sha256"]
        )

        print("\nПередавання даних: успішно")
        print("Зворотне завантаження: успішно")
        print("Перевірка цілісності: успішно")

    except Exception as error:

        print(f"\nПомилка: {error}")

        raise SystemExit(1)
