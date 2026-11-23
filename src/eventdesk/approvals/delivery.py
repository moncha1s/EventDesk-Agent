"""Slack client dependency for the approve endpoint. Tests override `get_slack_client`."""

from eventdesk.config import get_settings
from eventdesk.integrations.base import SlackClient


def get_slack_client() -> SlackClient | None:
    """The configured Slack client, or None when Slack is not configured (or not installed)."""
    try:
        from eventdesk.integrations.slack import slack_client_from_settings
    except ImportError:
        return None
    return slack_client_from_settings(get_settings())
