
import os
import random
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
# 2. Account Distribution
# --------------------------------------------------

account_type_plan = {
    "SAVINGS": 3500,
    "CURRENT": 1750,
    "SALARY": 1050,
    "STUDENT": 700,
}

account_status_plan = {
    "ACTIVE": 6300,
    "INACTIVE": 490,
    "FROZEN": 210,
}

balance_ranges = {
    "SAVINGS": (5000, 500000),
    "CURRENT": (20000, 2000000),
    "SALARY": (5000, 200000),
    "STUDENT": (500, 50000),
}

# --------------------------------------------------
# 3. Generate Exact Distributions
# --------------------------------------------------

account_types = [
    account_type
    for account_type, count in account_type_plan.items()
    for _ in range(count)
]

account_statuses = [
    status
    for status, count in account_status_plan.items()
    for _ in range(count)
]

random.shuffle(account_types)
random.shuffle(account_statuses)

# --------------------------------------------------
# 4. Generate Account Records
# --------------------------------------------------

accounts = []

connection = None

try:
    connection = oracledb.connect(
        user=DB_USER,
        password=DB_PASSWORD,
        dsn=DB_DSN
    )

    cursor = connection.cursor()

    # Check existing data
    cursor.execute("SELECT COUNT(*) FROM ACCOUNTS")
    existing = cursor.fetchone()[0]

    if existing > 0:
        raise RuntimeError(
            f"ACCOUNTS already contains {existing} records. "
            "Insertion cancelled."
        )

    # Retrieve Customer IDs and statuses
    cursor.execute("""
        SELECT CUSTOMER_ID, CUSTOMER_STATUS
        FROM CUSTOMERS
        ORDER BY CUSTOMER_ID
    """)

    customers = cursor.fetchall()

    if len(customers) != 5000:
        raise RuntimeError(
            f"Expected 5000 customers, found {len(customers)}"
        )

    # Distribute accounts among customers.
    # Each customer gets at least one account.
    customer_ids = [
        customer_id
        for customer_id, _ in customers
    ]

    extra_account_customers = random.choices(
        customer_ids,
        k=2000
    )

    account_customer_ids = (
        customer_ids + extra_account_customers
    )

    random.shuffle(account_customer_ids)

    # Generate account numbers and dates
    for i in range(7000):

        account_type = account_types[i]
        account_status = account_statuses[i]

        min_balance, max_balance = balance_ranges[account_type]

        balance = round(
            random.uniform(min_balance, max_balance),
            2
        )

        opening_date = (
            date(2020, 1, 1)
            + timedelta(
                days=random.randint(
                    0,
                    (date(2026, 12, 31) - date(2020, 1, 1)).days
                )
            )
        )

        account_number = f"BD-2026-{i + 1:07d}"

        accounts.append({
            "customer_id": account_customer_ids[i],
            "account_number": account_number,
            "account_type": account_type,
            "balance": balance,
            "account_status": account_status,
            "opening_date": opening_date,
        })

    # --------------------------------------------------
    # 5. Insert into Oracle
    # --------------------------------------------------

    insert_sql = """
        INSERT INTO ACCOUNTS (
            CUSTOMER_ID,
            ACCOUNT_NUMBER,
            ACCOUNT_TYPE,
            BALANCE,
            ACCOUNT_STATUS,
            OPENING_DATE
        )
        VALUES (
            :customer_id,
            :account_number,
            :account_type,
            :balance,
            :account_status,
            :opening_date
        )
    """

    cursor.executemany(insert_sql, accounts)

    connection.commit()

    print("\nACCOUNT SEEDING SUCCESSFUL")
    print("--------------------------")
    print("Inserted accounts:", len(accounts))

    # --------------------------------------------------
    # 6. Verification
    # --------------------------------------------------

    for column in ("ACCOUNT_TYPE", "ACCOUNT_STATUS"):

        cursor.execute(f"""
            SELECT {column}, COUNT(*)
            FROM ACCOUNTS
            GROUP BY {column}
            ORDER BY {column}
        """)

        print(f"\n{column} DISTRIBUTION")
        print("--------------------------")

        for value, total in cursor.fetchall():
            print(f"{value:<15} {total}")

    cursor.execute("""
        SELECT
            COUNT(*) AS TOTAL_ACCOUNTS,
            COUNT(DISTINCT ACCOUNT_NUMBER) AS UNIQUE_NUMBERS,
            COUNT(DISTINCT CUSTOMER_ID) AS CUSTOMERS_WITH_ACCOUNTS
        FROM ACCOUNTS
    """)

    total, unique_numbers, customer_count = cursor.fetchone()

    print("\nFINAL VERIFICATION")
    print("--------------------------")
    print("Total accounts:", total)
    print("Unique account numbers:", unique_numbers)
    print("Customers with accounts:", customer_count)

except Exception:
    if connection:
        connection.rollback()
    raise

finally:
    if connection:
        connection.close()
