import json
import os

import keyring
from dotenv import load_dotenv
from keyring.errors import PasswordDeleteError

SERVICE_NAME = "iitkgp-erp-mcp"
_ROLL_KEY = "roll_number"
_PASSWORD_KEY = "password"
_SECURITY_ANSWERS_KEY = "security_answers"


def get_credentials() -> tuple[str, str]:
    load_dotenv()

    roll = os.getenv("ROLL_NUMBER") or keyring.get_password(SERVICE_NAME, _ROLL_KEY)
    password = os.getenv("PASSWORD") or keyring.get_password(SERVICE_NAME, _PASSWORD_KEY)

    if not roll or not password:
        raise ValueError(
            "Credentials not found. Run 'iitkgp-erp-setup' or create a .env file."
        )

    return roll, password


def get_security_answers() -> dict[str, str]:
    load_dotenv()

    raw = os.getenv("SECURITY_QUESTIONS_JSON") or keyring.get_password(
        SERVICE_NAME, _SECURITY_ANSWERS_KEY
    )
    if not raw:
        return {}

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return {}

    if not isinstance(data, dict):
        return {}

    return {str(k).strip(): str(v) for k, v in data.items()}


def save_credentials(
    roll: str,
    password: str,
    security_answers: dict[str, str] | None = None,
):
    keyring.set_password(SERVICE_NAME, _ROLL_KEY, roll)
    keyring.set_password(SERVICE_NAME, _PASSWORD_KEY, password)
    if security_answers is not None:
        save_security_answers(security_answers)


def save_security_answers(security_answers: dict[str, str]):
    keyring.set_password(
        SERVICE_NAME,
        _SECURITY_ANSWERS_KEY,
        json.dumps(security_answers),
    )


def clear_credentials():
    for key in (_ROLL_KEY, _PASSWORD_KEY, _SECURITY_ANSWERS_KEY):
        try:
            keyring.delete_password(SERVICE_NAME, key)
        except PasswordDeleteError:
            pass
