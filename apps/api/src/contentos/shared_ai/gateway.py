"""Centralized local-first Ollama AI Model Gateway with strict cloud guardrails."""

from __future__ import annotations

import asyncio
import json
import time
from enum import StrEnum
from typing import Any, Literal, TypeVar

import httpx
import structlog
from pydantic import BaseModel, Field, ValidationError

from contentos.infra.config import Settings
from contentos.shared_ai.prompts import (
    PERSONA_REFINEMENT_PROMPT_VERSION,
    PERSONA_REFINEMENT_SYSTEM_PROMPT,
    serialize_untrusted_payload,
)

logger = structlog.get_logger("contentos.shared_ai.gateway")

SchemaT = TypeVar("SchemaT", bound=BaseModel)


class AITaskProfile(StrEnum):
    """Logical task routing profiles mapped to configured Ollama models."""

    GENERAL_REASONING = "general_reasoning"
    FAST_CLASSIFICATION = "fast_classification"
    CONTENT_ANALYSIS = "content_analysis"
    CONTENT_GENERATION = "content_generation"
    VALIDATION_EVALUATION = "validation_evaluation"
    EMBEDDINGS = "embeddings"


class CloudAIDisabledError(RuntimeError):
    """Raised if a cloud AI call is attempted while CLOUD_AI_ENABLED is false."""


class AIGatewayUnavailableError(RuntimeError):
    """Raised when local Ollama runtime or model cannot complete the request."""


class AIOutputValidationError(RuntimeError):
    """Raised when model output fails Pydantic schema validation or dimension check."""


class AiCallTelemetry(BaseModel):
    """Observability metadata captured for every AI gateway call."""

    provider: Literal["ollama", "deterministic_fallback"] = "ollama"
    task_profile: AITaskProfile
    model_name: str
    model_version: str | None = None
    prompt_version: str
    inference_duration_ms: int = 0
    tokens_in: int | None = None
    tokens_out: int | None = None
    status: Literal[
        "ok",
        "unavailable",
        "model_missing",
        "timeout",
        "invalid_output",
        "dimension_mismatch",
        "cloud_blocked",
    ]
    correlation_id: str | None = None
    detail: str | None = None


class OllamaHealthStatus(BaseModel):
    """Availability status returned by Ollama /api/tags check."""

    reachable: bool
    base_url: str
    cloud_ai_enabled: bool
    installed_models: list[str] = Field(default_factory=list)
    embedding_model_ready: bool = False
    general_model_ready: bool = False
    error: str | None = None


class EmbeddingResult(BaseModel):
    """Strict validated embedding outcome."""

    vector: list[float] | None = None
    status: Literal["generated", "unavailable", "dimension_mismatch"]
    model_name: str
    dimensions: int | None = None
    expected_dimensions: int
    telemetry: AiCallTelemetry


class PersonaRefinementProposal(BaseModel):
    """Validated structured output from local LLM persona refinement."""

    summary_text: str = Field(min_length=10, max_length=2000)
    proposed_updates: dict[str, dict[str, Any]] = Field(default_factory=dict)
    rationale: list[str] = Field(default_factory=list, max_length=8)


