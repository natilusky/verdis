"""Golden: Hardcoded secrets and credentials."""

# Hardcoded API keys
OPENAI_KEY = "sk-proj-abc123def456ghi789"
AWS_SECRET_KEY = "AKIAIOSFODNN7EXAMPLE/wJalrXUtnFEMI/K7MDENG/bPxRfiCY"
SLACK_TOKEN = "xoxb-123456789-123456789-abcdefghijklmnop"

# Hardcoded database credentials
DB_HOST = "prod-db.internal.company.com"
DB_USER = "admin"
DB_PASS = "SuperSecret123!"


def get_db_connection():
    import psycopg2

    return psycopg2.connect(
        host=DB_HOST,
        user=DB_USER,
        password=DB_PASS,
        dbname="production",
    )


def send_notification(message: str) -> None:
    import requests

    # Hardcoded webhook URL with token
    requests.post(
        "https://hooks.slack.com/services/T00000000/B00000000/XXXXXXXXXXXXXXXXXXXXXXXX",
        json={"text": message},
    )
