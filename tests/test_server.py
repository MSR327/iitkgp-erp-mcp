import asyncio
from unittest.mock import patch

from iitkgp_erp_mcp import server


def test_server_registers_28_tools():
    tools = asyncio.run(server.mcp.list_tools())
    assert len(tools) == 28
    names = {t.name for t in tools}
    assert "erp_login" in names
    assert "erp_logout" in names
    assert "browse_erp_page" in names
    assert "get_registered_subjects" in names


def test_erp_login_tool_two_step_message():
    with patch.object(server, "login", return_value=("otp_requested", None)) as mock_login:
        out = server.erp_login()
        assert "OTP sent" in out
        assert "never stored" in out
        mock_login.assert_called_once_with(otp_input=None, security_answer=None)

    with patch.object(server, "login", return_value=("authenticated", object())) as mock_login:
        out = server.erp_login(otp="123456")
        assert out == "Successfully logged in to ERP."
        mock_login.assert_called_once_with(otp_input="123456", security_answer=None)


def test_can_i_skip_respects_custom_threshold():
    records = [
        {
            "code": "CS20001",
            "name": "Algorithms",
            "type": "Core",
            "total_classes": 20,
            "present": 16,
            "percentage": 80.0,
        }
    ]
    with (
        patch.object(server, "is_logged_in", return_value=True),
        patch.object(server, "_get_attendance_cached", return_value=records),
    ):
        out_80 = server.can_i_skip("CS20001", threshold=80.0)
        assert "skip 0 more classes" in out_80

        out_75 = server.can_i_skip("CS20001", threshold=75.0)
        assert "skip 1 more classes" in out_75
