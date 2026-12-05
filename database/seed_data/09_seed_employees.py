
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


TOTAL_EMPLOYEES = 100

START_DATE = date(2020, 1, 1)
END_DATE = date(2026, 12, 31)

role_plan = {
    "BRANCH_MANAGER": 20,
    "FRAUD_ANALYST": 20,
    "CUSTOMER_SERVICE_OFFICER": 30,
    "CASH_OFFICER": 20,
    "SYSTEM_ADMINISTRATOR": 10,
}

status_plan = {
    "ACTIVE": 95,
    "INACTIVE": 3,
    "SUSPENDED": 2,
}

random.seed(2026)

fake = Faker()
Faker.seed(2026)


# ============================================================
# 2. HELPER FUNCTIONS
# ============================================================

def generate_random_date():
    total_days = (END_DATE - START_DATE).days

    return START_DATE + timedelta(
        days=random.randint(0, total_days)
    )


def generate_phone(index):
    return f"+8801{index:09d}"


def generate_email(index):
    return f"employee{index:04d}@bankfraud.test"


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
    # 4. CHECK EXISTING DATA
    # ========================================================

    cursor.execute("""
        SELECT COUNT(*)
        FROM EMPLOYEES
    """)

    existing_count = cursor.fetchone()[0]

    if existing_count > 0:
        raise RuntimeError(
            f"EMPLOYEES already contains {existing_count} records. "
            "Insertion cancelled."
        )


    # ========================================================
    # 5. FETCH BRANCHES
    # ========================================================

    print("\nFetching branch records...")

    cursor.execute("""
        SELECT BRANCH_ID, BRANCH_NAME, CITY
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
    # 6. GENERATE EMPLOYEE ROLE ASSIGNMENTS
    # ========================================================

    print("\nPreparing employee assignments...")

    assignments = []

    # One Branch Manager and one Fraud Analyst per branch.

    for branch_id, branch_name, city in branches:

        assignments.append({
            "branch_id": branch_id,
            "employee_role": "BRANCH_MANAGER"
        })

        assignments.append({
            "branch_id": branch_id,
            "employee_role": "FRAUD_ANALYST"
        })


    # Remaining Customer Service Officers.

    for _ in range(role_plan["CUSTOMER_SERVICE_OFFICER"]):

        branch = random.choice(branches)

        assignments.append({
            "branch_id": branch[0],
            "employee_role": "CUSTOMER_SERVICE_OFFICER"
        })


    # Remaining Cash Officers.

    for _ in range(role_plan["CASH_OFFICER"]):

        branch = random.choice(branches)

        assignments.append({
            "branch_id": branch[0],
            "employee_role": "CASH_OFFICER"
        })


    # System Administrators.

    for _ in range(role_plan["SYSTEM_ADMINISTRATOR"]):

        branch = random.choice(branches)

        assignments.append({
            "branch_id": branch[0],
            "employee_role": "SYSTEM_ADMINISTRATOR"
        })


    if len(assignments) != TOTAL_EMPLOYEES:
        raise RuntimeError("Incorrect employee assignment count.")

    random.shuffle(assignments)


    # ========================================================
    # 7. GENERATE EMPLOYEE STATUS
    # ========================================================

    # All Fraud Analysts must remain ACTIVE.

    statuses = (
        ["ACTIVE"] * 20
        + ["ACTIVE"] * 75
        + ["INACTIVE"] * 3
        + ["SUSPENDED"] * 2
    )

    random.shuffle(statuses)

    if len(statuses) != TOTAL_EMPLOYEES:
        raise RuntimeError("Incorrect employee status count.")


    # ========================================================
    # 8. GENERATE EMPLOYEE RECORDS
    # ========================================================

    print("\nGenerating employee records...")

    employees = []

    for index, assignment in enumerate(assignments, start=1):

        employee_role = assignment["employee_role"]

        # Force every Fraud Analyst to ACTIVE.

        if employee_role == "FRAUD_ANALYST":
            employee_status = "ACTIVE"
        else:
            employee_status = statuses[index - 1]

        employee = {
            "employee_code": f"EMP-2026-{index:06d}",

            "full_name": fake.name(),

            "email": generate_email(index),

            "phone": generate_phone(index),

            "branch_id": assignment["branch_id"],

            "employee_role": employee_role,

            "hire_date": generate_random_date(),

            "employee_status": employee_status
        }

        employees.append(employee)


    print("Generated employees:", len(employees))


    # ========================================================
    # 9. VALIDATE GENERATED DATA
    # ========================================================

    print("\nValidating generated data...")

    if len(employees) != TOTAL_EMPLOYEES:
        raise RuntimeError("Incorrect employee count.")

    if len({
        e["employee_code"] for e in employees
    }) != TOTAL_EMPLOYEES:
        raise RuntimeError("Duplicate employee codes.")

    if len({
        e["email"] for e in employees
    }) != TOTAL_EMPLOYEES:
        raise RuntimeError("Duplicate employee emails.")

    if len({
        e["phone"] for e in employees
    }) != TOTAL_EMPLOYEES:
        raise RuntimeError("Duplicate employee phone numbers.")


    generated_role_distribution = {}

    for employee in employees:

        role = employee["employee_role"]

        generated_role_distribution[role] = (
            generated_role_distribution.get(role, 0) + 1
        )

        if role not in role_plan:
            raise RuntimeError("Invalid employee role.")

        if employee["employee_status"] not in status_plan:
            raise RuntimeError("Invalid employee status.")

        if not (
            START_DATE
            <= employee["hire_date"]
            <= END_DATE
        ):
            raise RuntimeError("Invalid employee hire date.")


    generated_status_distribution = {}

    for employee in employees:

        status = employee["employee_status"]

        generated_status_distribution[status] = (
            generated_status_distribution.get(status, 0) + 1
        )


    # Validate exact role distribution.

    if generated_role_distribution != role_plan:
        raise RuntimeError("Employee role distribution mismatch.")


    # Validate exact status distribution.

    if generated_status_distribution != status_plan:
        raise RuntimeError("Employee status distribution mismatch.")


    # Validate all Fraud Analysts are ACTIVE.

    inactive_analysts = [
        e for e in employees
        if e["employee_role"] == "FRAUD_ANALYST"
        and e["employee_status"] != "ACTIVE"
    ]

    if inactive_analysts:
        raise RuntimeError("All Fraud Analysts must be ACTIVE.")


    # Validate one manager and one analyst per branch.

    for branch_id, branch_name, city in branches:

        branch_employees = [
            e for e in employees
            if e["branch_id"] == branch_id
        ]

        managers = [
            e for e in branch_employees
            if e["employee_role"] == "BRANCH_MANAGER"
        ]

        analysts = [
            e for e in branch_employees
            if e["employee_role"] == "FRAUD_ANALYST"
        ]

        if len(managers) != 1:
            raise RuntimeError(
                f"Branch {branch_id} must have exactly one manager."
            )

        if len(analysts) != 1:
            raise RuntimeError(
                f"Branch {branch_id} must have exactly one Fraud Analyst."
            )


    print("Data validation successful!")
    print("Duplicate employee codes: 0")
    print("Duplicate employee emails: 0")
    print("Duplicate employee phones: 0")
    print("Invalid employee roles: 0")
    print("Invalid employee statuses: 0")
    print("Inactive Fraud Analysts: 0")
    print("Branches with one manager and one analyst: 20")


    # ========================================================
    # 10. INSERT INTO ORACLE
    # ========================================================

    print("\nInserting employees into Oracle...")

    insert_sql = """
        INSERT INTO EMPLOYEES (
            EMPLOYEE_CODE,
            FULL_NAME,
            EMAIL,
            PHONE,
            BRANCH_ID,
            EMPLOYEE_ROLE,
            HIRE_DATE,
            EMPLOYEE_STATUS
        )
        VALUES (
            :employee_code,
            :full_name,
            :email,
            :phone,
            :branch_id,
            :employee_role,
            :hire_date,
            :employee_status
        )
    """

    cursor.executemany(
        insert_sql,
        employees
    )

    print("Insertion completed. Running database verification...")


    # ========================================================
    # 11. DATABASE VERIFICATION
    # ========================================================

    cursor.execute("""
        SELECT
            COUNT(*),
            COUNT(DISTINCT EMPLOYEE_CODE),
            COUNT(DISTINCT EMAIL),
            COUNT(DISTINCT PHONE),
            COUNT(DISTINCT BRANCH_ID)
        FROM EMPLOYEES
    """)

    (
        total_count,
        unique_codes,
        unique_emails,
        unique_phones,
        branch_count
    ) = cursor.fetchone()


    # Role distribution

    cursor.execute("""
        SELECT
            EMPLOYEE_ROLE,
            COUNT(*)
        FROM EMPLOYEES
        GROUP BY EMPLOYEE_ROLE
    """)

    role_results = cursor.fetchall()

    role_distribution = {
        role: count
        for role, count in role_results
    }


    # Status distribution

    cursor.execute("""
        SELECT
            EMPLOYEE_STATUS,
            COUNT(*)
        FROM EMPLOYEES
        GROUP BY EMPLOYEE_STATUS
    """)

    status_results = cursor.fetchall()

    status_distribution = {
        status: count
        for status, count in status_results
    }


    # Fraud Analyst status validation

    cursor.execute("""
        SELECT COUNT(*)
        FROM EMPLOYEES
        WHERE EMPLOYEE_ROLE = 'FRAUD_ANALYST'
          AND EMPLOYEE_STATUS <> 'ACTIVE'
    """)

    inactive_analysts_count = cursor.fetchone()[0]


    # Branch role coverage

    cursor.execute("""
        SELECT
            B.BRANCH_ID,
            B.BRANCH_NAME,
            SUM(
                CASE
                    WHEN E.EMPLOYEE_ROLE = 'BRANCH_MANAGER'
                    THEN 1 ELSE 0
                END
            ) AS MANAGERS,
            SUM(
                CASE
                    WHEN E.EMPLOYEE_ROLE = 'FRAUD_ANALYST'
                    THEN 1 ELSE 0
                END
            ) AS ANALYSTS
        FROM BRANCHES B
        LEFT JOIN EMPLOYEES E
            ON B.BRANCH_ID = E.BRANCH_ID
        GROUP BY B.BRANCH_ID, B.BRANCH_NAME
        ORDER BY B.BRANCH_ID
    """)

    branch_results = cursor.fetchall()


    # Hire date validation

    cursor.execute("""
        SELECT COUNT(*)
        FROM EMPLOYEES
        WHERE HIRE_DATE < DATE '2020-01-01'
           OR HIRE_DATE > DATE '2026-12-31'
    """)

    invalid_dates = cursor.fetchone()[0]


    # ========================================================
    # 12. DISPLAY VERIFICATION RESULTS
    # ========================================================

    print("\nEMPLOYEE ROLE DISTRIBUTION")
    print("--------------------------------")

    for role, count in sorted(role_results):
        print(f"{role:<35} {count}")


    print("\nEMPLOYEE STATUS DISTRIBUTION")
    print("--------------------------------")

    for status, count in sorted(status_results):
        print(f"{status:<25} {count}")


    print("\nBRANCH EMPLOYEE VERIFICATION")
    print("--------------------------------")

    for branch_id, branch_name, managers, analysts in branch_results:

        print(
            f"{branch_name:<25} "
            f"Managers: {managers} | "
            f"Fraud Analysts: {analysts}"
        )


    print("\nFINAL DATABASE VERIFICATION")
    print("--------------------------------")

    print("Total employees:", total_count)
    print("Unique employee codes:", unique_codes)
    print("Unique employee emails:", unique_emails)
    print("Unique employee phones:", unique_phones)
    print("Branches covered:", branch_count)
    print("Inactive Fraud Analysts:", inactive_analysts_count)
    print("Invalid hire dates:", invalid_dates)


    # ========================================================
    # 13. FINAL VALIDATION BEFORE COMMIT
    # ========================================================

    branch_validation_passed = (
        len(branch_results) == 20
        and all(
            managers == 1 and analysts == 1
            for _, _, managers, analysts in branch_results
        )
    )

    verification_passed = (
        total_count == TOTAL_EMPLOYEES
        and unique_codes == TOTAL_EMPLOYEES
        and unique_emails == TOTAL_EMPLOYEES
        and unique_phones == TOTAL_EMPLOYEES
        and branch_count == 20
        and role_distribution == role_plan
        and status_distribution == status_plan
        and inactive_analysts_count == 0
        and invalid_dates == 0
        and branch_validation_passed
    )

    if not verification_passed:
        raise RuntimeError(
            "Employee database verification failed. "
            "Transaction will be rolled back."
        )


    # ========================================================
    # 14. COMMIT
    # ========================================================

    connection.commit()

    print("\nEMPLOYEE SEEDING SUCCESSFUL")
    print("--------------------------------")

    print("Inserted employees:", total_count)
    print("Branches covered:", branch_count)

    print("\nALL EMPLOYEE CHECKS PASSED!")


except Exception:

    if connection:
        connection.rollback()

    print("\nEMPLOYEE SEEDING FAILED")
    print("Database transaction rolled back.")

    raise


finally:

    if cursor:
        cursor.close()

    if connection:
        connection.close()

    print("\nDatabase connection closed.")
