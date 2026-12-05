
import os
import oracledb
from dotenv import load_dotenv

load_dotenv()

DB_USER = os.getenv("ORACLE_USER") or os.getenv("DB_USER")
DB_PASSWORD = os.getenv("ORACLE_PASSWORD") or os.getenv("DB_PASSWORD")

DB_HOST = os.getenv("DB_HOST", "localhost")
DB_PORT = os.getenv("DB_PORT", "1521")
DB_SERVICE = os.getenv("DB_SERVICE", "FREEPDB1")

if not DB_USER or not DB_PASSWORD:
    raise ValueError("Database credentials are missing from .env")

DB_DSN = f"{DB_HOST}:{DB_PORT}/{DB_SERVICE}"

try:
    connection = oracledb.connect(
        user=DB_USER,
        password=DB_PASSWORD,
        dsn=DB_DSN
    )

    print("Database connection successful!")

    cursor = connection.cursor()
    cursor.execute("""
        SELECT USER,
               SYS_CONTEXT('USERENV', 'CON_NAME')
        FROM DUAL
    """)

    result = cursor.fetchone()
    print("Database User:", result[0])
    print("Container:", result[1])

    cursor.close()
    connection.close()

except oracledb.Error as error:
    print("Database connection failed.")
    print(error)
