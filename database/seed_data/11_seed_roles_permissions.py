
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
# 2. ROLE DEFINITIONS
# ============================================================

ROLES = [
    (
        "SUPER_ADMIN",
        "Super Administrator",
        "Full administrative access to the banking system."
    ),
    (
        "BRANCH_MANAGER",
        "Branch Manager",
        "Manages branch operations and monitors branch activities."
    ),
    (
        "FRAUD_ANALYST",
        "Fraud Analyst",
        "Investigates suspicious transactions and manages fraud alerts."
    ),
    (
        "CUSTOMER_SERVICE",
        "Customer Service Officer",
        "Manages customer information and provides customer support."
    ),
    (
        "CASH_OFFICER",
        "Cash Officer",
        "Handles authorized deposits and withdrawals."
    )
]


# ============================================================
# 3. PERMISSION DEFINITIONS
# ============================================================

# Format:
# (permission_code, permission_name, description)

PERMISSIONS = {

    "SUPER_ADMIN": [
        ("DASHBOARD_VIEW", "View Dashboard", "Access system dashboard."),
        ("CUSTOMER_VIEW", "View Customers", "View customer records."),
        ("CUSTOMER_CREATE", "Create Customers", "Create customer records."),
        ("CUSTOMER_UPDATE", "Update Customers", "Update customer records."),
        ("ACCOUNT_VIEW", "View Accounts", "View bank accounts."),
        ("ACCOUNT_CREATE", "Create Accounts", "Create bank accounts."),
        ("ACCOUNT_UPDATE", "Update Accounts", "Update account information."),
        ("TRANSACTION_VIEW", "View Transactions", "View transaction records."),
        ("TRANSACTION_CREATE", "Create Transactions", "Create authorized transactions."),
        ("TRANSACTION_UPDATE", "Update Transactions", "Manage transaction records."),
        ("FRAUD_ALERT_VIEW", "View Fraud Alerts", "View fraud alerts."),
        ("FRAUD_ALERT_ASSIGN", "Assign Fraud Alerts", "Assign alerts to analysts."),
        ("FRAUD_ALERT_UPDATE", "Update Fraud Alerts", "Update alert investigation status."),
        ("FRAUD_ALERT_RESOLVE", "Resolve Fraud Alerts", "Resolve fraud investigations."),
        ("REPORT_VIEW", "View Reports", "Access system reports."),
        ("REPORT_EXPORT", "Export Reports", "Export system reports."),
        ("EMPLOYEE_VIEW", "View Employees", "View employee records."),
        ("EMPLOYEE_CREATE", "Create Employees", "Create employee records."),
        ("EMPLOYEE_UPDATE", "Update Employees", "Update employee records."),
        ("USER_MANAGE", "Manage Users", "Manage login accounts."),
        ("ROLE_MANAGE", "Manage Roles", "Manage roles and permissions."),
        ("AUDIT_LOG_VIEW", "View Audit Logs", "View security and audit logs.")
    ],

    "BRANCH_MANAGER": [
        ("DASHBOARD_VIEW", "View Dashboard", "Access branch dashboard."),
        ("CUSTOMER_VIEW", "View Customers", "View customer records."),
        ("ACCOUNT_VIEW", "View Accounts", "View bank accounts."),
        ("TRANSACTION_VIEW", "View Transactions", "View branch transactions."),
        ("FRAUD_ALERT_VIEW", "View Fraud Alerts", "View relevant fraud alerts."),
        ("EMPLOYEE_VIEW", "View Employees", "View branch employee records."),
        ("REPORT_VIEW", "View Reports", "View branch reports."),
        ("AUDIT_LOG_VIEW", "View Audit Logs", "View permitted branch audit logs.")
    ],

    "FRAUD_ANALYST": [
        ("DASHBOARD_VIEW", "View Dashboard", "Access fraud monitoring dashboard."),
        ("CUSTOMER_VIEW", "View Customers", "View customer information for investigations."),
        ("ACCOUNT_VIEW", "View Accounts", "View account information for investigations."),
        ("TRANSACTION_VIEW", "View Transactions", "Review transaction records."),
        ("FRAUD_ALERT_VIEW", "View Fraud Alerts", "View assigned fraud alerts."),
        ("FRAUD_ALERT_UPDATE", "Update Fraud Alerts", "Update investigation status."),
        ("FRAUD_ALERT_RESOLVE", "Resolve Fraud Alerts", "Record investigation outcomes."),
        ("REPORT_VIEW", "View Reports", "View fraud investigation reports."),
        ("REPORT_EXPORT", "Export Reports", "Export permitted fraud reports.")
    ],

    "CUSTOMER_SERVICE": [
        ("DASHBOARD_VIEW", "View Dashboard", "Access customer service dashboard."),
        ("CUSTOMER_VIEW", "View Customers", "View customer information."),
        ("CUSTOMER_CREATE", "Create Customers", "Register new customers."),
        ("CUSTOMER_UPDATE", "Update Customers", "Update customer information."),
        ("ACCOUNT_VIEW", "View Accounts", "View customer account information."),
        ("TRANSACTION_VIEW", "View Transactions", "View customer transaction history."),
        ("REPORT_VIEW", "View Reports", "View permitted customer service reports.")
    ],

    "CASH_OFFICER": [
        ("DASHBOARD_VIEW", "View Dashboard", "Access cash operations dashboard."),
        ("CUSTOMER_VIEW", "View Customers", "View customer information."),
        ("ACCOUNT_VIEW", "View Accounts", "View account information."),
        ("TRANSACTION_VIEW", "View Transactions", "View transaction records."),
        ("TRANSACTION_CREATE", "Create Transactions", "Process authorized transactions."),
        ("REPORT_VIEW", "View Reports", "View cash operation reports.")
    ]
}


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

    print("\nChecking existing RBAC records...")

    for table in ("ROLES", "ROLE_PERMISSIONS", "USER_ROLES"):

        cursor.execute(
            f"SELECT COUNT(*) FROM {table}"
        )

        count = cursor.fetchone()[0]

        if count > 0:
            raise RuntimeError(
                f"{table} already contains {count} records. "
                "Seeding cancelled to prevent duplicates."
            )


    # ========================================================
    # 6. VALIDATE EMPLOYEES AND LOGIN USERS
    # ========================================================

    cursor.execute("""
        SELECT
            E.EMPLOYEE_ID,
            E.EMPLOYEE_ROLE,
            E.EMPLOYEE_STATUS,
            L.USER_ID,
            L.ACCOUNT_STATUS
        FROM EMPLOYEES E
        JOIN LOGIN_USERS L
            ON E.EMPLOYEE_ID = L.EMPLOYEE_ID
        ORDER BY E.EMPLOYEE_ID
    """)

    employee_users = cursor.fetchall()

    if len(employee_users) != 100:
        raise RuntimeError(
            f"Expected 100 employee-login mappings, "
            f"found {len(employee_users)}."
        )

    active_employee_count = sum(
        1 for row in employee_users
        if row[2] == "ACTIVE" and row[4] == "ACTIVE"
    )

    if active_employee_count != 95:
        raise RuntimeError(
            f"Expected 95 active employees with active logins, "
            f"found {active_employee_count}."
        )


    # ========================================================
    # 7. INSERT ROLES
    # ========================================================

    print("\nCreating system roles...")

    role_insert_sql = """
        INSERT INTO ROLES (
            ROLE_CODE,
            ROLE_NAME,
            ROLE_DESCRIPTION,
            ROLE_STATUS
        )
        VALUES (
            :role_code,
            :role_name,
            :role_description,
            'ACTIVE'
        )
    """

    role_records = [
        {
            "role_code": role_code,
            "role_name": role_name,
            "role_description": description
        }
        for role_code, role_name, description in ROLES
    ]

    cursor.executemany(
        role_insert_sql,
        role_records
    )

    print("Roles inserted:", len(role_records))


    # ========================================================
    # 8. FETCH GENERATED ROLE IDS
    # ========================================================

    cursor.execute("""
        SELECT ROLE_ID, ROLE_CODE
        FROM ROLES
    """)

    role_ids = {
        role_code: role_id
        for role_id, role_code in cursor.fetchall()
    }

    if len(role_ids) != 5:
        raise RuntimeError("Role ID verification failed.")


    # ========================================================
    # 9. INSERT ROLE PERMISSIONS
    # ========================================================

    print("\nCreating role permissions...")

    permission_records = []

    for role_code, permission_list in PERMISSIONS.items():

        role_id = role_ids[role_code]

        for permission in permission_list:

            permission_code, permission_name, description = permission

            permission_records.append({
                "role_id": role_id,
                "permission_code": permission_code,
                "permission_name": permission_name,
                "permission_description": description
            })


    permission_insert_sql = """
        INSERT INTO ROLE_PERMISSIONS (
            ROLE_ID,
            PERMISSION_CODE,
            PERMISSION_NAME,
            PERMISSION_DESCRIPTION
        )
        VALUES (
            :role_id,
            :permission_code,
            :permission_name,
            :permission_description
        )
    """

    cursor.executemany(
        permission_insert_sql,
        permission_records
    )

    print("Role permissions inserted:", len(permission_records))


    # ========================================================
    # 10. MAP EMPLOYEES TO ROLES
    # ========================================================

    print("\nAssigning roles to active employees...")

    employee_role_mapping = {
        "SYSTEM_ADMINISTRATOR": "SUPER_ADMIN",
        "BRANCH_MANAGER": "BRANCH_MANAGER",
        "FRAUD_ANALYST": "FRAUD_ANALYST",
        "CUSTOMER_SERVICE_OFFICER": "CUSTOMER_SERVICE",
        "CASH_OFFICER": "CASH_OFFICER"
    }

    user_role_records = []

    for row in employee_users:

        (
            employee_id,
            employee_role,
            employee_status,
            user_id,
            login_status
        ) = row

        # The existing USER_ROLES trigger requires
        # an active employee and active login account.

        if employee_status != "ACTIVE":
            continue

        if login_status != "ACTIVE":
            continue

        if employee_role not in employee_role_mapping:
            raise RuntimeError(
                f"Unsupported employee role: {employee_role}"
            )

        role_code = employee_role_mapping[employee_role]

        user_role_records.append({
            "user_id": user_id,
            "role_id": role_ids[role_code]
        })


    if len(user_role_records) != 95:
        raise RuntimeError(
            f"Expected 95 role assignments, "
            f"generated {len(user_role_records)}."
        )


    user_role_insert_sql = """
        INSERT INTO USER_ROLES (
            USER_ID,
            ROLE_ID
        )
        VALUES (
            :user_id,
            :role_id
        )
    """

    cursor.executemany(
        user_role_insert_sql,
        user_role_records
    )

    print("User role assignments:", len(user_role_records))


    # ========================================================
    # 11. VERIFY ROLES
    # ========================================================

    print("\nVerifying roles...")

    cursor.execute("""
        SELECT
            ROLE_CODE,
            COUNT(*)
        FROM ROLES
        GROUP BY ROLE_CODE
    """)

    role_results = cursor.fetchall()

    if len(role_results) != 5:
        raise RuntimeError("Role count verification failed.")


    # ========================================================
    # 12. VERIFY PERMISSIONS
    # ========================================================

    cursor.execute("""
        SELECT COUNT(*)
        FROM ROLE_PERMISSIONS
    """)

    total_permissions = cursor.fetchone()[0]

    expected_permissions = sum(
        len(items) for items in PERMISSIONS.values()
    )

    if total_permissions != expected_permissions:
        raise RuntimeError("Permission count verification failed.")


    # Verify each role has permissions.

    cursor.execute("""
        SELECT
            R.ROLE_CODE,
            COUNT(RP.ROLE_PERMISSION_ID)
        FROM ROLES R
        LEFT JOIN ROLE_PERMISSIONS RP
            ON R.ROLE_ID = RP.ROLE_ID
        GROUP BY R.ROLE_CODE
    """)

    permission_distribution = cursor.fetchall()

    if any(count == 0 for _, count in permission_distribution):
        raise RuntimeError("A role has no assigned permissions.")


    # ========================================================
    # 13. VERIFY USER ROLE ASSIGNMENTS
    # ========================================================

    cursor.execute("""
        SELECT COUNT(*)
        FROM USER_ROLES
    """)

    total_assignments = cursor.fetchone()[0]


    # Each active employee must have exactly one role.

    cursor.execute("""
        SELECT COUNT(*)
        FROM EMPLOYEES E
        JOIN LOGIN_USERS L
            ON E.EMPLOYEE_ID = L.EMPLOYEE_ID
        LEFT JOIN USER_ROLES UR
            ON L.USER_ID = UR.USER_ID
        WHERE E.EMPLOYEE_STATUS = 'ACTIVE'
          AND L.ACCOUNT_STATUS = 'ACTIVE'
          AND UR.USER_ROLE_ID IS NULL
    """)

    active_users_without_role = cursor.fetchone()[0]


    # Disabled employees must not have role assignments.

    cursor.execute("""
        SELECT COUNT(*)
        FROM EMPLOYEES E
        JOIN LOGIN_USERS L
            ON E.EMPLOYEE_ID = L.EMPLOYEE_ID
        JOIN USER_ROLES UR
            ON L.USER_ID = UR.USER_ID
        WHERE E.EMPLOYEE_STATUS <> 'ACTIVE'
           OR L.ACCOUNT_STATUS <> 'ACTIVE'
    """)

    disabled_users_with_roles = cursor.fetchone()[0]


    # Verify employee role to system role mapping.

    cursor.execute("""
        SELECT COUNT(*)
        FROM USER_ROLES UR
        JOIN LOGIN_USERS L
            ON UR.USER_ID = L.USER_ID
        JOIN EMPLOYEES E
            ON L.EMPLOYEE_ID = E.EMPLOYEE_ID
        JOIN ROLES R
            ON UR.ROLE_ID = R.ROLE_ID
        WHERE
            (
                E.EMPLOYEE_ROLE = 'SYSTEM_ADMINISTRATOR'
                AND R.ROLE_CODE <> 'SUPER_ADMIN'
            )
            OR
            (
                E.EMPLOYEE_ROLE = 'BRANCH_MANAGER'
                AND R.ROLE_CODE <> 'BRANCH_MANAGER'
            )
            OR
            (
                E.EMPLOYEE_ROLE = 'FRAUD_ANALYST'
                AND R.ROLE_CODE <> 'FRAUD_ANALYST'
            )
            OR
            (
                E.EMPLOYEE_ROLE = 'CUSTOMER_SERVICE_OFFICER'
                AND R.ROLE_CODE <> 'CUSTOMER_SERVICE'
            )
            OR
            (
                E.EMPLOYEE_ROLE = 'CASH_OFFICER'
                AND R.ROLE_CODE <> 'CASH_OFFICER'
            )
    """)

    role_mapping_errors = cursor.fetchone()[0]


    # ========================================================
    # 14. DISPLAY RESULTS
    # ========================================================

    print("\nROLE DISTRIBUTION")
    print("--------------------------------")

    for role_code, count in sorted(role_results):
        print(f"{role_code:<25} {count}")

    print("\nPERMISSION DISTRIBUTION")
    print("--------------------------------")

    for role_code, count in sorted(permission_distribution):
        print(f"{role_code:<25} {count}")

    print("\nFINAL RBAC VERIFICATION")
    print("--------------------------------")

    print("Total roles:", len(role_results))
    print("Total permissions:", total_permissions)
    print("Total user role assignments:", total_assignments)
    print("Active users without roles:", active_users_without_role)
    print("Disabled users with roles:", disabled_users_with_roles)
    print("Employee-role mapping errors:", role_mapping_errors)


    # ========================================================
    # 15. FINAL VALIDATION AND COMMIT
    # ========================================================

    verification_passed = (
        len(role_results) == 5
        and total_permissions == expected_permissions
        and total_assignments == 95
        and active_users_without_role == 0
        and disabled_users_with_roles == 0
        and role_mapping_errors == 0
    )

    if not verification_passed:
        raise RuntimeError(
            "RBAC verification failed. "
            "Database transaction will be rolled back."
        )


    connection.commit()

    print("\nRBAC SEEDING SUCCESSFUL")
    print("--------------------------------")

    print("Roles created:", len(role_results))
    print("Permissions created:", total_permissions)
    print("Active user role assignments:", total_assignments)

    print("\nALL RBAC CHECKS PASSED!")


except Exception:

    if connection:
        connection.rollback()

    print("\nRBAC SEEDING FAILED")
    print("Database transaction rolled back.")

    raise


finally:

    if cursor:
        cursor.close()

    if connection:
        connection.close()

    print("\nDatabase connection closed.")
