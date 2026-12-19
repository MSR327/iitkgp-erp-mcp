import re
import time
from typing import Any

import iitkgp_erp_login.erp as erp
import requests

from .credentials import get_credentials, get_security_answers
from ..utils.urls import resolve_erp_url

DEFAULT_TIMEOUT = 20
PENDING_OTP_TTL = 300  # 5 minutes
DEFAULT_HEADERS = {"User-Agent": "Mozilla/5.0"}

SESSION: requests.Session | None = None
SSO_TOKEN: str | None = None
CURRENT_ROLL: str | None = None
_PENDING_LOGIN: dict[str, Any] | None = None


class SecurityAnswerRequiredError(RuntimeError):
    """Raised when ERP asks a security question that has no saved answer."""

    def __init__(self, question: str):
        self.question = question
        super().__init__(
            f"Security answer required for question: '{question}'. "
            "Pass security_answer to erp_login(), or save it via 'iitkgp-erp-setup'."
        )


class _TimeoutSession(requests.Session):
    """requests.Session subclass that applies a default timeout to every call."""

    def __init__(self, timeout: int = DEFAULT_TIMEOUT):
        super().__init__()
        self.default_timeout = timeout

    def request(self, method, url, **kwargs):
        kwargs.setdefault("timeout", self.default_timeout)
        return super().request(method, url, **kwargs)


def _clear_pending_login():
    global _PENDING_LOGIN
    if _PENDING_LOGIN is not None:
        details = _PENDING_LOGIN.get("login_details")
        if isinstance(details, dict):
            details.pop("email_otp", None)
            details.clear()
        _PENDING_LOGIN.pop("password", None)
        _PENDING_LOGIN.clear()
        _PENDING_LOGIN = None


_STOP_WORDS = {
    "a", "an", "at", "did", "for", "in", "is", "my", "name", "of",
    "the", "to", "was", "what", "where", "which", "who", "you", "your",
}
_TOKEN_SYNONYMS = {
    "fav": "favorite",
    "favourite": "favorite",
    "colour": "color",
}


def _question_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {
        _TOKEN_SYNONYMS.get(w, w)
        for w in words
        if w not in _STOP_WORDS
    }


def _lookup_security_answer(question: str, provided: str | None) -> str:
    if provided and provided.strip():
        return provided.strip()

    answers = get_security_answers()
    if question in answers:
        return answers[question]

    normalized = question.strip().lower()
    for saved_q, saved_a in answers.items():
        if saved_q.strip().lower() == normalized:
            return saved_a

    # Lazy shorthand match: match when every meaningful word in the saved
    # shorthand appears in ERP's question AND the match is unique.
    target_tokens = _question_tokens(question)
    if target_tokens:
        matches = [
            saved_a
            for saved_q, saved_a in answers.items()
            if (saved_tokens := _question_tokens(saved_q))
            and saved_tokens.issubset(target_tokens)
        ]
        if len(matches) == 1:
            return matches[0]

    raise SecurityAnswerRequiredError(question)


def _redact_token(text: str) -> str:
    return re.sub(r"(ssoToken=)[^&\"'\s]+", r"\1<REDACTED>", text)


def get_session() -> requests.Session:
    if SESSION is None:
        raise RuntimeError(
            "Not logged in. Call erp_login() to request an OTP, then erp_login(otp='...') to sign in."
        )
    return SESSION


def get_sso_token() -> str:
    if not SSO_TOKEN:
        raise RuntimeError(
            "Not logged in (no SSO token). Call erp_login() to request an OTP, then erp_login(otp='...') to sign in."
        )
    return SSO_TOKEN


def get_roll_number() -> str:
    if CURRENT_ROLL:
        return CURRENT_ROLL
    roll, _ = get_credentials()
    return roll


def erp_get(
    path_or_url: str,
    *,
    include_sso: bool = True,
    params: dict[str, Any] | None = None,
) -> requests.Response:
    """GET an allowlisted erp.iitkgp.ac.in URL, attaching ssoToken and catching noAccess redirects."""
    url = resolve_erp_url(path_or_url)
    session = get_session()
    query: dict[str, Any] = dict(params or {})
    if include_sso and "ssoToken" not in query and "ssoToken=" not in url:
        query["ssoToken"] = get_sso_token()

    resp = session.get(url, params=query or None)
    resp.raise_for_status()
    if "noAccess.html" in resp.url:
        raise RuntimeError(f"ERP denied access (redirected to noAccess.html) for {_redact_token(url)}")
    return resp


