import socket
from unittest.mock import MagicMock
from urllib.error import URLError

import pytest
from pydantic import SecretStr
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError, SlackRequestError
from slack_sdk.web.slack_response import SlackResponse

from eventdesk.config import Settings
from eventdesk.integrations.base import (
    AmbiguousDelivery,
    IntegrationError,
    IntegrationUnavailable,
    SlackDelivery,
)
from eventdesk.integrations.slack import SlackApiClient, slack_client_from_settings

TOKEN = "xoxb-test-not-a-real-token"


def api_error(code: str | None, status: int = 200, headers: dict | None = None) -> SlackApiError:
    data = {"ok": False, "error": code} if code else {"ok": False}
    resp = SlackResponse(client=None, http_verb="POST", api_url="https://slack.com/api/x",
                         req_args={}, data=data, headers=headers or {}, status_code=status)
    return SlackApiError("failed", resp)


def mocked(side_effect=None, return_value=None) -> tuple[SlackApiClient, MagicMock]:
    web = MagicMock()
    web.chat_postMessage.side_effect = side_effect
    web.chat_postMessage.return_value = return_value
    return SlackApiClient(TOKEN, web_client=web), web


def test_post_success_returns_delivery():
    c, web = mocked(return_value={"ok": True, "channel": "C123", "ts": "1732.0001"})
    assert c.post_message("C123", "hi") == SlackDelivery(channel_id="C123", ts="1732.0001")
    web.chat_postMessage.assert_called_once_with(channel="C123", text="hi")


def test_ratelimited_is_error_with_retry_after_and_no_retry():
    c, web = mocked(side_effect=api_error("ratelimited", 429, {"Retry-After": "30"}))
    with pytest.raises(IntegrationError) as ei:
        c.post_message("C1", "hi")
    assert type(ei.value) is IntegrationError
    assert "30" in str(ei.value)
    assert web.chat_postMessage.call_count == 1


@pytest.mark.parametrize("code,hint", [
    ("not_in_channel", "invite"),
    ("channel_not_found", "SLACK_CHANNEL_ID"),
    ("invalid_auth", "SLACK_BOT_TOKEN"),
    ("missing_scope", "chat:write"),
])
def test_config_errors_are_unavailable(code, hint):
    c, _ = mocked(side_effect=api_error(code))
    with pytest.raises(IntegrationUnavailable, match=hint) as ei:
        c.post_message("C1", "hi")
    assert TOKEN not in str(ei.value)


def test_other_api_error_is_integration_error():
    c, _ = mocked(side_effect=api_error("msg_too_long"))
    with pytest.raises(IntegrationError) as ei:
        c.post_message("C1", "hi")
    assert type(ei.value) is IntegrationError


def test_server_error_is_ambiguous():
    c, _ = mocked(side_effect=api_error(None, 503))
    with pytest.raises(AmbiguousDelivery):
        c.post_message("C1", "hi")


@pytest.mark.parametrize("exc", [
    socket.timeout("timed out"), TimeoutError(), URLError(TimeoutError()),
    ConnectionResetError(), URLError(ConnectionResetError()),
])
def test_timeout_or_reset_is_ambiguous(exc):
    c, web = mocked(side_effect=exc)
    with pytest.raises(AmbiguousDelivery):
        c.post_message("C1", "hi")
    assert web.chat_postMessage.call_count == 1


@pytest.mark.parametrize("exc", [URLError(socket.gaierror()), URLError(ConnectionRefusedError())])
def test_unreached_is_plain_error(exc):
    c, _ = mocked(side_effect=exc)
    with pytest.raises(IntegrationError) as ei:
        c.post_message("C1", "hi")
    assert type(ei.value) is IntegrationError


def test_request_error_is_integration_error():
    c, _ = mocked(side_effect=SlackRequestError("bad"))
    with pytest.raises(IntegrationError):
        c.post_message("C1", "hi")


def test_real_webclient_has_no_retry_handlers_and_sends_once(monkeypatch):
    """With the real WebClient, a connection error after send must not trigger a re-send."""
    assert WebClient(token=TOKEN).retry_handlers, "sanity: slack_sdk retries by default"
    c = SlackApiClient(TOKEN)
    web = c._client
    assert isinstance(web, WebClient)
    assert web.retry_handlers == []
    assert web.timeout == 8
    calls = []

    def boom(url, req):
        calls.append(url)
        raise ConnectionResetError("reset by peer")

    monkeypatch.setattr(web, "_perform_urllib_http_request_internal", boom)
    with pytest.raises(AmbiguousDelivery):
        c.post_message("C1", "hi")
    assert len(calls) == 1


def test_factory_none_without_token():
    assert slack_client_from_settings(Settings(_env_file=None, slack_bot_token=SecretStr(""))) \
        is None
    made = slack_client_from_settings(Settings(_env_file=None, slack_bot_token=SecretStr(TOKEN),
                                               slack_allowed_channel_ids="CBOTTEST"))
    assert isinstance(made, SlackApiClient)


def test_allowlist_blocks_other_channels_without_calling_slack():
    from unittest.mock import MagicMock

    import pytest

    from eventdesk.integrations.base import IntegrationUnavailable
    from eventdesk.integrations.slack import SlackApiClient

    web = MagicMock()
    client = SlackApiClient("xoxb-test", web_client=web, allowed_channels=frozenset({"CBOTTEST"}))
    with pytest.raises(IntegrationUnavailable, match="not in SLACK_ALLOWED_CHANNEL_IDS"):
        client.post_message("CGENERAL", "hi")
    web.chat_postMessage.assert_not_called()


def test_factory_requires_allowlist():
    from eventdesk.config import Settings
    from eventdesk.integrations.slack import slack_client_from_settings

    no_list = Settings(_env_file=None, slack_bot_token="xoxb-test")
    assert slack_client_from_settings(no_list) is None
    ok = Settings(_env_file=None, slack_bot_token="xoxb-test", slack_allowed_channel_ids="CBOT")
    assert slack_client_from_settings(ok) is not None
