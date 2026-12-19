from unittest.mock import MagicMock, patch

import pytest

from iitkgp_erp_mcp.scrapers import browser, placements
from iitkgp_erp_mcp.utils import cache
from iitkgp_erp_mcp.utils.urls import resolve_erp_url


def test_resolve_erp_url_allows_erp_paths_and_https():
    assert (
        resolve_erp_url("Academic/notices.htm")
        == "https://erp.iitkgp.ac.in/Academic/notices.htm"
    )
    assert (
        resolve_erp_url(
            "NoticeView.jsp?id=1",
            base="https://erp.iitkgp.ac.in/TrainingPlacementSSO",
        )
        == "https://erp.iitkgp.ac.in/TrainingPlacementSSO/NoticeView.jsp?id=1"
    )
    assert (
        resolve_erp_url("https://erp.iitkgp.ac.in/Fees/student_fees.htm")
        == "https://erp.iitkgp.ac.in/Fees/student_fees.htm"
    )


@pytest.mark.parametrize(
    "bad_url",
    [
        "https://evil.example/steal",
        "http://erp.iitkgp.ac.in/Academic/notices.htm",
        "https://erp.iitkgp.ac.in@evil.example/",
        "https://erp.iitkgp.ac.in.evil.example/",
        "javascript:alert(1)",
        "file:///etc/passwd",
        "",
    ],
)
def test_resolve_erp_url_blocks_off_origin_and_bad_schemes(bad_url):
    with pytest.raises(ValueError):
        resolve_erp_url(bad_url)


def test_browse_page_blocks_off_origin_without_sending_cookies():
    mock_session = MagicMock()
    with patch("iitkgp_erp_mcp.auth.login.get_session", return_value=mock_session):
        with pytest.raises(ValueError, match="off-origin"):
            browser.browse_page("https://evil.example/collect")
    assert not mock_session.get.called


def test_fetch_notice_detail_blocks_off_origin_without_sending_cookies():
    mock_session = MagicMock()
    with patch("iitkgp_erp_mcp.auth.login.get_session", return_value=mock_session):
        with pytest.raises(ValueError, match="off-origin"):
            placements.fetch_notice_detail("https://evil.example/phish")
    assert not mock_session.get.called


def test_erp_get_catches_noaccess_redirect_and_redacts_token():
    from iitkgp_erp_mcp.auth import login as auth_login

    mock_resp = MagicMock()
    mock_resp.url = "https://erp.iitkgp.ac.in/noAccess.html?link=foo"
    mock_resp.raise_for_status = MagicMock()

    mock_session = MagicMock()
    mock_session.get.return_value = mock_resp

    with (
        patch.object(auth_login, "get_session", return_value=mock_session),
        patch.object(auth_login, "get_sso_token", return_value="SECRET_TOKEN"),
    ):
        with pytest.raises(RuntimeError, match="noAccess.html") as exc:
            auth_login.erp_get("Academic/something.htm?ssoToken=SECRET_TOKEN")
        assert "SECRET_TOKEN" not in str(exc.value)
        assert "<REDACTED>" in str(exc.value)


def test_cache_key_validation_and_corrupt_json(tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path)

    with pytest.raises(ValueError):
        cache.get("../escape")
    with pytest.raises(ValueError):
        cache.set("a/b", {"x": 1})

    cache.set("grades", [{"code": "CS10001"}], ttl=60)
    assert cache.get("grades") == [{"code": "CS10001"}]

    corrupt = tmp_path / "grades.json"
    corrupt.write_text("{not valid json", encoding="utf-8")
    assert cache.get("grades") is None
    assert not corrupt.exists()
