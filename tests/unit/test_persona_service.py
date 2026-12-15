"""Unit tests for Creator Onboarding validation, manual uploads, Persona compilation & locks."""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from contentos.intelligence.onboarding_service import (
    MAX_MANUAL_UPLOAD_BYTES,
    parse_manual_analytics_upload,
    validate_step_payload,
)
from contentos.intelligence.persona_service import (
    _build_deterministic_summary,
    _is_field_locked,
    _normalize_lock_paths,
    compute_version_diff,
)


def test_niche_validation_enforces_max_five_secondary_niches() -> None:
    bad = validate_step_payload(
        "niche",
        {
            "primary_niche": "AI Engineering",
            "secondary_niches": ["A", "B", "C", "D", "E", "F"],
            "topics_of_interest": ["Agents"],
            "topics_to_avoid": ["Crypto"],
            "areas_of_expertise": ["Python"],
            "preferred_categories": [],
        },
    )
    assert bad.valid is False
    assert any("secondary_niches" in err for err in bad.errors)

    good = validate_step_payload(
        "niche",
        {
            "primary_niche": "AI Engineering",
            "secondary_niches": ["A", "B", "C", "D", "E"],
            "topics_of_interest": ["Agents"],
            "topics_to_avoid": ["Crypto"],
            "areas_of_expertise": ["Python"],
            "preferred_categories": [],
        },
    )
    assert good.valid is True
    assert good.normalized_payload["secondary_niches"] == ["A", "B", "C", "D", "E"]


def test_manual_csv_import_sanitizes_and_preserves_missing_metrics() -> None:
    csv_data = (
        b"title,platform,views,likes,comments\n"
        b'"=cmd(\'calc\') Safe Deep Dive",youtube,12500,840,\n'
        b'"<script>alert(1)</script>Rag Tutorial",youtube,,320,40\n'
    )

    summary = parse_manual_analytics_upload(
        raw_bytes=csv_data,
        filename="channel_export.csv",
        content_type="text/csv",
    )
    assert summary.row_count == 2
    assert summary.is_observed_data is True
    assert not summary.sample_rows[0].title.startswith("=")
    assert "<script>" not in summary.sample_rows[1].title
    assert summary.sample_rows[0].comments is None  # missing metrics never fabricated
    assert summary.observed_totals["views"] == 12500
    assert summary.observed_totals["likes"] == 1160


def test_manual_upload_rejects_oversized_or_bad_extension() -> None:
    with pytest.raises(HTTPException) as exc_ext:
        parse_manual_analytics_upload(
            raw_bytes=b"hello",
            filename="payload.exe",
            content_type="application/octet-stream",
        )
    assert exc_ext.value.status_code == 400

    with pytest.raises(HTTPException) as exc_size:
        parse_manual_analytics_upload(
            raw_bytes=b"x" * (MAX_MANUAL_UPLOAD_BYTES + 10),
            filename="huge.json",
            content_type="application/json",
        )
    assert exc_size.value.status_code == 413

    json_bytes = json.dumps([{"title": "Video A", "views": 900}]).encode("utf-8")
    parsed_json = parse_manual_analytics_upload(raw_bytes=json_bytes, filename="stats.json")
    assert parsed_json.source_format == "json"
    assert parsed_json.observed_totals["views"] == 900


def test_persona_summary_diff_and_lock_helpers() -> None:
    sections = {
        "identity_data": {
            "creator_name": "Aarav",
            "primary_content_platform": "youtube",
            "primary_language": "Telugu",
        },
        "niche_data": {"primary_niche": "Local AI", "topics_to_avoid": ["Crypto hype"]},
        "audience_data": {"audience_knowledge_level": "intermediate"},
        "constraints_data": {"videos_per_week": 3},
        "goals_data": {"primary_goal": "authority_building"},
    }
    summary = _build_deterministic_summary(sections)
    assert "Aarav" in summary
    assert "Telugu" in summary
    assert "Crypto hype" in summary

    locks = _normalize_lock_paths([" niche_data.topics_to_avoid ", "summary_text", "summary_text"])
    assert locks == ["niche_data.topics_to_avoid", "summary_text"]
    assert _is_field_locked(set(locks), "niche_data", "topics_to_avoid") is True
    assert _is_field_locked(set(locks), "niche_data", "primary_niche") is False

    v1 = SimpleNamespace(
        id=uuid.uuid4(),
        summary_text="Old summary",
        identity_data={"creator_name": "Aarav"},
        niche_data={"primary_niche": "Local AI", "topics_to_avoid": ["Crypto hype"]},
        audience_data={},
        style_data={},
        personality_data={},
        constraints_data={"videos_per_week": 3},
        goals_data={},
        competitors_data={},
    )
    v2 = SimpleNamespace(
        id=uuid.uuid4(),
        summary_text="New summary",
        identity_data={"creator_name": "Aarav"},
        niche_data={"primary_niche": "Applied AI Systems", "topics_to_avoid": ["Crypto hype"]},
        audience_data={},
        style_data={},
        personality_data={},
        constraints_data={"videos_per_week": 4},
        goals_data={},
        competitors_data={},
    )
    diffs = compute_version_diff(v1, v2, locked_fields=locks)  # type: ignore[arg-type]
    paths = {d.field_path: d for d in diffs}
    assert "summary_text" in paths and paths["summary_text"].locked_currently is True
    assert "niche_data.primary_niche" in paths
    assert "constraints_data.videos_per_week" in paths
