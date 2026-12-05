
import os
import random
from datetime import date, timedelta

import oracledb
from faker import Faker
from dotenv import load_dotenv


# ============================================================
# 1. CONFIGURATION
# ============================================================

load_dotenv()

DB_USER = (
    os.getenv("ORACLE_USER")
    or os.getenv("DB_USER")
    or "BANK_FRAUD_USER"
)

DB_PASSWORD = (
    os.getenv("ORACLE_PASSWORD")
    or os.getenv("DB_PASSWORD")
)

DB_DSN = (
    os.getenv("ORACLE_DSN")
    or os.getenv("DB_DSN")
    or "localhost:1521/FREEPDB1"
)

if not DB_PASSWORD:
    raise RuntimeError("Database password not found in .env")


TOTAL_POS = 2000
TOTAL_MERCHANTS_WITH_POS = 800

MIN_POS_PER_MERCHANT = 1
MAX_POS_PER_MERCHANT = 5

START_DATE = date(2020, 1, 1)
END_DATE = date(2026, 12, 31)

status_plan = {
    "ACTIVE": 1800,
    "INACTIVE": 100,
    "MAINTENANCE": 100,
}

random.seed(2026)

fake = Faker()
Faker.seed(2026)


# ============================================================
# 2. HELPER FUNCTIONS
# ============================================================

def generate_random_date():
    """Generate installation date between 2020 and 2026."""

    total_days = (END_DATE - START_DATE).days

    return START_DATE + timedelta(
        days=random.randint(0, total_days)
    )


def generate_pos_location(city, merchant_name):
    """Generate synthetic POS terminal location."""

    return (
        f"{fake.street_address()}, "
        f"{merchant_name}, {city}, Bangladesh"
    )


# ============================================================
# 3. PREPARE STATUS DISTRIBUTION
# ============================================================

statuses = [
    status
    for status, count in status_plan.items()
    for _ in range(count)
]

random.shuffle(statuses)

assert len(statuses) == TOTAL_POS
assert sum(status_plan.values()) == TOTAL_POS


# ============================================================
# 4. DATABASE CONNECTION
# ============================================================

connection = None
cursor = None

