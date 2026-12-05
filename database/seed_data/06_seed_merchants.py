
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


TOTAL_MERCHANTS = 1000

START_DATE = date(2020, 1, 1)
END_DATE = date(2026, 12, 31)

random.seed(2026)

fake = Faker()
Faker.seed(2026)


# ============================================================
# 2. MERCHANT DISTRIBUTIONS
# ============================================================

category_plan = {
    "RETAIL": 190,
    "RESTAURANT": 143,
    "GROCERY": 143,
    "ELECTRONICS": 114,
    "UTILITY": 95,
    "TELECOMMUNICATION": 95,
    "HEALTHCARE": 76,
    "TRANSPORT": 48,
    "ECOMMERCE": 48,
    "OTHER": 48,
}

city_plan = {
    "Dhaka": 350,
    "Chattogram": 150,
    "Savar": 100,
    "Gazipur": 100,
    "Narayanganj": 80,
    "Sylhet": 60,
    "Rajshahi": 50,
    "Khulna": 40,
    "Cumilla": 40,
    "Rangpur": 30,
}

status_plan = {
    "ACTIVE": 900,
    "INACTIVE": 70,
    "SUSPENDED": 30,
}


# Validate planned distributions before doing any work.

assert sum(category_plan.values()) == TOTAL_MERCHANTS
assert sum(city_plan.values()) == TOTAL_MERCHANTS
assert sum(status_plan.values()) == TOTAL_MERCHANTS


# ============================================================
# 3. HELPER FUNCTIONS
# ============================================================

def generate_random_date():
    """Generate a date between 2020 and 2026."""

    total_days = (END_DATE - START_DATE).days

    return START_DATE + timedelta(
        days=random.randint(0, total_days)
    )


def generate_phone(index):
    """Generate a unique synthetic Bangladesh-style phone number."""

    return f"+8801{index:09d}"


def generate_merchant_name(index):
    """Generate a synthetic unique merchant name."""

    return f"{fake.company()} Merchant {index:04d}"


def generate_address(city):
    """Generate a synthetic merchant address."""

    return f"{fake.street_address()}, {city}, Bangladesh"


# ============================================================
# 4. PREPARE DISTRIBUTION LISTS
# ============================================================

categories = [
    category
    for category, count in category_plan.items()
    for _ in range(count)
]

cities = [
    city
    for city, count in city_plan.items()
    for _ in range(count)
]

statuses = [
    status
    for status, count in status_plan.items()
    for _ in range(count)
]

random.shuffle(categories)
random.shuffle(cities)
random.shuffle(statuses)


