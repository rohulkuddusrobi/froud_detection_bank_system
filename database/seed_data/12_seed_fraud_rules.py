
import os

import oracledb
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


# ============================================================
# 2. FRAUD RULE DEFINITIONS
# ============================================================

FRAUD_RULES = [

    {
        "rule_code": "FR01",
        "rule_name": "Large Amount",
        "rule_description": (
            "Detects unusually large transactions. "
            "Transactions above BDT 200000 are suspicious, "
            "while amounts above BDT 500000 require "
            "higher-risk attention."
        ),
        "risk_weight": 25
    },

    {
        "rule_code": "FR02",
        "rule_name": "Rapid Transactions",
        "rule_description": (
            "Detects rapid transaction activity when "
            "five or more transactions occur within "
            "a five-minute window."
        ),
        "risk_weight": 25
    },

    {
        "rule_code": "FR03",
        "rule_name": "Unusual Location",
        "rule_description": (
            "Detects potentially unusual geographic activity "
            "when transaction locations are more than "
            "150 kilometers apart within 30 minutes."
        ),
        "risk_weight": 20
    },

    {
        "rule_code": "FR04",
        "rule_name": "Daily Limit Violation",
        "rule_description": (
            "Detects transactions that exceed the configured "
            "per-transaction or daily transaction limits "
            "for the relevant transaction type."
        ),
        "risk_weight": 20
    },

    {
        "rule_code": "FR05",
        "rule_name": "Repeated Suspicious Activity",
        "rule_description": (
            "Detects repeated suspicious activity when "
            "three or more suspicious transactions occur "
            "within 24 hours or five or more within seven days."
        ),
        "risk_weight": 10
    }
]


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
    # 4. CHECK EXISTING FRAUD RULES
    # ========================================================

    print("\nChecking existing fraud rules...")

    cursor.execute("""
        SELECT COUNT(*)
        FROM FRAUD_RULES
    """)

    existing_count = cursor.fetchone()[0]

    if existing_count > 0:
        raise RuntimeError(
            f"FRAUD_RULES already contains {existing_count} records. "
            "Seeding cancelled."
        )


    # ========================================================
    # 5. VALIDATE RULE DEFINITIONS
    # ========================================================

    print("\nValidating fraud rule definitions...")

    if len(FRAUD_RULES) != 5:
        raise RuntimeError("Expected exactly five fraud rules.")

    rule_codes = [
        rule["rule_code"]
        for rule in FRAUD_RULES
    ]

    if len(set(rule_codes)) != len(rule_codes):
        raise RuntimeError("Duplicate fraud rule codes found.")

    expected_weights = {
        "FR01": 25,
        "FR02": 25,
        "FR03": 20,
        "FR04": 20,
        "FR05": 10
    }

    actual_weights = {
        rule["rule_code"]: rule["risk_weight"]
        for rule in FRAUD_RULES
    }

    if actual_weights != expected_weights:
        raise RuntimeError("Fraud rule weights do not match design.")

    total_weight = sum(
        rule["risk_weight"]
        for rule in FRAUD_RULES
    )

    if total_weight != 100:
        raise RuntimeError("Total risk weight must equal 100.")

    print("Fraud rule definitions validated.")
    print("Total risk weight:", total_weight)


    # ========================================================
    # 6. INSERT FRAUD RULES
    # ========================================================

    print("\nInserting fraud rules into Oracle...")

    insert_sql = """
        INSERT INTO FRAUD_RULES (
            RULE_CODE,
            RULE_NAME,
            RULE_DESCRIPTION,
            RISK_WEIGHT,
            RULE_STATUS
        )
        VALUES (
            :rule_code,
            :rule_name,
            :rule_description,
            :risk_weight,
            'ACTIVE'
        )
    """

    cursor.executemany(
        insert_sql,
        FRAUD_RULES
    )

    print("Inserted fraud rules:", len(FRAUD_RULES))


    # ========================================================
    # 7. DATABASE VERIFICATION
    # ========================================================

    print("\nVerifying fraud rules...")

    cursor.execute("""
        SELECT
            RULE_CODE,
            RULE_NAME,
            RISK_WEIGHT,
            RULE_STATUS
        FROM FRAUD_RULES
        ORDER BY RULE_CODE
    """)

    results = cursor.fetchall()

    total_rules = len(results)

    actual_total_weight = sum(
        row[2] for row in results
    )

    active_rules = sum(
        1 for row in results
        if row[3] == "ACTIVE"
    )

    unique_codes = len({
        row[0] for row in results
    })


    # Verify individual rule definitions.

    database_weights = {
        row[0]: row[2]
        for row in results
    }

    if database_weights != expected_weights:
        raise RuntimeError(
            "Database risk weight verification failed."
        )


    # Verify every rule is active.

    if active_rules != 5:
        raise RuntimeError(
            "Not all fraud rules are active."
        )


    # Verify every rule has a description.

    cursor.execute("""
        SELECT COUNT(*)
        FROM FRAUD_RULES
        WHERE RULE_DESCRIPTION IS NULL
           OR LENGTH(TRIM(RULE_DESCRIPTION)) = 0
    """)

    missing_descriptions = cursor.fetchone()[0]


    # ========================================================
    # 8. DISPLAY RESULTS
    # ========================================================

    print("\nFRAUD RULE DISTRIBUTION")
    print("--------------------------------")

    for code, name, weight, status in results:

        print(
            f"{code:<8} "
            f"{name:<35} "
            f"{weight:>3} "
            f"{status}"
        )


    print("\nFINAL DATABASE VERIFICATION")
    print("--------------------------------")

    print("Total fraud rules:", total_rules)
    print("Unique rule codes:", unique_codes)
    print("Active fraud rules:", active_rules)
    print("Total risk weight:", actual_total_weight)
    print("Missing descriptions:", missing_descriptions)


    # ========================================================
    # 9. FINAL VALIDATION
    # ========================================================

    verification_passed = (
        total_rules == 5
        and unique_codes == 5
        and active_rules == 5
        and actual_total_weight == 100
        and missing_descriptions == 0
    )

    if not verification_passed:
        raise RuntimeError(
            "Fraud rule verification failed. "
            "Transaction will be rolled back."
        )


    # ========================================================
    # 10. COMMIT
    # ========================================================

    connection.commit()

    print("\nFRAUD RULE SEEDING SUCCESSFUL")
    print("--------------------------------")

    print("Inserted fraud rules:", total_rules)
    print("Total risk weight:", actual_total_weight)

    print("\nALL FRAUD RULE CHECKS PASSED!")


except Exception:

    if connection:
        connection.rollback()

    print("\nFRAUD RULE SEEDING FAILED")
    print("Database transaction rolled back.")

    raise


finally:

    if cursor:
        cursor.close()

    if connection:
        connection.close()

    print("\nDatabase connection closed.")
