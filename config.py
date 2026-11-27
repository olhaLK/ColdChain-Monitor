from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "coldchain.db"

DATA_DIR.mkdir(parents=True, exist_ok=True)

RANDOM_SEED = 42
VEHICLE_COUNT = 5
SIMULATION_HOURS = 24
MEASUREMENT_INTERVAL_MIN = 5

TEMP_MIN = 2.0
TEMP_MAX = 8.0

HUMIDITY_MIN = 50.0
HUMIDITY_MAX = 80.0

VIBRATION_MAX = 3.0
DOOR_OPEN_MAX_MIN = 15

MISSING_RATE = 0.03
NOISE_RATE = 0.05

VEHICLES = [
    {
        "vehicle_id": f"TR-{i:03d}",
        "name": f"Рефрижератор {i}",
        "cargo_type": "Охолоджена продукція"
    }
    for i in range(1, VEHICLE_COUNT + 1)
]

FIREBASE_DATABASE_URL = "https://coldchain-monitor-d3f57-default-rtdb.europe-west1.firebasedatabase.app/"

FIREBASE_CREDENTIALS_PATH = (
    BASE_DIR / "credentials" / "serviceAccountKey.json"
)

FIREBASE_DATA_PATH = "coldchain/latest"