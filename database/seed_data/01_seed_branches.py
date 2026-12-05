
import os
import random
from datetime import date, timedelta

import oracledb
from faker import Faker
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
    raise RuntimeError(
        "Database password not found. "
        "Set ORACLE_PASSWORD or DB_PASSWORD in your .env file."
    )

fake = Faker()
Faker.seed(2026)
random.seed(2026)

# --------------------------------------------------
# 2. Branch Distribution
# --------------------------------------------------

branch_plan = {
    "Dhaka": 7,
    "Chattogram": 3,
    "Savar": 2,
    "Gazipur": 2,
    "Narayanganj": 1,
    "Sylhet": 1,
    "Rajshahi": 1,
    "Khulna": 1,
    "Cumilla": 1,
    "Rangpur": 1,
}

# --------------------------------------------------
# 3. Generate Synthetic Branch Records
# --------------------------------------------------

branches = []
branch_number = 1

for city, count in branch_plan.items():

    for index in range(1, count + 1):

        branch_code = f"BR-{branch_number:03d}"

        branch_name = (
            f"{city} "
            f"{['Central', 'Main', 'North', 'South', 'East', 'West', 'City'][index - 1]}"
            f" Branch"
        )

        opening_date = fake.date_between_dates(
            date_start=date(2020, 1, 1),
            date_end=date(2026, 12, 31)
        )

        phone = "+8801" + "".join(
            str(random.randint(0, 9)) for _ in range(9)
        )

        address = fake.street_address()

        branches.append({
            "branch_code": branch_code,
            "branch_name": branch_name,
            "city": city,
            "address": address,
            "phone": phone,
            "opening_date": opening_date,
            "branch_status": "ACTIVE",
        })

        branch_number += 1

# --------------------------------------------------
# 4. Database Insertion
# --------------------------------------------------

connection = None

try:
    connection = oracledb.connect(
        user=DB_USER,
        password=DB_PASSWORD,
        dsn=DB_DSN
    )

    cursor = connection.cursor()

    # Prevent accidental duplicate execution
    cursor.execute("SELECT COUNT(*) FROM BRANCHES")
    existing_count = cursor.fetchone()[0]

    if existing_count > 0:
        raise RuntimeError(
            f"BRANCHES already contains {existing_count} records. "
            "Seed insertion cancelled."
        )

    insert_sql = """
        INSERT INTO BRANCHES (
            BRANCH_CODE,
            BRANCH_NAME,
            CITY,
            ADDRESS,
            PHONE,
            OPENING_DATE,
            BRANCH_STATUS
        )
        VALUES (
            :branch_code,
            :branch_name,
            :city,
            :address,
            :phone,
            :opening_date,
            :branch_status
        )
    """

    cursor.executemany(insert_sql, branches)

    connection.commit()

    print("\nBRANCH SEEDING SUCCESSFUL")
    print("-------------------------")
    print(f"Inserted branches: {len(branches)}")

    # --------------------------------------------------
    # 5. Verification
    # --------------------------------------------------

    cursor.execute("""
        SELECT CITY, COUNT(*) AS TOTAL_BRANCHES
        FROM BRANCHES
        GROUP BY CITY
        ORDER BY CITY
    """)

    print("\nBRANCH DISTRIBUTION")
    print("-------------------------")

    for city, total in cursor.fetchall():
        print(f"{city:<18} {total}")

    cursor.execute("SELECT COUNT(*) FROM BRANCHES")
    total = cursor.fetchone()[0]

    print("-------------------------")
    print(f"TOTAL BRANCHES: {total}")

except Exception:
    if connection:
        connection.rollback()
    raise

finally:
    if connection:
        connection.close()
