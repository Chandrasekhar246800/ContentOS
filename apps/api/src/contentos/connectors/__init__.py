"""Platform Connectors module boundary (Phase 4+: ContentSourceAdapter & Registry)."""

from typing import Any, Protocol


class ContentSourceAdapter(Protocol):
    """Typed protocol all platform connectors will implement in Phase 4+."""

    async def discover(self, query: str, cursor: str | None = None) -> dict[str, Any]:
        ...

    async def normalize(self, item: dict[str, Any]) -> dict[str, Any]:
        ...

    async def get_capabilities(self) -> dict[str, Any]:
        ...


MODULE_NAME = "connectors"
PHASE_STATUS = "foundation_interface_only"