try:

    print("\nConnecting to Oracle Database...")

    connection = oracledb.connect(
        user=DB_USER,
        password=DB_PASSWORD,
        dsn=DB_DSN
    )

    cursor = connection.cursor()

    print("Database connection successful!")


    # ========================================================
    # 5. CHECK EXISTING POS DATA
    # ========================================================

    cursor.execute("""
        SELECT COUNT(*)
        FROM POS_TERMINALS
    """)

    existing_count = cursor.fetchone()[0]

    if existing_count > 0:
        raise RuntimeError(
            f"POS_TERMINALS already contains {existing_count} records. "
            "Insertion cancelled to prevent duplicates."
        )


    # ========================================================
    # 6. FETCH ACTIVE MERCHANTS
    # ========================================================

    print("\nFetching active merchants...")

    cursor.execute("""
        SELECT
            MERCHANT_ID,
            MERCHANT_CODE,
            MERCHANT_NAME,
            CITY
        FROM MERCHANTS
        WHERE MERCHANT_STATUS = 'ACTIVE'
        ORDER BY MERCHANT_ID
    """)

    merchants = cursor.fetchall()

    if len(merchants) < TOTAL_MERCHANTS_WITH_POS:
        raise RuntimeError(
            "Not enough active merchants available."
        )

    selected_merchants = random.sample(
        merchants,
        TOTAL_MERCHANTS_WITH_POS
    )

    print("Active merchants available:", len(merchants))
    print("Selected merchants:", len(selected_merchants))


    # ========================================================
    # 7. DISTRIBUTE POS TERMINALS
    # ========================================================

    print("\nDistributing POS terminals...")

    merchant_pos_counts = {
        merchant[0]: MIN_POS_PER_MERCHANT
        for merchant in selected_merchants
    }

    remaining_pos = (
        TOTAL_POS - TOTAL_MERCHANTS_WITH_POS
    )

    while remaining_pos > 0:

        eligible_merchants = [
            merchant_id
            for merchant_id, count in merchant_pos_counts.items()
            if count < MAX_POS_PER_MERCHANT
        ]

        if not eligible_merchants:
            raise RuntimeError(
                "Cannot distribute remaining POS terminals."
            )

        selected_id = random.choice(eligible_merchants)

        merchant_pos_counts[selected_id] += 1

        remaining_pos -= 1


    if sum(merchant_pos_counts.values()) != TOTAL_POS:
        raise RuntimeError("POS allocation total mismatch.")

    if any(
        count < MIN_POS_PER_MERCHANT
        or count > MAX_POS_PER_MERCHANT
        for count in merchant_pos_counts.values()
    ):
        raise RuntimeError("Invalid POS allocation per merchant.")


    # ========================================================
    # 8. GENERATE POS RECORDS
    # ========================================================

    print("\nGenerating POS terminal records...")

    pos_terminals = []

    pos_number = 1

    for merchant_id, merchant_code, merchant_name, city in selected_merchants:

        assigned_count = merchant_pos_counts[merchant_id]

        for terminal_number in range(assigned_count):

            pos = {
                "merchant_id": merchant_id,

                "pos_code": (
                    f"POS-2026-{pos_number:06d}"
                ),

                "pos_location": generate_pos_location(
                    city,
                    merchant_name
                ),

                "pos_status": statuses[pos_number - 1],

                "installation_date": generate_random_date()
            }

            pos_terminals.append(pos)

            pos_number += 1


    print("Generated POS terminals:", len(pos_terminals))


    # ========================================================
    # 9. VALIDATE GENERATED DATA
    # ========================================================

    print("\nValidating generated data...")

    if len(pos_terminals) != TOTAL_POS:
        raise RuntimeError("Incorrect POS terminal count.")

    if len({
        pos["pos_code"] for pos in pos_terminals
    }) != TOTAL_POS:
        raise RuntimeError("Duplicate POS codes found.")

    if len({
        pos["merchant_id"] for pos in pos_terminals
    }) != TOTAL_MERCHANTS_WITH_POS:
        raise RuntimeError("Incorrect merchant coverage.")

    generated_status_distribution = {}

    for pos in pos_terminals:

        status = pos["pos_status"]

        generated_status_distribution[status] = (
            generated_status_distribution.get(status, 0) + 1
        )

        if status not in status_plan:
            raise RuntimeError("Invalid POS status.")

        if not (
            START_DATE
            <= pos["installation_date"]
            <= END_DATE
        ):
            raise RuntimeError("Invalid POS installation date.")

    if generated_status_distribution != status_plan:
        raise RuntimeError("POS status distribution mismatch.")

    if any(
        count < MIN_POS_PER_MERCHANT
        or count > MAX_POS_PER_MERCHANT
        for count in merchant_pos_counts.values()
    ):
        raise RuntimeError("Invalid POS count per merchant.")

    print("Data validation successful!")
    print("Duplicate POS codes: 0")
    print("Selected merchants:", len(selected_merchants))
    print("Minimum POS per merchant:", min(merchant_pos_counts.values()))
    print("Maximum POS per merchant:", max(merchant_pos_counts.values()))
    print("Invalid statuses: 0")
    print("Invalid installation dates: 0")


    # ========================================================
    # 10. INSERT INTO ORACLE
    # ========================================================

    print("\nInserting POS terminals into Oracle...")

    insert_sql = """
        INSERT INTO POS_TERMINALS (
            MERCHANT_ID,
            POS_CODE,
            POS_LOCATION,
            POS_STATUS,
            INSTALLATION_DATE
        )
        VALUES (
            :merchant_id,
            :pos_code,
            :pos_location,
            :pos_status,
            :installation_date
        )
    """

    cursor.executemany(
        insert_sql,
        pos_terminals
    )

    print("Insertion completed. Running database verification...")


    # ========================================================
    # 11. DATABASE VERIFICATION
    # ========================================================

    cursor.execute("""
        SELECT
            COUNT(*),
            COUNT(DISTINCT POS_CODE),
            COUNT(DISTINCT MERCHANT_ID)
        FROM POS_TERMINALS
    """)

    (
        total_count,
        unique_codes,
        merchants_with_pos
    ) = cursor.fetchone()


    # POS status distribution

    cursor.execute("""
        SELECT
            POS_STATUS,
            COUNT(*)
        FROM POS_TERMINALS
        GROUP BY POS_STATUS
    """)

    status_results = cursor.fetchall()

    status_distribution = {
        status: count
        for status, count in status_results
    }


    # POS distribution per merchant

    cursor.execute("""
        SELECT
            MERCHANT_ID,
            COUNT(*)
        FROM POS_TERMINALS
        GROUP BY MERCHANT_ID
    """)

    merchant_results = cursor.fetchall()

    database_merchant_distribution = {
        merchant_id: count
        for merchant_id, count in merchant_results
    }


    # Verify all POS merchants are ACTIVE

    cursor.execute("""
        SELECT COUNT(*)
        FROM POS_TERMINALS P
        JOIN MERCHANTS M
            ON P.MERCHANT_ID = M.MERCHANT_ID
        WHERE M.MERCHANT_STATUS <> 'ACTIVE'
    """)

    inactive_merchant_pos_count = cursor.fetchone()[0]


    # Installation date validation

    cursor.execute("""
        SELECT COUNT(*)
        FROM POS_TERMINALS
        WHERE INSTALLATION_DATE < DATE '2020-01-01'
           OR INSTALLATION_DATE > DATE '2026-12-31'
    """)

    invalid_dates = cursor.fetchone()[0]


    # ========================================================
    # 12. DISPLAY VERIFICATION RESULTS
    # ========================================================

    print("\nPOS STATUS DISTRIBUTION")
    print("--------------------------------")

    for status, count in sorted(status_results):
        print(f"{status:<25} {count}")


    print("\nPOS TERMINAL DISTRIBUTION PER MERCHANT")
    print("--------------------------------")

    allocation_summary = {}

    for count in database_merchant_distribution.values():
        allocation_summary[count] = (
            allocation_summary.get(count, 0) + 1
        )

    for pos_count, merchant_count in sorted(allocation_summary.items()):
        print(
            f"{pos_count} POS per merchant: "
            f"{merchant_count} merchants"
        )


    print("\nFINAL DATABASE VERIFICATION")
    print("--------------------------------")

    print("Total POS terminals:", total_count)
    print("Unique POS codes:", unique_codes)
    print("Merchants with POS:", merchants_with_pos)
    print("Merchants without POS:", len(merchants) - merchants_with_pos)
    print("Minimum POS per merchant:", min(database_merchant_distribution.values()))
    print("Maximum POS per merchant:", max(database_merchant_distribution.values()))
    print("POS assigned to inactive merchants:", inactive_merchant_pos_count)
    print("Invalid installation dates:", invalid_dates)


    # ========================================================
    # 13. FINAL VALIDATION BEFORE COMMIT
    # ========================================================

    verification_passed = (
        total_count == TOTAL_POS
        and unique_codes == TOTAL_POS
        and merchants_with_pos == TOTAL_MERCHANTS_WITH_POS
        and status_distribution == status_plan
        and database_merchant_distribution == merchant_pos_counts
        and all(
            MIN_POS_PER_MERCHANT <= count <= MAX_POS_PER_MERCHANT
            for count in database_merchant_distribution.values()
        )
        and inactive_merchant_pos_count == 0
        and invalid_dates == 0
    )

    if not verification_passed:
        raise RuntimeError(
            "POS database verification failed. "
            "Transaction will be rolled back."
        )


    # ========================================================
    # 14. COMMIT
    # ========================================================

    connection.commit()

    print("\nPOS TERMINAL SEEDING SUCCESSFUL")
    print("--------------------------------")

    print("Inserted POS terminals:", total_count)
    print("Unique POS codes:", unique_codes)
    print("Merchants with POS:", merchants_with_pos)

    print("\nALL POS CHECKS PASSED!")


except Exception:

    if connection:
        connection.rollback()

    print("\nPOS TERMINAL SEEDING FAILED")
    print("Database transaction rolled back.")

    raise


finally:

    if cursor:
        cursor.close()

    if connection:
        connection.close()

    print("\nDatabase connection closed.")
