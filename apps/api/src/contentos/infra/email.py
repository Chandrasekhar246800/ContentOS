"""Provider-neutral transactional email delivery interface with dev/test capture."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, Protocol, cast

from redis.asyncio import Redis


@dataclass(slots=True)
class CapturedEmail:
    """Structured representation of an outbound transactional email."""

    to_email: str
    subject: str
    template_name: str
    token: str | None
    action_url: str | None
    metadata: dict[str, Any]
    sent_at: str


class EmailSender(Protocol):
    """Provider-neutral email sender protocol (external sending disabled in Phase 2)."""

    async def send(
        self,
        *,
        to_email: str,
        subject: str,
        template_name: str,
        token: str | None = None,
        action_url: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        ...

    async def list_captured(self, to_email: str | None = None) -> list[CapturedEmail]:
        ...


class DisabledProductionEmailSender:
    """Safe no-op production stub until an approved transactional sender is configured."""

    async def send(
        self,
        *,
        to_email: str,
        subject: str,
        template_name: str,
        token: str | None = None,
        action_url: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        # Intentionally does not transmit external email or expose raw tokens in production logs.
        _ = (to_email, subject, template_name, token, action_url, metadata)

    async def list_captured(self, to_email: str | None = None) -> list[CapturedEmail]:
        _ = to_email
        return []


class DevMailboxEmailSender:
    """Dev/test email adapter storing captured messages in Redis/memory (no external SMTP)."""

    def __init__(self, redis_client: Redis | None = None) -> None:
        self._redis = redis_client
        self._memory_box: list[CapturedEmail] = []

    async def send(
        self,
        *,
        to_email: str,
        subject: str,
        template_name: str,
        token: str | None = None,
        action_url: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        record = CapturedEmail(
            to_email=to_email.strip().lower(),
            subject=subject,
            template_name=template_name,
            token=token,
            action_url=action_url,
            metadata=metadata or {},
            sent_at=datetime.now(UTC).isoformat(),
        )
        self._memory_box.append(record)
        if self._redis is not None:
            key = f"dev:mailbox:{record.to_email}"
            await cast(Any, self._redis.lpush(key, json.dumps(asdict(record))))
            await cast(Any, self._redis.ltrim(key, 0, 19))
            await self._redis.expire(key, 600)

    async def list_captured(self, to_email: str | None = None) -> list[CapturedEmail]:
        if to_email and self._redis is not None:
            key = f"dev:mailbox:{to_email.strip().lower()}"
            raw_items = await cast(Any, self._redis.lrange(key, 0, 19))
            if raw_items:
                return [CapturedEmail(**json.loads(item)) for item in raw_items]
        if to_email:
            norm = to_email.strip().lower()
            return [item for item in reversed(self._memory_box) if item.to_email == norm]
        return list(reversed(self._memory_box))
