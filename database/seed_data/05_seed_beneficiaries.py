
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


TOTAL_BENEFICIARIES = 10000

ACTIVE_COUNT = 9000
INACTIVE_COUNT = 1000

START_DATE = date(2020, 1, 1)
END_DATE = date(2026, 12, 31)

MAX_ATTEMPTS = 500000

random.seed(2026)

fake = Faker()
Faker.seed(2026)


# ============================================================
# 2. HELPER FUNCTIONS
# ============================================================

def generate_random_date():
    """Generate a random date between 2020 and 2026."""

    total_days = (END_DATE - START_DATE).days

    return START_DATE + timedelta(
        days=random.randint(0, total_days)
    )


def generate_nickname():
    """Generate a synthetic beneficiary nickname."""

    return fake.word().title()


# ============================================================
# 3. DATABASE CONNECTION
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
    # 4. CHECK EXISTING BENEFICIARY DATA
    # ========================================================

    cursor.execute("""
        SELECT COUNT(*)
        FROM BENEFICIARIES
    """)

    existing_count = cursor.fetchone()[0]

    if existing_count > 0:

        raise RuntimeError(
            f"BENEFICIARIES already contains {existing_count} records. "
            "Insertion cancelled to prevent duplicates."
        )


    # ========================================================
    # 5. FETCH CUSTOMERS
    # ========================================================

    cursor.execute("""
        SELECT CUSTOMER_ID
        FROM CUSTOMERS
        ORDER BY CUSTOMER_ID
    """)

    customer_ids = [
        row[0]
        for row in cursor.fetchall()
    ]

    if len(customer_ids) != 5000:

        raise RuntimeError(
            f"Expected 5000 customers, found {len(customer_ids)}."
        )

    print("Customers loaded:", len(customer_ids))


    # ========================================================
    # 6. FETCH ACTIVE ACCOUNTS
    # ========================================================

    cursor.execute("""
        SELECT
            ACCOUNT_ID,
            CUSTOMER_ID
        FROM ACCOUNTS
        WHERE ACCOUNT_STATUS = 'ACTIVE'
        ORDER BY ACCOUNT_ID
    """)

    accounts = cursor.fetchall()

    if not accounts:

        raise RuntimeError(
            "No active accounts found."
        )


    # Map: Customer ID -> List of Account IDs

    accounts_by_customer = {}

    # Map: Account ID -> Actual Owner Customer ID

    account_owner_lookup = {}

    for account_id, owner_customer_id in accounts:

        accounts_by_customer.setdefault(
            owner_customer_id, []
        ).append(account_id)

        account_owner_lookup[account_id] = owner_customer_id


    # Only customers having at least one active account.

    customer_pool = [
        customer_id
        for customer_id in customer_ids
        if customer_id in accounts_by_customer
    ]

    if len(customer_pool) < 2:

        raise RuntimeError(
            "At least two customers with active accounts are required."
        )

    print("Active accounts loaded:", len(accounts))
    print(
        "Customers with active accounts:",
        len(customer_pool)
    )


    # ========================================================
    # 7. GENERATE BENEFICIARY STATUS DISTRIBUTION
    # ========================================================

    statuses = (
        ["ACTIVE"] * ACTIVE_COUNT
        + ["INACTIVE"] * INACTIVE_COUNT
    )

    random.shuffle(statuses)

    print("\nBeneficiary status distribution prepared.")


    # ========================================================
    # 8. GENERATE UNIQUE BENEFICIARY RELATIONSHIPS
    # ========================================================

    print("\nGenerating beneficiary records...")

    beneficiaries = []

    selected_pairs = set()

    attempts = 0

    while len(beneficiaries) < TOTAL_BENEFICIARIES:

        attempts += 1

        if attempts > MAX_ATTEMPTS:

            raise RuntimeError(
                "Maximum attempts reached while generating "
                "unique beneficiary relationships."
            )


        # Select source customer.

        source_customer_id = random.choice(
            customer_pool
        )


        # Select a different account owner.

        target_customer_id = random.choice(
            customer_pool
        )

        if target_customer_id == source_customer_id:
            continue


        # Select one active account belonging to target customer.

        target_account_id = random.choice(
            accounts_by_customer[target_customer_id]
        )


        # Create unique relationship key.

        pair = (
            source_customer_id,
            target_account_id
        )

        if pair in selected_pairs:
            continue

        selected_pairs.add(pair)


        # Create beneficiary record.

        beneficiary = {
            "customer_id": source_customer_id,

            "beneficiary_account_id": target_account_id,

            "nickname": generate_nickname(),

            "added_date": generate_random_date(),

            "beneficiary_status": statuses[
                len(beneficiaries)
            ]
        }

        beneficiaries.append(beneficiary)


    print(
        "Generated records:",
        len(beneficiaries)
    )


    # ========================================================
    # 9. VALIDATE GENERATED DATA
    # ========================================================

    print("\nValidating generated data...")

    if len(beneficiaries) != TOTAL_BENEFICIARIES:

        raise RuntimeError(
            "Incorrect beneficiary record count."
        )


    if len(selected_pairs) != TOTAL_BENEFICIARIES:

        raise RuntimeError(
            "Duplicate beneficiary relationships found."
        )


    self_beneficiary_count = 0
    invalid_account_count = 0
    invalid_date_count = 0
    invalid_status_count = 0


    for beneficiary in beneficiaries:

        source_customer_id = beneficiary["customer_id"]

        target_account_id = beneficiary[
            "beneficiary_account_id"
        ]


        # Verify target account exists.

        if target_account_id not in account_owner_lookup:

            invalid_account_count += 1

            continue


        # Get actual owner of target account.

        target_customer_id = account_owner_lookup[
            target_account_id
        ]


        # Compare actual customer ownership.
        # Never compare CUSTOMER_ID directly with ACCOUNT_ID.

        if source_customer_id == target_customer_id:

            self_beneficiary_count += 1


        # Validate registration date.

        if not (
            START_DATE
            <= beneficiary["added_date"]
            <= END_DATE
        ):

            invalid_date_count += 1


        # Validate status.

        if beneficiary["beneficiary_status"] not in (
            "ACTIVE",
            "INACTIVE"
        ):

            invalid_status_count += 1


    if self_beneficiary_count > 0:

        raise RuntimeError(
            f"Found {self_beneficiary_count} self-beneficiary records."
        )


    if invalid_account_count > 0:

        raise RuntimeError(
            f"Found {invalid_account_count} invalid accounts."
        )


    if invalid_date_count > 0:

        raise RuntimeError(
            f"Found {invalid_date_count} invalid dates."
        )


    if invalid_status_count > 0:

        raise RuntimeError(
            f"Found {invalid_status_count} invalid statuses."
        )


    print("Data validation successful!")

    print("Self-beneficiary relationships: 0")
    print("Duplicate relationships: 0")
    print("Invalid accounts: 0")
    print("Invalid registration dates: 0")
    print("Invalid statuses: 0")


    # ========================================================
    # 10. INSERT BENEFICIARIES INTO ORACLE
    # ========================================================

    print("\nInserting beneficiaries into Oracle...")

    insert_sql = """
        INSERT INTO BENEFICIARIES (
            CUSTOMER_ID,
            BENEFICIARY_ACCOUNT_ID,
            NICKNAME,
            ADDED_DATE,
            BENEFICIARY_STATUS
        )
        VALUES (
            :customer_id,
            :beneficiary_account_id,
            :nickname,
            :added_date,
            :beneficiary_status
        )
    """

    cursor.executemany(
        insert_sql,
        beneficiaries
    )

    print("Insertion completed. Running database verification...")


    # ========================================================
    # 11. DATABASE-LEVEL VERIFICATION
    # ========================================================

    # Total records and unique relationships.

    cursor.execute("""
        SELECT
            COUNT(*),
            COUNT(DISTINCT CUSTOMER_ID || '-' ||
                  BENEFICIARY_ACCOUNT_ID)
        FROM BENEFICIARIES
    """)

    total_count, unique_pair_count = cursor.fetchone()


    # Status distribution.

    cursor.execute("""
        SELECT
            BENEFICIARY_STATUS,
            COUNT(*)
        FROM BENEFICIARIES
        GROUP BY BENEFICIARY_STATUS
        ORDER BY BENEFICIARY_STATUS
    """)

    status_results = cursor.fetchall()

    status_distribution = {
        status: count
        for status, count in status_results
    }


    # Verify self-beneficiary relationships using actual ownership.

    cursor.execute("""
        SELECT COUNT(*)
        FROM BENEFICIARIES B
        JOIN ACCOUNTS A
          ON B.BENEFICIARY_ACCOUNT_ID = A.ACCOUNT_ID
        WHERE B.CUSTOMER_ID = A.CUSTOMER_ID
    """)

    database_self_count = cursor.fetchone()[0]


    # Verify all beneficiary accounts are active.

    cursor.execute("""
        SELECT COUNT(*)
        FROM BENEFICIARIES B
        JOIN ACCOUNTS A
          ON B.BENEFICIARY_ACCOUNT_ID = A.ACCOUNT_ID
        WHERE A.ACCOUNT_STATUS <> 'ACTIVE'
    """)

    inactive_account_count = cursor.fetchone()[0]


    # Verify registration date range.

    cursor.execute("""
        SELECT COUNT(*)
        FROM BENEFICIARIES
        WHERE ADDED_DATE < DATE '2020-01-01'
           OR ADDED_DATE > DATE '2026-12-31'
    """)

    database_invalid_dates = cursor.fetchone()[0]


    # ========================================================
    # 12. FINAL VERIFICATION
    # ========================================================

    print("\nBENEFICIARY STATUS DISTRIBUTION")
    print("--------------------------------")

    for status, count in status_results:

        print(f"{status:<15} {count}")


    print("\nFINAL DATABASE VERIFICATION")
    print("--------------------------------")

    print("Total beneficiaries:", total_count)

    print("Unique customer-account pairs:", unique_pair_count)

    print("Self-beneficiary relationships:", database_self_count)

    print("Inactive beneficiary accounts:", inactive_account_count)

    print("Invalid registration dates:", database_invalid_dates)


    # Verify all expected conditions before commit.

    verification_passed = (
        total_count == TOTAL_BENEFICIARIES
        and unique_pair_count == TOTAL_BENEFICIARIES
        and status_distribution.get("ACTIVE", 0) == ACTIVE_COUNT
        and status_distribution.get("INACTIVE", 0) == INACTIVE_COUNT
        and database_self_count == 0
        and inactive_account_count == 0
        and database_invalid_dates == 0
    )


    if not verification_passed:

        raise RuntimeError(
            "Database verification failed. "
            "Transaction will be rolled back."
        )


    # ========================================================
    # 13. COMMIT
    # ========================================================

    connection.commit()

    print("\nBENEFICIARY SEEDING SUCCESSFUL")
    print("--------------------------------")

    print("Inserted beneficiaries:", total_count)

    print("ACTIVE beneficiaries:", status_distribution["ACTIVE"])

    print("INACTIVE beneficiaries:", status_distribution["INACTIVE"])

    print("Unique relationships:", unique_pair_count)

    print("\nALL BENEFICIARY CHECKS PASSED!")


except Exception:

    if connection:

        connection.rollback()

    print("\nBENEFICIARY SEEDING FAILED")

    print("Database transaction rolled back.")

    raise


finally:

    if cursor:
        cursor.close()

    if connection:
        connection.close()

    print("\nDatabase connection closed.")