# ============================================================
# 5. DATABASE CONNECTION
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
    # 6. CHECK EXISTING DATA
    # ========================================================

    cursor.execute("""
        SELECT COUNT(*)
        FROM MERCHANTS
    """)

    existing_count = cursor.fetchone()[0]

    if existing_count > 0:
        raise RuntimeError(
            f"MERCHANTS already contains {existing_count} records. "
            "Insertion cancelled to prevent duplicates."
        )


    # ========================================================
    # 7. GENERATE MERCHANT RECORDS
    # ========================================================

    print("\nGenerating merchant records...")

    merchants = []

    for i in range(TOTAL_MERCHANTS):

        merchant_number = i + 1

        merchant = {
            "merchant_code": (
                f"MER-2026-{merchant_number:06d}"
            ),

            "merchant_name": generate_merchant_name(
                merchant_number
            ),

            "merchant_category": categories[i],

            "city": cities[i],

            "address": generate_address(cities[i]),

            "phone": generate_phone(merchant_number),

            "merchant_status": statuses[i],

            "registration_date": generate_random_date()
        }

        merchants.append(merchant)

    print("Generated merchants:", len(merchants))


    # ========================================================
    # 8. VALIDATE GENERATED DATA
    # ========================================================

    print("\nValidating generated data...")

    if len(merchants) != TOTAL_MERCHANTS:
        raise RuntimeError("Incorrect merchant count.")

    if len({
        m["merchant_code"] for m in merchants
    }) != TOTAL_MERCHANTS:
        raise RuntimeError("Duplicate merchant codes found.")

    if len({
        m["merchant_name"] for m in merchants
    }) != TOTAL_MERCHANTS:
        raise RuntimeError("Duplicate merchant names found.")

    if len({
        m["phone"] for m in merchants
    }) != TOTAL_MERCHANTS:
        raise RuntimeError("Duplicate merchant phone numbers found.")

    for merchant in merchants:

        if merchant["merchant_category"] not in category_plan:
            raise RuntimeError("Invalid merchant category.")

        if merchant["city"] not in city_plan:
            raise RuntimeError("Invalid merchant city.")

        if merchant["merchant_status"] not in status_plan:
            raise RuntimeError("Invalid merchant status.")

        if not (
            START_DATE
            <= merchant["registration_date"]
            <= END_DATE
        ):
            raise RuntimeError("Invalid registration date.")

    # Verify exact generated distributions.

    generated_categories = {}

    for category in categories:
        generated_categories[category] = (
            generated_categories.get(category, 0) + 1
        )

    generated_cities = {}

    for city in cities:
        generated_cities[city] = (
            generated_cities.get(city, 0) + 1
        )

    generated_statuses = {}

    for status in statuses:
        generated_statuses[status] = (
            generated_statuses.get(status, 0) + 1
        )

    if generated_categories != category_plan:
        raise RuntimeError("Generated category distribution mismatch.")

    if generated_cities != city_plan:
        raise RuntimeError("Generated city distribution mismatch.")

    if generated_statuses != status_plan:
        raise RuntimeError("Generated status distribution mismatch.")

    print("Data validation successful!")

    print("Duplicate merchant codes: 0")
    print("Duplicate merchant names: 0")
    print("Duplicate phone numbers: 0")
    print("Invalid categories: 0")
    print("Invalid cities: 0")
    print("Invalid statuses: 0")


    # ========================================================
    # 9. INSERT INTO ORACLE
    # ========================================================

    print("\nInserting merchants into Oracle...")

    insert_sql = """
        INSERT INTO MERCHANTS (
            MERCHANT_CODE,
            MERCHANT_NAME,
            MERCHANT_CATEGORY,
            CITY,
            ADDRESS,
            PHONE,
            MERCHANT_STATUS,
            REGISTRATION_DATE
        )
        VALUES (
            :merchant_code,
            :merchant_name,
            :merchant_category,
            :city,
            :address,
            :phone,
            :merchant_status,
            :registration_date
        )
    """

    cursor.executemany(
        insert_sql,
        merchants
    )

    print("Insertion completed. Running database verification...")


    # ========================================================
    # 10. DATABASE VERIFICATION
    # ========================================================

    cursor.execute("""
        SELECT
            COUNT(*),
            COUNT(DISTINCT MERCHANT_CODE),
            COUNT(DISTINCT MERCHANT_NAME),
            COUNT(DISTINCT PHONE)
        FROM MERCHANTS
    """)

    (
        total_count,
        unique_codes,
        unique_names,
        unique_phones
    ) = cursor.fetchone()


    # Category distribution

    cursor.execute("""
        SELECT
            MERCHANT_CATEGORY,
            COUNT(*)
        FROM MERCHANTS
        GROUP BY MERCHANT_CATEGORY
    """)

    category_results = cursor.fetchall()

    category_distribution = {
        category: count
        for category, count in category_results
    }


    # City distribution

    cursor.execute("""
        SELECT
            CITY,
            COUNT(*)
        FROM MERCHANTS
        GROUP BY CITY
    """)

    city_results = cursor.fetchall()

    city_distribution = {
        city: count
        for city, count in city_results
    }


    # Status distribution

    cursor.execute("""
        SELECT
            MERCHANT_STATUS,
            COUNT(*)
        FROM MERCHANTS
        GROUP BY MERCHANT_STATUS
    """)

    status_results = cursor.fetchall()

    status_distribution = {
        status: count
        for status, count in status_results
    }


    # Registration date validation

    cursor.execute("""
        SELECT COUNT(*)
        FROM MERCHANTS
        WHERE REGISTRATION_DATE < DATE '2020-01-01'
           OR REGISTRATION_DATE > DATE '2026-12-31'
    """)

    invalid_dates = cursor.fetchone()[0]


    # ========================================================
    # 11. DISPLAY VERIFICATION RESULTS
    # ========================================================

    print("\nMERCHANT CATEGORY DISTRIBUTION")
    print("--------------------------------")

    for category, count in sorted(category_results):
        print(f"{category:<25} {count}")


    print("\nMERCHANT CITY DISTRIBUTION")
    print("--------------------------------")

    for city, count in sorted(city_results):
        print(f"{city:<25} {count}")


    print("\nMERCHANT STATUS DISTRIBUTION")
    print("--------------------------------")

    for status, count in sorted(status_results):
        print(f"{status:<25} {count}")


    print("\nFINAL DATABASE VERIFICATION")
    print("--------------------------------")

    print("Total merchants:", total_count)
    print("Unique merchant codes:", unique_codes)
    print("Unique merchant names:", unique_names)
    print("Unique phone numbers:", unique_phones)
    print("Invalid registration dates:", invalid_dates)


    # ========================================================
    # 12. FINAL VALIDATION BEFORE COMMIT
    # ========================================================

    verification_passed = (
        total_count == TOTAL_MERCHANTS
        and unique_codes == TOTAL_MERCHANTS
        and unique_names == TOTAL_MERCHANTS
        and unique_phones == TOTAL_MERCHANTS
        and category_distribution == category_plan
        and city_distribution == city_plan
        and status_distribution == status_plan
        and invalid_dates == 0
    )

    if not verification_passed:

        raise RuntimeError(
            "Merchant database verification failed. "
            "Transaction will be rolled back."
        )


    # ========================================================
    # 13. COMMIT
    # ========================================================

    connection.commit()

    print("\nMERCHANT SEEDING SUCCESSFUL")
    print("--------------------------------")

    print("Inserted merchants:", total_count)
    print("Unique merchant codes:", unique_codes)
    print("Unique merchant names:", unique_names)
    print("Unique phone numbers:", unique_phones)

    print("\nALL MERCHANT CHECKS PASSED!")


except Exception:

    if connection:
        connection.rollback()

    print("\nMERCHANT SEEDING FAILED")
    print("Database transaction rolled back.")

    raise


finally:

    if cursor:
        cursor.close()

    if connection:
        connection.close()

    print("\nDatabase connection closed.")
