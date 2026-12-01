"""Slack adapter: post a message with a bot token (scope `chat:write`).

Sends are never retried automatically: slack_sdk's default retry handlers (in 3.48 the default is
a ConnectionErrorRetryHandler that silently re-sends after connection failures) are disabled by
passing `retry_handlers=[]`. A send whose outcome is unknown raises AmbiguousDelivery so the caller
can record delivery as "unknown" instead of retrying. Error messages never contain the token.
"""

from __future__ import annotations

import socket
from typing import TYPE_CHECKING, Any
from urllib.error import URLError

from eventdesk.integrations.base import (
    AmbiguousDelivery,
    IntegrationError,
    IntegrationUnavailable,
    SlackDelivery,
)

if TYPE_CHECKING:
    from eventdesk.config import Settings

DEFAULT_TIMEOUT_S = 8

_AUTH_ERRORS = {
    "invalid_auth": "Slack rejected the bot token (invalid_auth). "
    "Check SLACK_BOT_TOKEN (xoxb-...).",
    "not_authed": "No Slack bot token was sent (not_authed). Set SLACK_BOT_TOKEN.",
    "account_inactive": "The Slack bot token belongs to a deactivated app or user. Reinstall the "
    "app and update SLACK_BOT_TOKEN.",
    "token_revoked": "The Slack bot token was revoked. Reinstall the app and update "
    "SLACK_BOT_TOKEN.",
    "token_expired": "The Slack bot token expired. Reinstall the app and update SLACK_BOT_TOKEN.",
    "missing_scope": "The Slack app lacks the chat:write scope. Add it under OAuth & Permissions, "
    "reinstall the app, and update SLACK_BOT_TOKEN.",
    "not_in_channel": "The EventDesk bot is not in that channel. Invite it there with "
    "/invite @<bot name>.",
    "channel_not_found": "Slack channel not found. Check SLACK_CHANNEL_ID (the C... id from the "
    "channel details) and, for private channels, invite the bot.",
    "is_archived": "That Slack channel is archived. Unarchive it or choose another channel.",
    "restricted_action": "Posting in that Slack channel is restricted by workspace settings.",
}

# Errors where Slack received the request but definitely did not post it.
_REJECTED = {
    "msg_too_long": "The Slack message is too long.",
    "no_text": "The Slack message is empty.",
    "invalid_blocks": "The Slack message has invalid formatting.",
}


def _is_unreached(exc: BaseException) -> bool:
    """True when the request clearly never reached Slack (DNS failure, connection refused)."""
    reason = exc.reason if isinstance(exc, URLError) else exc
    return isinstance(reason, (socket.gaierror, ConnectionRefusedError))


def _is_timeout(exc: BaseException) -> bool:
    reason = exc.reason if isinstance(exc, URLError) else exc
    return isinstance(reason, (TimeoutError, socket.timeout))


class SlackApiClient:
    """SlackClient backed by slack_sdk's WebClient."""

    def __init__(
        self, token: str, *, timeout: int = DEFAULT_TIMEOUT_S, web_client: Any | None = None,
        allowed_channels: frozenset[str] | None = None,
    ) -> None:
        # None = no restriction (unit tests only); the settings factory always passes a set.
        self._allowed = allowed_channels
        if web_client is None:
            from slack_sdk import WebClient

            web_client = WebClient(token=token, timeout=timeout, retry_handlers=[])
        self._client = web_client
        self._timeout = timeout

    def post_message(self, channel_id: str, text: str) -> SlackDelivery:
        from slack_sdk.errors import SlackApiError, SlackClientError

        if self._allowed is not None and channel_id not in self._allowed:
            raise IntegrationUnavailable(
                f"Channel {channel_id} is not in SLACK_ALLOWED_CHANNEL_IDS; nothing was sent")

        try:
            resp = self._client.chat_postMessage(channel=channel_id, text=text)
        except SlackApiError as exc:
            raise self._map_api_error(exc, sending=True) from exc
        except SlackClientError as exc:
            raise IntegrationError("The Slack request was invalid and was not sent.") from exc
        except Exception as exc:  # network layer (urllib / socket)
            if _is_unreached(exc):
                raise IntegrationError(
                    "Could not connect to Slack; the message was not sent. Check the network."
                ) from exc
            what = f"timed out after {self._timeout}s" if _is_timeout(exc) else "connection failed"
            raise AmbiguousDelivery(
                f"Slack {what} after the request was sent; the message may or may not have "
                "been posted. Check the channel before sending again."
            ) from exc
        ts = resp.get("ts")
        if not ts:
            raise AmbiguousDelivery(
                "Slack accepted the request but returned no message timestamp; check the channel "
                "before sending again."
            )
        return SlackDelivery(channel_id=resp.get("channel") or channel_id, ts=str(ts))

    def verify(self) -> dict[str, str]:
        """Read-only token check (auth.test). Returns non-secret team/bot names."""
        from slack_sdk.errors import SlackApiError

        try:
            resp = self._client.auth_test()
        except SlackApiError as exc:
            raise self._map_api_error(exc, sending=False) from exc
        except Exception as exc:
            raise IntegrationError("Could not reach Slack to verify the token.") from exc
        return {"team": str(resp.get("team") or ""), "user": str(resp.get("user") or "")}

    @staticmethod
    def _map_api_error(exc: Any, *, sending: bool) -> IntegrationError:
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
        code = ""
        try:
            code = str(response.get("error") or "") if response is not None else ""
        except (ValueError, AttributeError):
            code = ""
        if code == "ratelimited" or status == 429:
            headers = getattr(response, "headers", None) or {}
            retry_after = headers.get("Retry-After") or headers.get("retry-after")
            when = f"retry after {retry_after}s" if retry_after else "retry later"
            return IntegrationError(
                f"Slack rate limit reached (ratelimited); the message was not sent, {when}."
            )
        if code in _AUTH_ERRORS:
            return IntegrationUnavailable(_AUTH_ERRORS[code])
        if code in _REJECTED:
            return IntegrationError(_REJECTED[code] + " It was not sent.")
        if sending and isinstance(status, int) and status >= 500:
            return AmbiguousDelivery(
                f"Slack returned a server error (HTTP {status}); the message may or may not have "
                "been posted. Check the channel before sending again."
            )
        label = code or (f"HTTP {status}" if status else "unknown error")
        return IntegrationError(f"Slack returned an error ({label}).")


def slack_client_from_settings(settings: Settings) -> SlackApiClient | None:
    """None unless SLACK_BOT_TOKEN and SLACK_ALLOWED_CHANNEL_IDS are both set.

    The client can only post to the allowlisted channels (the demo uses #bot-test only).
    """
    token = settings.slack_bot_token.get_secret_value().strip()
    allowed = frozenset(c.strip() for c in settings.slack_allowed_channel_ids.split(",")
                        if c.strip())
    if not token or not allowed:
        return None
    return SlackApiClient(token, allowed_channels=allowed)