def request_otp_step(security_answer: str | None = None) -> str:
    """Step 1 of live OTP login: fetch token + security question and trigger OTP email."""
    global _PENDING_LOGIN

    # Reuse the exact pending security question if the user is answering it now
    # (ERP may rotate to a different random question on a fresh request).
    if (
        security_answer
        and security_answer.strip()
        and _PENDING_LOGIN is not None
        and _PENDING_LOGIN.get("stage") == "awaiting_security_answer"
        and (time.monotonic() - _PENDING_LOGIN["created_at"]) <= PENDING_OTP_TTL
    ):
        session = _PENDING_LOGIN["session"]
        headers = _PENDING_LOGIN["headers"]
        roll = _PENDING_LOGIN["roll"]
        password = _PENDING_LOGIN["password"]
        session_token = _PENDING_LOGIN["session_token"]
        answer = security_answer.strip()
    else:
        _clear_pending_login()
        roll, password = get_credentials()

        headers = dict(DEFAULT_HEADERS)
        session = _TimeoutSession(timeout=DEFAULT_TIMEOUT)
        session.headers.update(headers)

        try:
            session_token = erp.get_sessiontoken(session=session)
            secret_question = erp.get_secret_question(
                headers=headers,
                session=session,
                roll_number=roll,
            )
        except Exception as e:
            _clear_pending_login()
            raise RuntimeError(f"ERP OTP request failed: {e}") from e

        try:
            answer = _lookup_security_answer(secret_question, security_answer)
        except SecurityAnswerRequiredError:
            _PENDING_LOGIN = {
                "stage": "awaiting_security_answer",
                "session": session,
                "headers": headers,
                "roll": roll,
                "password": password,
                "session_token": session_token,
                "secret_question": secret_question,
                "created_at": time.monotonic(),
            }
            raise

    try:
        login_details = erp.get_login_details(
            ROLL_NUMBER=roll,
            PASSWORD=password,
            secret_answer=answer,
            sessionToken=session_token,
        )
        erp.request_otp(
            headers=headers,
            session=session,
            login_details=login_details,
        )
    except Exception as e:
        _clear_pending_login()
        raise RuntimeError(f"ERP OTP request failed: {e}") from e

    _PENDING_LOGIN = {
        "stage": "awaiting_otp",
        "session": session,
        "headers": headers,
        "login_details": login_details,
        "created_at": time.monotonic(),
    }
    return (
        "OTP sent to your registered email. "
        "Call erp_login(otp='...') to complete login. "
        "The OTP is used in memory only and is never stored."
    )


def submit_otp_step(otp: str) -> requests.Session:
    """Step 2 of live OTP login: submit OTP in memory, wipe it immediately, establish session."""
    global SESSION, SSO_TOKEN, CURRENT_ROLL

    cleaned_otp = otp.strip()
    if not cleaned_otp:
        raise ValueError("OTP cannot be empty.")

    if _PENDING_LOGIN is None or _PENDING_LOGIN.get("stage", "awaiting_otp") != "awaiting_otp":
        raise RuntimeError(
            "No pending OTP login found. Call erp_login() without an OTP first."
        )

    elapsed = time.monotonic() - _PENDING_LOGIN["created_at"]
    if elapsed > PENDING_OTP_TTL:
        _clear_pending_login()
        raise RuntimeError(
            "Pending OTP login expired. Call erp_login() without an OTP to request a new one."
        )

    session = _PENDING_LOGIN["session"]
    headers = _PENDING_LOGIN["headers"]
    login_details = _PENDING_LOGIN["login_details"]

    login_details["email_otp"] = cleaned_otp
    try:
        sso_token = erp.signin(
            headers=headers,
            session=session,
            login_details=login_details,
        )
    except Exception as e:
        # Never keep the submitted OTP in memory after an attempt.
        if "invalid otp" not in str(e).lower():
            _clear_pending_login()
        raise RuntimeError(f"ERP login failed: {e}") from e
    finally:
        login_details.pop("email_otp", None)

    SESSION = session
    SSO_TOKEN = sso_token
    CURRENT_ROLL = login_details.get("user_id")
    _clear_pending_login()
    return SESSION


def login(
    otp_input: str | None = None,
    security_answer: str | None = None,
) -> tuple[str, requests.Session | None]:
    """Two-step live OTP login without blocking on stdin or storing the OTP."""
    if otp_input is not None and otp_input.strip() != "":
        session = submit_otp_step(otp_input)
        return "authenticated", session

    request_otp_step(security_answer=security_answer)
    return "otp_requested", None


def is_logged_in(verify_remote: bool = False) -> bool:
    global SESSION, SSO_TOKEN
    if SESSION is None:
        return False

    if verify_remote:
        try:
            alive = bool(erp.session_alive(SESSION))
        except requests.RequestException:
            alive = False
        if not alive:
            SESSION = None
            SSO_TOKEN = None
            return False

    return True


def logout():
    global SESSION, SSO_TOKEN, CURRENT_ROLL
    _clear_pending_login()
    if SESSION is not None:
        SESSION.cookies.clear()
        SESSION.close()
    SESSION = None
    SSO_TOKEN = None
    CURRENT_ROLL = None
