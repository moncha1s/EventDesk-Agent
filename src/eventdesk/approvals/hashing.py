"""Approval binding. An approval is valid only for the exact payload that was hashed."""

import hashlib
import json


def payload_sha256(kind: str, channel_id: str, body: str) -> str:
    canonical = json.dumps(
        {"kind": kind, "channel_id": channel_id, "body": body}, sort_keys=True, ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
