import os
import urllib.parse
from dotenv import load_dotenv

load_dotenv()

# Example values that have been published, so they must never be used as a key
PUBLIC_KEYS = {"dev-secret-key-change-in-production", "your-secret-key-here"}


def get_secret_key():
    """Returns SECRET_KEY, or stops the app if it's missing or unsafe."""
    key = os.getenv("SECRET_KEY", "").strip()
    if key in PUBLIC_KEYS or len(key) < 32:
        raise RuntimeError(
            "SECRET_KEY is missing, too short or a public example. Create one with "
            '`python -c "import secrets; print(secrets.token_hex(32))"` '
            "and add it to .env as SECRET_KEY=..."
        )
    return key


class Config:
    SECRET_KEY = get_secret_key()
    AMS_DB_DRIVER = os.getenv("AMS_DB_DRIVER", "ODBC Driver 17 for SQL Server")
    AMS_DB_SERVER = os.getenv("AMS_DB_SERVER", "localhost")
    AMS_DB_NAME = os.getenv("AMS_DB_NAME", "AttendanceManagementSystem")
    AMS_DB_USER = os.getenv("AMS_DB_USER", "sa")
    AMS_DB_PASSWORD = os.getenv("AMS_DB_PASSWORD", "")

    # Configure SQLAlchemy URI for pyodbc
    params = urllib.parse.quote_plus(
        f"DRIVER={{{AMS_DB_DRIVER}}};"
        f"SERVER={AMS_DB_SERVER};"
        f"DATABASE={AMS_DB_NAME};"
        f"UID={AMS_DB_USER};"
        f"PWD={AMS_DB_PASSWORD}"
    )
    SQLALCHEMY_DATABASE_URI = f"mssql+pyodbc:///?odbc_connect={params}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
