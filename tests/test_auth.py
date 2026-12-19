import time
from unittest.mock import MagicMock, patch

import pytest
from keyring.errors import PasswordDeleteError

from iitkgp_erp_mcp.auth import credentials, login as auth_login


@pytest.fixture(autouse=True)
def reset_auth_state():
    auth_login.logout()
    yield
    auth_login.logout()


def test_two_step_live_otp_never_stored_and_wiped_after_signin(tmp_path):
    fake_session_token = "tok123"
    fake_secret_q = "Your favorite city?"
    fake_otp = "654321"
    captured_details = {}

    def fake_signin(headers, session, login_details):
        captured_details.update(login_details)
        assert login_details["email_otp"] == fake_otp
        return "sso-abc"

    with (
        patch.object(auth_login, "get_credentials", return_value=("22CS10001", "pw")),
        patch.object(
            auth_login, "get_security_answers", return_value={fake_secret_q: "KGP"}
        ),
        patch.object(auth_login.erp, "get_sessiontoken", return_value=fake_session_token),
        patch.object(auth_login.erp, "get_secret_question", return_value=fake_secret_q),
        patch.object(auth_login.erp, "request_otp") as mock_req_otp,
        patch.object(auth_login.erp, "signin", side_effect=fake_signin),
        patch.object(credentials.keyring, "set_password") as mock_set_password,
    ):
        status, session = auth_login.login()
        assert status == "otp_requested"
        assert session is None
        assert mock_req_otp.called
        assert auth_login._PENDING_LOGIN is not None
        assert "timeout" not in auth_login._PENDING_LOGIN["session"].headers
        assert "email_otp" not in auth_login._PENDING_LOGIN["login_details"]

        status2, session2 = auth_login.login(otp_input=fake_otp)
        assert status2 == "authenticated"
        assert session2 is not None
        assert auth_login.is_logged_in() is True
        assert auth_login.SSO_TOKEN == "sso-abc"
        assert captured_details["email_otp"] == fake_otp
        # Pending login state (including password & OTP) is wiped immediately.
        assert auth_login._PENDING_LOGIN is None
        # OTP was never persisted to keyring.
        assert not mock_set_password.called


def test_otp_wiped_even_on_invalid_otp_error():
    with (
        patch.object(auth_login, "get_credentials", return_value=("22CS10001", "pw")),
        patch.object(auth_login, "get_security_answers", return_value={"Q?": "A"}),
        patch.object(auth_login.erp, "get_sessiontoken", return_value="tok"),
        patch.object(auth_login.erp, "get_secret_question", return_value="Q?"),
        patch.object(auth_login.erp, "request_otp"),
        patch.object(
            auth_login.erp, "signin", side_effect=RuntimeError("Invalid OTP")
        ),
    ):
        auth_login.request_otp_step()
        with pytest.raises(RuntimeError, match="Invalid OTP"):
            auth_login.submit_otp_step("000000")

        # Pending state remains for retry, but the OTP itself is wiped.
        assert auth_login._PENDING_LOGIN is not None
        assert "email_otp" not in auth_login._PENDING_LOGIN["login_details"]
        assert auth_login.is_logged_in() is False


def test_security_answer_required_and_live_fallback():
    with (
        patch.object(auth_login, "get_credentials", return_value=("22CS10001", "pw")),
        patch.object(auth_login, "get_security_answers", return_value={}),
        patch.object(auth_login.erp, "get_sessiontoken", return_value="tok"),
        patch.object(auth_login.erp, "get_secret_question", return_value="First school?"),
        patch.object(auth_login.erp, "request_otp") as mock_req_otp,
    ):
        with pytest.raises(auth_login.SecurityAnswerRequiredError) as exc:
            auth_login.request_otp_step()
        assert exc.value.question == "First school?"

        # Answering the pending question reuses the same token/session without
        # calling get_secret_question again (ERP rotates questions randomly).
        with patch.object(auth_login.erp, "get_secret_question") as mock_get_q:
            msg = auth_login.request_otp_step(security_answer="DPS")
            assert not mock_get_q.called
        assert "never stored" in msg
        assert mock_req_otp.called


def test_expired_pending_login_is_rejected_and_cleared():
    auth_login._PENDING_LOGIN = {
        "session": MagicMock(),
        "headers": {},
        "login_details": {"user_id": "22CS10001", "password": "pw"},
        "created_at": time.monotonic() - (auth_login.PENDING_OTP_TTL + 5),
    }
    with pytest.raises(RuntimeError, match="expired"):
        auth_login.submit_otp_step("123456")
    assert auth_login._PENDING_LOGIN is None


def test_is_logged_in_remote_check_clears_dead_session():
    fake_session = MagicMock()
    auth_login.SESSION = fake_session
    auth_login.SSO_TOKEN = "old"

    with patch.object(auth_login.erp, "session_alive", return_value=False):
        assert auth_login.is_logged_in(verify_remote=True) is False
    assert auth_login.SESSION is None
    assert auth_login.SSO_TOKEN is None


def test_timeout_session_applies_default_timeout():
    sess = auth_login._TimeoutSession(timeout=20)
    with patch("requests.Session.request", return_value=MagicMock()) as mock_req:
        sess.get("https://erp.iitkgp.ac.in/IIT_ERP3/")
        _, kwargs = mock_req.call_args
        assert kwargs["timeout"] == 20


def test_lazy_security_question_shorthand_match_and_ambiguity_guard():
    saved = {
        "fav food": "biryani",
        "fav sport": "cricket",
        "first school": "DPS",
    }
    with patch.object(auth_login, "get_security_answers", return_value=saved):
        assert (
            auth_login._lookup_security_answer("Name of first school attended", None)
            == "DPS"
        )
        assert (
            auth_login._lookup_security_answer("What is your favourite food?", None)
            == "biryani"
        )
        assert (
            auth_login._lookup_security_answer("What is your favourite sport?", None)
            == "cricket"
        )
        with pytest.raises(auth_login.SecurityAnswerRequiredError):
            auth_login._lookup_security_answer("What is your mother's maiden name?", None)

    ambiguous = {"fav": "biryani", "fav food": "dosa"}
    with patch.object(auth_login, "get_security_answers", return_value=ambiguous):
        with pytest.raises(auth_login.SecurityAnswerRequiredError):
            auth_login._lookup_security_answer("What is your favourite food?", None)


def test_clear_credentials_handles_missing_entries():
    with patch.object(
        credentials.keyring, "delete_password", side_effect=PasswordDeleteError("missing")
    ):
        credentials.clear_credentials()
