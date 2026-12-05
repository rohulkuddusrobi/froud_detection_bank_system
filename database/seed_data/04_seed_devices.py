
import os
import random
import hashlib
from datetime import date, timedelta

import oracledb
from dotenv import load_dotenv

# --------------------------------------------------
# 1. Configuration
# --------------------------------------------------

load_dotenv()

DB_USER = os.getenv("ORACLE_USER") or os.getenv("DB_USER") or "BANK_FRAUD_USER"
DB_PASSWORD = os.getenv("ORACLE_PASSWORD") or os.getenv("DB_PASSWORD")
DB_DSN = (
    os.getenv("ORACLE_DSN")
    or os.getenv("DB_DSN")
    or "localhost:1521/FREEPDB1"
)

if not DB_PASSWORD:
    raise RuntimeError("Database password not found in .env")

random.seed(2026)

# --------------------------------------------------
# 2. Device Distribution
# --------------------------------------------------

device_plan = {
    "ANDROID_SMARTPHONE": 4400,
    "IPHONE": 1600,
    "LAPTOP": 1600,
    "MACBOOK": 400,
}

os_plan = {
    "ANDROID": 4400,
    "IOS": 1600,
    "WINDOWS_11": 1440,
    "LINUX": 160,
    "MACOS": 400,
}

status_plan = {
    "ACTIVE": 7200,
    "INACTIVE": 560,
    "BLOCKED": 240,
}

registration_year_plan = {
    2023: 800,
    2024: 1600,
    2025: 2400,
    2026: 3200,
}

# --------------------------------------------------
# 3. Generate Exact Distribution Lists
# --------------------------------------------------

device_types = [
    value
    for value, count in device_plan.items()
    for _ in range(count)
]

operating_systems = (
    ["ANDROID"] * 4400
    + ["IOS"] * 1600
    + ["WINDOWS_11"] * 1440
    + ["LINUX"] * 160
    + ["MACOS"] * 400
)

device_statuses = [
    value
    for value, count in status_plan.items()
    for _ in range(count)
]

registration_years = [
    year
    for year, count in registration_year_plan.items()
    for _ in range(count)
]

random.shuffle(device_types)
random.shuffle(device_statuses)
random.shuffle(registration_years)

# --------------------------------------------------
# 4. Create Valid Device Type / OS Pairs
# --------------------------------------------------

device_pairs = (
    [("ANDROID_SMARTPHONE", "ANDROID")] * 4400
    + [("IPHONE", "IOS")] * 1600
    + [("LAPTOP", "WINDOWS_11")] * 1440
    + [("LAPTOP", "LINUX")] * 160
    + [("MACBOOK", "MACOS")] * 400
)

random.shuffle(device_pairs)

# --------------------------------------------------
# 5. Database Connection
# --------------------------------------------------

connection = None

try:
    connection = oracledb.connect(
        user=DB_USER,
        password=DB_PASSWORD,
        dsn=DB_DSN
    )

    cursor = connection.cursor()

    cursor.execute("SELECT COUNT(*) FROM DEVICES")
    existing = cursor.fetchone()[0]

    if existing > 0:
        raise RuntimeError(
            f"DEVICES already contains {existing} records. "
            "Insertion cancelled."
        )

    cursor.execute("""
        SELECT CUSTOMER_ID
        FROM CUSTOMERS
        ORDER BY CUSTOMER_ID
    """)

    customer_ids = [
        row[0] for row in cursor.fetchall()
    ]

    if len(customer_ids) != 5000:
        raise RuntimeError("Expected exactly 5000 customers.")

    # --------------------------------------------------
    # 6. Distribute Devices Across Customers
    # --------------------------------------------------

    # Every customer receives at least one device.
    # Remaining 3000 devices are distributed randomly.
    device_customer_ids = (
        customer_ids
        + random.choices(customer_ids, k=3000)
    )

    random.shuffle(device_customer_ids)

    # --------------------------------------------------
    # 7. Generate Device Records
    # --------------------------------------------------

    devices = []

    for i in range(8000):

        device_type, operating_system = device_pairs[i]

        status = device_statuses[i]

        year = registration_years[i]

        registration_date = date(
            year,
            random.randint(1, 12),
            random.randint(1, 28)
        )

        device_id_text = f"BANK-DEVICE-2026-{i + 1:06d}"

        fingerprint = hashlib.sha256(
            device_id_text.encode("utf-8")
        ).hexdigest()

        device_name = (
            f"{device_type.replace('_', ' ').title()} "
            f"Device {i + 1:04d}"
        )

        devices.append({
            "customer_id": device_customer_ids[i],
            "device_type": device_type,
            "operating_system": operating_system,
            "device_name": device_name,
            "device_fingerprint": fingerprint,
            "registration_date": registration_date,
            "device_status": status,
        })

    # --------------------------------------------------
    # 8. Insert into Oracle
    # --------------------------------------------------

    insert_sql = """
        INSERT INTO DEVICES (
            CUSTOMER_ID,
            DEVICE_TYPE,
            OPERATING_SYSTEM,
            DEVICE_NAME,
            DEVICE_FINGERPRINT,
            REGISTRATION_DATE,
            DEVICE_STATUS
        )
        VALUES (
            :customer_id,
            :device_type,
            :operating_system,
            :device_name,
            :device_fingerprint,
            :registration_date,
            :device_status
        )
    """

    cursor.executemany(insert_sql, devices)

    connection.commit()

    print("\nDEVICE SEEDING SUCCESSFUL")
    print("-------------------------")
    print("Inserted devices:", len(devices))

    # --------------------------------------------------
    # 9. Verify Distributions
    # --------------------------------------------------

    for column in (
        "DEVICE_TYPE",
        "OPERATING_SYSTEM",
        "DEVICE_STATUS"
    ):

        cursor.execute(f"""
            SELECT {column}, COUNT(*)
            FROM DEVICES
            GROUP BY {column}
            ORDER BY {column}
        """)

        print(f"\n{column} DISTRIBUTION")
        print("-------------------------")

        for value, total in cursor.fetchall():
            print(f"{value:<25} {total}")

    cursor.execute("""
        SELECT
            COUNT(*) AS TOTAL_DEVICES,
            COUNT(DISTINCT DEVICE_FINGERPRINT) AS UNIQUE_FINGERPRINTS,
            COUNT(DISTINCT CUSTOMER_ID) AS CUSTOMERS_WITH_DEVICES
        FROM DEVICES
    """)

    total, fingerprints, customer_count = cursor.fetchone()

    print("\nFINAL VERIFICATION")
    print("-------------------------")
    print("Total devices:", total)
    print("Unique fingerprints:", fingerprints)
    print("Customers with devices:", customer_count)

except Exception:
    if connection:
        connection.rollback()
    raise

finally:
    if connection:
        connection.close()