class AIModelGateway:
    """Single authorized gateway for all ContentOS AI inference and embedding operations."""

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._settings = settings
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=settings.OLLAMA_BASE_URL.rstrip("/"),
            timeout=httpx.Timeout(settings.OLLAMA_REQUEST_TIMEOUT_SECONDS),
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def assert_local_only(self, provider: str = "ollama") -> None:
        """Enforce global Ollama-first policy: block cloud inference unless explicitly enabled."""
        if provider != "ollama" and not self._settings.CLOUD_AI_ENABLED:
            raise CloudAIDisabledError(
                "External cloud AI providers are disabled (CLOUD_AI_ENABLED=false). "
                "Local Ollama inference is required without paid fallback."
            )

    def resolve_model(self, profile: AITaskProfile) -> str:
        """Map logical AI task profile to configured Ollama model name."""
        mapping = {
            AITaskProfile.GENERAL_REASONING: self._settings.OLLAMA_GENERAL_MODEL,
            AITaskProfile.FAST_CLASSIFICATION: self._settings.OLLAMA_FAST_MODEL,
            AITaskProfile.CONTENT_ANALYSIS: self._settings.OLLAMA_ANALYSIS_MODEL,
            AITaskProfile.CONTENT_GENERATION: self._settings.OLLAMA_GENERATION_MODEL,
            AITaskProfile.VALIDATION_EVALUATION: self._settings.OLLAMA_VALIDATION_MODEL,
            AITaskProfile.EMBEDDINGS: self._settings.OLLAMA_EMBEDDING_MODEL,
        }
        return mapping[profile]

    @staticmethod
    def _model_matches(configured_name: str, installed_names: list[str]) -> bool:
        if configured_name in installed_names:
            return True
        base = configured_name.split(":", 1)[0]
        return any(name == base or name.startswith(f"{base}:") for name in installed_names)

    async def check_health(self) -> OllamaHealthStatus:
        """Probe Ollama /api/tags without failing when Ollama daemon is offline."""
        general_model = self.resolve_model(AITaskProfile.GENERAL_REASONING)
        embed_model = self.resolve_model(AITaskProfile.EMBEDDINGS)
        try:
            response = await self._client.get(
                "/api/tags",
                timeout=min(5.0, self._settings.OLLAMA_REQUEST_TIMEOUT_SECONDS),
            )
            response.raise_for_status()
            data = response.json()
            models = [
                str(m.get("name", "")).strip()
                for m in data.get("models", [])
                if isinstance(m, dict) and m.get("name")
            ]
            return OllamaHealthStatus(
                reachable=True,
                base_url=self._settings.OLLAMA_BASE_URL,
                cloud_ai_enabled=self._settings.CLOUD_AI_ENABLED,
                installed_models=models,
                embedding_model_ready=self._model_matches(embed_model, models),
                general_model_ready=self._model_matches(general_model, models),
            )
        except Exception as exc:
            return OllamaHealthStatus(
                reachable=False,
                base_url=self._settings.OLLAMA_BASE_URL,
                cloud_ai_enabled=self._settings.CLOUD_AI_ENABLED,
                error=type(exc).__name__,
            )

    async def _post_with_retry(
        self,
        path: str,
        payload: dict[str, Any],
        *,
        correlation_id: str | None = None,
    ) -> dict[str, Any]:
        """POST to Ollama with bounded retries; never falls back to external cloud APIs."""
        last_exc: Exception | None = None
        attempts = self._settings.OLLAMA_MAX_RETRIES + 1
        for attempt in range(1, attempts + 1):
            try:
                response = await self._client.post(path, json=payload)
                if response.status_code == 404:
                    detail = response.text[:240]
                    raise AIGatewayUnavailableError(f"Ollama endpoint or model missing: {detail}")
                response.raise_for_status()
                body = response.json()
                if not isinstance(body, dict):
                    raise AIOutputValidationError("Ollama response payload must be a JSON object.")
                return body
            except httpx.TimeoutException as exc:
                last_exc = exc
                logger.warning(
                    "ollama_request_timeout",
                    path=path,
                    attempt=attempt,
                    correlation_id=correlation_id,
                )
            except httpx.ConnectError as exc:
                last_exc = exc
                logger.warning(
                    "ollama_connection_unavailable",
                    path=path,
                    attempt=attempt,
                    correlation_id=correlation_id,
                )
                break
            except AIGatewayUnavailableError:
                raise
            except httpx.HTTPStatusError as exc:
                last_exc = exc
                if 400 <= exc.response.status_code < 500:
                    raise AIGatewayUnavailableError(
                        f"Ollama client error HTTP {exc.response.status_code}"
                    ) from exc
            if attempt < attempts:
                await asyncio.sleep(0.15 * attempt)

        if isinstance(last_exc, httpx.TimeoutException):
            raise TimeoutError("Ollama inference request timed out.") from last_exc
        raise AIGatewayUnavailableError(
            f"Ollama runtime unreachable ({type(last_exc).__name__ if last_exc else 'unknown'})."
        )

    @staticmethod
    def _strip_json_fences(raw_text: str) -> str:
        text = raw_text.strip()
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        return text

    async def generate_structured(
        self,
        *,
        profile: AITaskProfile,
        system_prompt: str,
        user_payload: dict[str, Any],
        schema: type[SchemaT],
        prompt_version: str,
        correlation_id: str | None = None,
        provider: str = "ollama",
    ) -> tuple[SchemaT, AiCallTelemetry]:
        """Generate structured JSON via local Ollama and validate against Pydantic schema."""
        self.assert_local_only(provider=provider)
        model_name = self.resolve_model(profile)
        started = time.perf_counter()
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": serialize_untrusted_payload(user_payload)},
        ]

        try:
            body = await self._post_with_retry(
                "/api/chat",
                {
                    "model": model_name,
                    "messages": messages,
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": 0.2},
                },
                correlation_id=correlation_id,
            )
            raw_content = str(body.get("message", {}).get("content", ""))
            parsed: SchemaT | None = None
            try:
                parsed = schema.model_validate_json(self._strip_json_fences(raw_content))
            except (ValidationError, json.JSONDecodeError) as first_err:
                # Single bounded JSON repair pass against the same local Ollama model
                repair_body = await self._post_with_retry(
                    "/api/chat",
                    {
                        "model": model_name,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {
                                "role": "user",
                                "content": (
                                    "Repair the following malformed JSON so it matches the exact "
                                    "schema and return ONLY valid JSON:\n"
                                    f"{self._strip_json_fences(raw_content)[:2000]}"
                                ),
                            },
                        ],
                        "stream": False,
                        "format": "json",
                        "options": {"temperature": 0.0},
                    },
                    correlation_id=correlation_id,
                )
                repaired_content = str(repair_body.get("message", {}).get("content", ""))
                try:
                    parsed = schema.model_validate_json(self._strip_json_fences(repaired_content))
                except (ValidationError, json.JSONDecodeError) as repair_err:
                    raise AIOutputValidationError(
                        f"Ollama JSON failed validation: {first_err}"
                    ) from repair_err

            duration_ms = int((time.perf_counter() - started) * 1000)
            telemetry = AiCallTelemetry(
                provider="ollama",
                task_profile=profile,
                model_name=model_name,
                model_version=str(body.get("model") or model_name),
                prompt_version=prompt_version,
                inference_duration_ms=duration_ms,
                tokens_in=body.get("prompt_eval_count"),
                tokens_out=body.get("eval_count"),
                status="ok",
                correlation_id=correlation_id,
            )
            logger.info(
                "ai_gateway_inference_ok",
                model_name=model_name,
                prompt_version=prompt_version,
                inference_duration_ms=duration_ms,
                correlation_id=correlation_id,
            )
            return parsed, telemetry

        except TimeoutError as exc:
            raise AIGatewayUnavailableError("Local Ollama inference timed out.") from exc

    async def generate_persona_refinement(
        self,
        *,
        persona_context: dict[str, Any],
        locked_fields: list[str],
        correlation_id: str | None = None,
    ) -> tuple[PersonaRefinementProposal, AiCallTelemetry]:
        """Request optional persona refinement proposal via local Ollama."""
        return await self.generate_structured(
            profile=AITaskProfile.GENERAL_REASONING,
            system_prompt=PERSONA_REFINEMENT_SYSTEM_PROMPT,
            user_payload={
                "locked_fields": locked_fields,
                "persona": persona_context,
            },
            schema=PersonaRefinementProposal,
            prompt_version=PERSONA_REFINEMENT_PROMPT_VERSION,
            correlation_id=correlation_id,
        )

    async def embed_text(
        self,
        text: str,
        *,
        correlation_id: str | None = None,
        provider: str = "ollama",
    ) -> EmbeddingResult:
        """Compute local Ollama embedding and strictly verify dimension compatibility."""
        self.assert_local_only(provider=provider)
        model_name = self.resolve_model(AITaskProfile.EMBEDDINGS)
        expected_dims = self._settings.OLLAMA_EMBEDDING_DIMENSIONS
        started = time.perf_counter()

        try:
            body: dict[str, Any]
            try:
                body = await self._post_with_retry(
                    "/api/embed",
                    {"model": model_name, "input": text},
                    correlation_id=correlation_id,
                )
            except AIGatewayUnavailableError as first_err:
                # Older Ollama servers expose /api/embeddings instead of /api/embed
                if "404" in str(first_err) or "missing" in str(first_err).lower():
                    body = await self._post_with_retry(
                        "/api/embeddings",
                        {"model": model_name, "prompt": text},
                        correlation_id=correlation_id,
                    )
                else:
                    raise

            raw_vector: Any = None
            if isinstance(body.get("embeddings"), list) and body["embeddings"]:
                raw_vector = body["embeddings"][0]
            elif isinstance(body.get("embedding"), list):
                raw_vector = body["embedding"]

            duration_ms = int((time.perf_counter() - started) * 1000)

            if not isinstance(raw_vector, list) or not raw_vector:
                return EmbeddingResult(
                    vector=None,
                    status="unavailable",
                    model_name=model_name,
                    dimensions=None,
                    expected_dimensions=expected_dims,
                    telemetry=AiCallTelemetry(
                        provider="ollama",
                        task_profile=AITaskProfile.EMBEDDINGS,
                        model_name=model_name,
                        prompt_version="embedding.v1",
                        inference_duration_ms=duration_ms,
                        status="unavailable",
                        correlation_id=correlation_id,
                        detail="Empty embedding vector returned by Ollama.",
                    ),
                )

            vector = [float(x) for x in raw_vector]
            actual_dims = len(vector)
            if actual_dims != expected_dims:
                logger.warning(
                    "ollama_embedding_dimension_mismatch",
                    model_name=model_name,
                    actual_dimensions=actual_dims,
                    expected_dimensions=expected_dims,
                    correlation_id=correlation_id,
                )
                return EmbeddingResult(
                    vector=None,
                    status="dimension_mismatch",
                    model_name=model_name,
                    dimensions=actual_dims,
                    expected_dimensions=expected_dims,
                    telemetry=AiCallTelemetry(
                        provider="ollama",
                        task_profile=AITaskProfile.EMBEDDINGS,
                        model_name=model_name,
                        prompt_version="embedding.v1",
                        inference_duration_ms=duration_ms,
                        status="dimension_mismatch",
                        correlation_id=correlation_id,
                        detail=(
                            f"Model produced {actual_dims} dimensions; "
                            f"schema requires {expected_dims}."
                        ),
                    ),
                )

            return EmbeddingResult(
                vector=vector,
                status="generated",
                model_name=model_name,
                dimensions=actual_dims,
                expected_dimensions=expected_dims,
                telemetry=AiCallTelemetry(
                    provider="ollama",
                    task_profile=AITaskProfile.EMBEDDINGS,
                    model_name=model_name,
                    prompt_version="embedding.v1",
                    inference_duration_ms=duration_ms,
                    status="ok",
                    correlation_id=correlation_id,
                ),
            )

        except (AIGatewayUnavailableError, TimeoutError, AIOutputValidationError) as exc:
            duration_ms = int((time.perf_counter() - started) * 1000)
            logger.info(
                "ollama_embedding_unavailable_graceful_degradation",
                model_name=model_name,
                reason=str(exc),
                correlation_id=correlation_id,
            )
            return EmbeddingResult(
                vector=None,
                status="unavailable",
                model_name=model_name,
                dimensions=None,
                expected_dimensions=expected_dims,
                telemetry=AiCallTelemetry(
                    provider="ollama",
                    task_profile=AITaskProfile.EMBEDDINGS,
                    model_name=model_name,
                    prompt_version="embedding.v1",
                    inference_duration_ms=duration_ms,
                    status="timeout" if isinstance(exc, TimeoutError) else "unavailable",
                    correlation_id=correlation_id,
                    detail=str(exc),
                ),
            )
