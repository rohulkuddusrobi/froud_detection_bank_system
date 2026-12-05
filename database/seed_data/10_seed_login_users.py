
import os

import oracledb
from dotenv import load_dotenv
from argon2 import PasswordHasher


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

SEED_LOGIN_PASSWORD = os.getenv("SEED_LOGIN_PASSWORD")

if not DB_PASSWORD:
    raise RuntimeError("Database password not found in .env")

if not SEED_LOGIN_PASSWORD or len(SEED_LOGIN_PASSWORD) < 12:
    raise RuntimeError(
        "SEED_LOGIN_PASSWORD must be at least 12 characters "
        "and must be configured in .env"
    )


TOTAL_USERS = 100

# Argon2 password hashing configuration.
password_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=19456,
    parallelism=1,
    hash_len=32,
    salt_len=16
)


# ============================================================
# 2. DATABASE CONNECTION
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
    # 3. CHECK EXISTING LOGIN USERS
    # ========================================================

    cursor.execute("""
        SELECT COUNT(*)
        FROM LOGIN_USERS
    """)

    existing_count = cursor.fetchone()[0]

    if existing_count > 0:
        raise RuntimeError(
            f"LOGIN_USERS already contains {existing_count} records. "
            "Insertion cancelled."
        )


    # ========================================================
    # 4. FETCH EMPLOYEES
    # ========================================================

    print("\nFetching employee records...")

    cursor.execute("""
        SELECT
            EMPLOYEE_ID,
            EMPLOYEE_CODE,
            EMPLOYEE_STATUS
        FROM EMPLOYEES
        ORDER BY EMPLOYEE_ID
    """)

    employees = cursor.fetchall()

    if len(employees) != TOTAL_USERS:
        raise RuntimeError(
            f"Expected {TOTAL_USERS} employees, "
            f"found {len(employees)}."
        )

    print("Employees found:", len(employees))


    # ========================================================
    # 5. GENERATE LOGIN USER RECORDS
    # ========================================================

    print("\nGenerating login accounts...")
    print("Hashing passwords using Argon2...")

    login_users = []

    for index, employee in enumerate(employees, start=1):

        employee_id, employee_code, employee_status = employee

        username = f"employee{index:04d}"

        # Only active employees can have active login accounts.

        if employee_status == "ACTIVE":
            account_status = "ACTIVE"
        else:
            account_status = "DISABLED"

        # Argon2 generates a unique random salt per hash.

        password_hash = password_hasher.hash(
            SEED_LOGIN_PASSWORD
        )

        login_user = {
            "employee_id": employee_id,
            "username": username,
            "password_hash": password_hash,
            "account_status": account_status
        }

        login_users.append(login_user)


    print("Generated login accounts:", len(login_users))


    # ========================================================
    # 6. VALIDATE GENERATED DATA
    # ========================================================

    print("\nValidating generated login accounts...")

    if len(login_users) != TOTAL_USERS:
        raise RuntimeError("Incorrect login account count.")

    if len({
        user["employee_id"] for user in login_users
    }) != TOTAL_USERS:
        raise RuntimeError("Duplicate employee mappings found.")

    if len({
        user["username"] for user in login_users
    }) != TOTAL_USERS:
        raise RuntimeError("Duplicate usernames found.")

    if any(
        not user["password_hash"].startswith("$argon2")
        for user in login_users
    ):
        raise RuntimeError("Invalid Argon2 password hash.")

    active_count = sum(
        1 for user in login_users
        if user["account_status"] == "ACTIVE"
    )

    disabled_count = sum(
        1 for user in login_users
        if user["account_status"] == "DISABLED"
    )

    if active_count != 95 or disabled_count != 5:
        raise RuntimeError("Login status distribution mismatch.")

    print("Data validation successful!")
    print("Duplicate employee mappings: 0")
    print("Duplicate usernames: 0")
    print("Invalid password hashes: 0")
    print("Active login accounts:", active_count)
    print("Disabled login accounts:", disabled_count)


    # ========================================================
    # 7. INSERT INTO ORACLE
    # ========================================================

    print("\nInserting login users into Oracle...")

    insert_sql = """
        INSERT INTO LOGIN_USERS (
            EMPLOYEE_ID,
            USERNAME,
            PASSWORD_HASH,
            ACCOUNT_STATUS
        )
        VALUES (
            :employee_id,
            :username,
            :password_hash,
            :account_status
        )
    """

    cursor.executemany(
        insert_sql,
        login_users
    )

    print("Insertion completed. Running database verification...")


    # ========================================================
    # 8. DATABASE VERIFICATION
    # ========================================================

    cursor.execute("""
        SELECT
            COUNT(*),
            COUNT(DISTINCT USERNAME),
            COUNT(DISTINCT EMPLOYEE_ID)
        FROM LOGIN_USERS
    """)

    (
        total_count,
        unique_usernames,
        unique_employees
    ) = cursor.fetchone()


    # Login account status distribution

    cursor.execute("""
        SELECT
            ACCOUNT_STATUS,
            COUNT(*)
        FROM LOGIN_USERS
        GROUP BY ACCOUNT_STATUS
    """)

    status_results = cursor.fetchall()

    status_distribution = {
        status: count
        for status, count in status_results
    }


    # Verify Argon2 hashes

    cursor.execute("""
        SELECT COUNT(*)
        FROM LOGIN_USERS
        WHERE PASSWORD_HASH NOT LIKE '$argon2%'
    """)

    invalid_hashes = cursor.fetchone()[0]


    # Verify every employee has exactly one login account.

    cursor.execute("""
        SELECT COUNT(*)
        FROM EMPLOYEES E
        LEFT JOIN LOGIN_USERS L
            ON E.EMPLOYEE_ID = L.EMPLOYEE_ID
        WHERE L.USER_ID IS NULL
    """)

    employees_without_login = cursor.fetchone()[0]


    # Verify login status matches employee status.

    cursor.execute("""
        SELECT COUNT(*)
        FROM LOGIN_USERS L
        JOIN EMPLOYEES E
            ON L.EMPLOYEE_ID = E.EMPLOYEE_ID
        WHERE
            (
                E.EMPLOYEE_STATUS = 'ACTIVE'
                AND L.ACCOUNT_STATUS <> 'ACTIVE'
            )
            OR
            (
                E.EMPLOYEE_STATUS IN ('INACTIVE', 'SUSPENDED')
                AND L.ACCOUNT_STATUS <> 'DISABLED'
            )
    """)

    status_mismatches = cursor.fetchone()[0]


    # ========================================================
    # 9. DISPLAY VERIFICATION RESULTS
    # ========================================================

    print("\nLOGIN ACCOUNT STATUS DISTRIBUTION")
    print("--------------------------------")

    for status, count in sorted(status_results):
        print(f"{status:<25} {count}")


    print("\nFINAL DATABASE VERIFICATION")
    print("--------------------------------")

    print("Total login accounts:", total_count)
    print("Unique usernames:", unique_usernames)
    print("Unique employee mappings:", unique_employees)
    print("Invalid password hashes:", invalid_hashes)
    print("Employees without login:", employees_without_login)
    print("Employee/login status mismatches:", status_mismatches)


    # ========================================================
    # 10. FINAL VALIDATION BEFORE COMMIT
    # ========================================================

    verification_passed = (
        total_count == TOTAL_USERS
        and unique_usernames == TOTAL_USERS
        and unique_employees == TOTAL_USERS
        and status_distribution == {
            "ACTIVE": 95,
            "DISABLED": 5
        }
        and invalid_hashes == 0
        and employees_without_login == 0
        and status_mismatches == 0
    )

    if not verification_passed:
        raise RuntimeError(
            "Login user database verification failed. "
            "Transaction will be rolled back."
        )


    # ========================================================
    # 11. COMMIT
    # ========================================================

    connection.commit()

    print("\nLOGIN USER SEEDING SUCCESSFUL")
    print("--------------------------------")

    print("Inserted login accounts:", total_count)
    print("Active accounts:", active_count)
    print("Disabled accounts:", disabled_count)

    print("\nARGON2 PASSWORD HASHING VERIFIED!")
    print("ALL LOGIN USER CHECKS PASSED!")


except Exception:

    if connection:
        connection.rollback()

    print("\nLOGIN USER SEEDING FAILED")
    print("Database transaction rolled back.")

    raise


finally:

    if cursor:
        cursor.close()

    if connection:
        connection.close()

    print("\nDatabase connection closed.")
