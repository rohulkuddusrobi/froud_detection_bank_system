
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
    raise RuntimeError("Database password not found in .env")

fake = Faker("en_US")
Faker.seed(2026)
random.seed(2026)

# --------------------------------------------------
# 2. Distribution Configuration
# --------------------------------------------------

gender_plan = {
    "MALE": 2500,
    "FEMALE": 2400,
    "OTHER": 100,
}

occupation_plan = {
    "Private Employee": 1500,
    "Business Owner": 1000,
    "Student": 1000,
    "Government Employee": 500,
    "Freelancer": 500,
    "Other": 500,
}

city_plan = {
    "Dhaka": 1500,
    "Chattogram": 750,
    "Savar": 500,
    "Gazipur": 500,
    "Narayanganj": 400,
    "Sylhet": 350,
    "Rajshahi": 250,
    "Khulna": 250,
    "Cumilla": 250,
    "Rangpur": 250,
}

status_plan = {
    "ACTIVE": 4500,
    "INACTIVE": 350,
    "BLOCKED": 150,
}

age_plan = [
    (18, 25, 1000),
    (26, 35, 1750),
    (36, 45, 1250),
    (46, 60, 750),
    (61, 75, 250),
]

registration_plan = [
    (date(2020, 1, 1), date(2021, 12, 31), 500),
    (date(2022, 1, 1), date(2023, 12, 31), 1250),
    (date(2024, 1, 1), date(2024, 12, 31), 1250),
    (date(2025, 1, 1), date(2025, 12, 31), 2000),
]

# --------------------------------------------------
# 3. Generate Exact Distribution Lists
# --------------------------------------------------

genders = [
    value
    for value, count in gender_plan.items()
    for _ in range(count)
]

occupations = [
    value
    for value, count in occupation_plan.items()
    for _ in range(count)
]

cities = [
    value
    for value, count in city_plan.items()
    for _ in range(count)
]

statuses = [
    value
    for value, count in status_plan.items()
    for _ in range(count)
]

age_groups = [
    (low, high)
    for low, high, count in age_plan
    for _ in range(count)
]

registration_groups = [
    (start, end)
    for start, end, count in registration_plan
    for _ in range(count)
]

for values in (
    genders,
    occupations,
    cities,
    statuses,
    age_groups,
    registration_groups,
):
    random.shuffle(values)

# --------------------------------------------------
# 4. Generate Customer Records
# --------------------------------------------------

customers = []
used_phones = set()

for i in range(5000):

    gender = genders[i]
    occupation = occupations[i]
    city = cities[i]
    status = statuses[i]

    age_low, age_high = age_groups[i]

    age = random.randint(age_low, age_high)

    dob = fake.date_of_birth(
        minimum_age=age,
        maximum_age=age
    )

    reg_start, reg_end = registration_groups[i]

    registration_date = fake.date_between_dates(
        date_start=reg_start,
        date_end=reg_end
    )

    # Synthetic phone numbers
    while True:
        phone = "+8801" + "".join(
            str(random.randint(0, 9)) for _ in range(9)
        )
        if phone not in used_phones:
            used_phones.add(phone)
            break

    full_name = fake.name()

    email = f"customer{i + 1:05d}@bankdemo.test"

    address = fake.street_address()

    customers.append({
        "full_name": full_name,
        "date_of_birth": dob,
        "gender": gender,
        "phone": phone,
        "email": email,
        "city": city,
        "address": address,
        "occupation": occupation,
        "registration_date": registration_date,
        "customer_status": status,
    })

# --------------------------------------------------
# 5. Insert into Oracle Database
# --------------------------------------------------

connection = None

try:
    connection = oracledb.connect(
        user=DB_USER,
        password=DB_PASSWORD,
        dsn=DB_DSN
    )

    cursor = connection.cursor()

    cursor.execute("SELECT COUNT(*) FROM CUSTOMERS")
    existing = cursor.fetchone()[0]

    if existing > 0:
        raise RuntimeError(
            f"CUSTOMERS already contains {existing} rows. "
            "Insertion cancelled."
        )

    # Confirm that the branch parent data exists
    cursor.execute("SELECT COUNT(*) FROM BRANCHES")

    if cursor.fetchone()[0] != 20:
        raise RuntimeError("Expected 20 BRANCHES before customer seeding.")

    insert_sql = """
        INSERT INTO CUSTOMERS (
            FULL_NAME,
            DATE_OF_BIRTH,
            GENDER,
            PHONE,
            EMAIL,
            CITY,
            ADDRESS,
            OCCUPATION,
            REGISTRATION_DATE,
            CUSTOMER_STATUS
        )
        VALUES (
            :full_name,
            :date_of_birth,
            :gender,
            :phone,
            :email,
            :city,
            :address,
            :occupation,
            :registration_date,
            :customer_status
        )
    """

    cursor.executemany(insert_sql, customers)

    connection.commit()

    print("\nCUSTOMER SEEDING SUCCESSFUL")
    print("---------------------------")
    print("Inserted customers:", len(customers))

    # --------------------------------------------------
    # 6. Verify Distributions
    # --------------------------------------------------

    for column in (
        "GENDER",
        "OCCUPATION",
        "CITY",
        "CUSTOMER_STATUS"
    ):
        cursor.execute(f"""
            SELECT {column}, COUNT(*)
            FROM CUSTOMERS
            GROUP BY {column}
            ORDER BY {column}
        """)

        print(f"\n{column} DISTRIBUTION")
        print("---------------------------")

        for value, total in cursor.fetchall():
            print(f"{value:<25} {total}")

    cursor.execute("""
        SELECT COUNT(*) AS TOTAL_CUSTOMERS,
               COUNT(DISTINCT EMAIL) AS UNIQUE_EMAILS,
               COUNT(DISTINCT PHONE) AS UNIQUE_PHONES
        FROM CUSTOMERS
    """)

    total, emails, phones = cursor.fetchone()

    print("\nFINAL VERIFICATION")
    print("---------------------------")
    print("Total customers:", total)
    print("Unique emails:", emails)
    print("Unique phones:", phones)

except Exception:
    if connection:
        connection.rollback()
    raise

finally:
    if connection:
        connection.close()
