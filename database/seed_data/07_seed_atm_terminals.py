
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


TOTAL_ATMS = 100
ATMS_PER_BRANCH = 5

START_DATE = date(2020, 1, 1)
END_DATE = date(2026, 12, 31)

status_plan = {
    "ACTIVE": 90,
    "INACTIVE": 5,
    "MAINTENANCE": 5,
}

random.seed(2026)

fake = Faker()
Faker.seed(2026)


# ============================================================
# 2. HELPER FUNCTIONS
# ============================================================

def generate_random_date():
    """Generate an installation date between 2020 and 2026."""

    total_days = (END_DATE - START_DATE).days

    return START_DATE + timedelta(
        days=random.randint(0, total_days)
    )


def generate_atm_location(city, branch_name):
    """Generate a synthetic ATM location."""

    return (
        f"{fake.street_address()}, "
        f"{branch_name}, {city}, Bangladesh"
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

assert len(statuses) == TOTAL_ATMS
assert sum(status_plan.values()) == TOTAL_ATMS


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
    # 5. CHECK EXISTING DATA
    # ========================================================

    cursor.execute("""
        SELECT COUNT(*)
        FROM ATM_TERMINALS
    """)

    existing_count = cursor.fetchone()[0]

    if existing_count > 0:
        raise RuntimeError(
            f"ATM_TERMINALS already contains {existing_count} records. "
            "Insertion cancelled to prevent duplicates."
        )


    # ========================================================
    # 6. FETCH BRANCHES
    # ========================================================

    print("\nFetching branch records...")

    cursor.execute("""
        SELECT
            BRANCH_ID,
            BRANCH_CODE,
            BRANCH_NAME,
            CITY
        FROM BRANCHES
        ORDER BY BRANCH_ID
    """)

    branches = cursor.fetchall()

    if len(branches) != 20:
        raise RuntimeError(
            f"Expected 20 branches, found {len(branches)}."
        )

    print("Branches found:", len(branches))


    # ========================================================
    # 7. GENERATE ATM RECORDS
    # ========================================================

    print("\nGenerating ATM terminal records...")

    atms = []

    atm_number = 1

    for branch_id, branch_code, branch_name, city in branches:

        for _ in range(ATMS_PER_BRANCH):

            atm = {
                "branch_id": branch_id,

                "atm_code": (
                    f"ATM-2026-{atm_number:06d}"
                ),

                "atm_location": generate_atm_location(
                    city,
                    branch_name
                ),

                "atm_status": statuses[atm_number - 1],

                "installation_date": generate_random_date()
            }

            atms.append(atm)

            atm_number += 1


    print("Generated ATMs:", len(atms))


    # ========================================================
    # 8. VALIDATE GENERATED DATA
    # ========================================================

    print("\nValidating generated data...")

    if len(atms) != TOTAL_ATMS:
        raise RuntimeError("Incorrect ATM count.")

    if len({
        atm["atm_code"] for atm in atms
    }) != TOTAL_ATMS:
        raise RuntimeError("Duplicate ATM codes found.")

    if any(
        atm["atm_status"] not in status_plan
        for atm in atms
    ):
        raise RuntimeError("Invalid ATM status found.")

    if any(
        not (
            START_DATE
            <= atm["installation_date"]
            <= END_DATE
        )
        for atm in atms
    ):
        raise RuntimeError("Invalid ATM installation date.")

    branch_distribution = {}

    for atm in atms:
        branch_id = atm["branch_id"]

        branch_distribution[branch_id] = (
            branch_distribution.get(branch_id, 0) + 1
        )

    if len(branch_distribution) != 20:
        raise RuntimeError("Incorrect branch coverage.")

    if any(
        count != ATMS_PER_BRANCH
        for count in branch_distribution.values()
    ):
        raise RuntimeError("Each branch must have exactly 5 ATMs.")

    generated_status_distribution = {}

    for atm in atms:
        status = atm["atm_status"]

        generated_status_distribution[status] = (
            generated_status_distribution.get(status, 0) + 1
        )

    if generated_status_distribution != status_plan:
        raise RuntimeError("ATM status distribution mismatch.")

    print("Data validation successful!")
    print("Duplicate ATM codes: 0")
    print("Invalid ATM statuses: 0")
    print("Invalid installation dates: 0")
    print("Branches with exactly 5 ATMs: 20")


    # ========================================================
    # 9. INSERT INTO ORACLE
    # ========================================================

    print("\nInserting ATM terminals into Oracle...")

    insert_sql = """
        INSERT INTO ATM_TERMINALS (
            BRANCH_ID,
            ATM_CODE,
            ATM_LOCATION,
            ATM_STATUS,
            INSTALLATION_DATE
        )
        VALUES (
            :branch_id,
            :atm_code,
            :atm_location,
            :atm_status,
            :installation_date
        )
    """

    cursor.executemany(
        insert_sql,
        atms
    )

    print("Insertion completed. Running database verification...")


    # ========================================================
    # 10. DATABASE VERIFICATION
    # ========================================================

    cursor.execute("""
        SELECT
            COUNT(*),
            COUNT(DISTINCT ATM_CODE),
            COUNT(DISTINCT BRANCH_ID)
        FROM ATM_TERMINALS
    """)

    (
        total_count,
        unique_codes,
        branch_count
    ) = cursor.fetchone()


    # Status distribution

    cursor.execute("""
        SELECT
            ATM_STATUS,
            COUNT(*)
        FROM ATM_TERMINALS
        GROUP BY ATM_STATUS
    """)

    status_results = cursor.fetchall()

    status_distribution = {
        status: count
        for status, count in status_results
    }


    # Branch distribution

    cursor.execute("""
        SELECT
            BRANCH_ID,
            COUNT(*)
        FROM ATM_TERMINALS
        GROUP BY BRANCH_ID
    """)

    branch_results = cursor.fetchall()

    database_branch_distribution = {
        branch_id: count
        for branch_id, count in branch_results
    }


    # Installation date validation

    cursor.execute("""
        SELECT COUNT(*)
        FROM ATM_TERMINALS
        WHERE INSTALLATION_DATE < DATE '2020-01-01'
           OR INSTALLATION_DATE > DATE '2026-12-31'
    """)

    invalid_dates = cursor.fetchone()[0]


    # ========================================================
    # 11. DISPLAY VERIFICATION RESULTS
    # ========================================================

    print("\nATM STATUS DISTRIBUTION")
    print("--------------------------------")

    for status, count in sorted(status_results):
        print(f"{status:<25} {count}")


    print("\nATM BRANCH DISTRIBUTION")
    print("--------------------------------")

    for branch_id, count in sorted(branch_results):
        print(f"Branch ID {branch_id:<16} {count}")


    print("\nFINAL DATABASE VERIFICATION")
    print("--------------------------------")

    print("Total ATMs:", total_count)
    print("Unique ATM codes:", unique_codes)
    print("Branches covered:", branch_count)
    print("Branches with exactly 5 ATMs:",
          sum(
              1 for count in database_branch_distribution.values()
              if count == ATMS_PER_BRANCH
          )
    )
    print("Invalid installation dates:", invalid_dates)


    # ========================================================
    # 12. FINAL VALIDATION BEFORE COMMIT
    # ========================================================

    verification_passed = (
        total_count == TOTAL_ATMS
        and unique_codes == TOTAL_ATMS
        and branch_count == 20
        and status_distribution == status_plan
        and database_branch_distribution == branch_distribution
        and all(
            count == ATMS_PER_BRANCH
            for count in database_branch_distribution.values()
        )
        and invalid_dates == 0
    )

    if not verification_passed:
        raise RuntimeError(
            "ATM database verification failed. "
            "Transaction will be rolled back."
        )


    # ========================================================
    # 13. COMMIT
    # ========================================================

    connection.commit()

    print("\nATM TERMINAL SEEDING SUCCESSFUL")
    print("--------------------------------")

    print("Inserted ATMs:", total_count)
    print("Unique ATM codes:", unique_codes)
    print("Branches covered:", branch_count)

    print("\nALL ATM CHECKS PASSED!")


except Exception:

    if connection:
        connection.rollback()

    print("\nATM TERMINAL SEEDING FAILED")
    print("Database transaction rolled back.")

    raise


finally:

    if cursor:
        cursor.close()

    if connection:
        connection.close()

    print("\nDatabase connection closed.")
