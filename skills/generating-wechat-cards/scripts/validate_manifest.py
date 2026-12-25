#!/usr/bin/env python3
"""Validate a manifest-driven WeChat card project."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any, Iterable

import yaml

from layout_engine import LAYOUT_VERSION, layout_fingerprint


PAGE_TYPES = {"cover", "standard", "comparison", "list", "summary"}
MAX_GENERATION_ROUNDS = 3
REQUIRED_FONT_FAMILY = "Maple Mono NF CN"
VALIDATION_PHASES = ("complete", "pre-generation")
WORKFLOW_STATES = {
    "draft",
    "script_review",
    "script_passed",
    "anchor_review",
    "anchor_passed",
    "generating",
    "reviewing",
    "revising",
    "passed",
    "limit_reached",
}
REQUIRED_PALETTE = {
    "background": "#FAFAF8",
    "surface": "#F0F0EE",
    "ink": "#0A0A08",
    "solid": "#000000",
    "accent": "#012FA7",
    "annotation": "#854953",
    "muted": "#747472",
    "divider": "#D1D1CF",
}
REQUIRED_LAYOUT = {
    "margin_x": 80,
    "margin_top": 72,
    "margin_bottom": 72,
    "block_gap": 24,
    "copy_to_divider_gap": 24,
    "divider_to_illustration_gap": 20,
    "illustration_to_footer_gap": 40,
    "min_illustration_share": 0.5,
}
PRE_GENERATION_STATES = {"generating", "revising"}
COMPLETE_STATES = {"generating", "reviewing", "revising", "passed", "limit_reached"}
PAGE_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*\Z")
FINAL_REVIEW_PATTERN = re.compile(r"reviews/final(?:-rev-(?!00)[0-9]{2})?\.yaml\Z")
SUPPORTED_RUNTIMES = {"antigravity", "codex"}
RUNTIME_PROVIDERS = {
    "antigravity": {"image-generator"},
    "codex": {"gpt-6.3-astra"},
}
RUNTIME_MODEL_PREFIXES = {
    "antigravity": "nano-banana",
    "codex": "gpt-6.3-astra",
}
FORBIDDEN_API_KEY_FIELDS = {"api_key", "api_key_env", "external_api_key"}
FORBIDDEN_SELF_REVIEWERS = {
    "self",
    "generator",
    "illustration-generator",
    "image-generator",
    "gpt-6.3-astra",
    "author",
    "drafter",
}
DELIVERY_ACTIVE_STATUSES = {"pending", "revising_after_delivery"}
STOP_REASON_CODES = {
    "set_generation_limit",
    "page_generation_limit",
    "consecutive_unresolved",
}


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        value = yaml.safe_load(handle)
    if not isinstance(value, dict):
        raise ValueError(f"{path}: expected a YAML mapping")
    return value


def safe_relative_path(value: object, field: str, errors: list[str]) -> Path | None:
    if not isinstance(value, str) or not value:
        errors.append(f"{field}: expected a non-empty relative path")
        return None
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        errors.append(f"{field}: path must stay inside the post directory")
        return None
    return path


def _resolved_project_path(
    project_dir: Path, path: Path | None, field: str, errors: list[str]
) -> Path | None:
    if path is None:
        return None
    root = project_dir.resolve()
    resolved = (root / path).resolve(strict=False)
    try:
        resolved.relative_to(root)
    except ValueError:
        errors.append(f"{field}: path must stay inside the post directory")
        return None
    return resolved


def _mapping(value: object, field: str, errors: list[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        errors.append(f"{field}: expected a mapping")
        return {}
    return value


def _required_string(mapping: dict[str, Any], key: str, field: str, errors: list[str]) -> None:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        errors.append(f"{field}: expected a non-empty string")


def _string_list(value: object, field: str, errors: list[str]) -> bool:
    valid = isinstance(value, list) and all(
        isinstance(item, str) and bool(item.strip()) for item in value
    )
    if not valid:
        errors.append(f"{field}: expected a list of non-empty strings")
    return valid


def _phase_state(value: object, field: str, phase: str, errors: list[str]) -> None:
    allowed = PRE_GENERATION_STATES if phase == "pre-generation" else COMPLETE_STATES
    if isinstance(value, str) and value in WORKFLOW_STATES and value not in allowed:
        errors.append(
            f"{field} is not valid for {phase}; expected one of: "
            f"{', '.join(sorted(allowed))}"
        )


def _workflow_state(value: object, field: str, errors: list[str]) -> None:
    if not isinstance(value, str) or value not in WORKFLOW_STATES:
        errors.append(f"{field} must be one of: {', '.join(sorted(WORKFLOW_STATES))}")


def _counter(value: object, field: str, minimum: int, maximum: int, errors: list[str]) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum:
        errors.append(f"{field} must be between {minimum} and {maximum}")


def _is_exact_integer(value: object, expected: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value == expected


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _load_project_yaml(path: Path, field: str, errors: list[str]) -> dict[str, Any] | None:
    if not path.is_file():
        errors.append(f"{field}: {path.name} does not exist")
        return None
    try:
        return load_yaml(path)
    except (OSError, ValueError, yaml.YAMLError) as error:
        errors.append(f"{field}: {error}")
        return None


def _canonical_relative_path(
    value: object,
    expected: str,
    field: str,
    errors: list[str],
) -> Path | None:
    path = safe_relative_path(value, field, errors)
    if path is not None and path.as_posix() != expected:
        errors.append(f"{field} must be exactly {expected}")
    return path


def _output_uses_symlink(project_dir: Path, relative: Path) -> bool:
    current = project_dir
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            return True
    return False


def _validate_independent_reviewer(
    reviewer: object,
    field: str,
    generator_provider: str | None,
    errors: list[str],
) -> None:
    if not isinstance(reviewer, str) or not reviewer.strip():
        return
    normalized = reviewer.strip().lower()
    blocked = set(FORBIDDEN_SELF_REVIEWERS)
    if isinstance(generator_provider, str) and generator_provider.strip():
        blocked.add(generator_provider.strip().lower())
    if normalized in blocked:
        errors.append(
            f"{field} must identify an independent reviewer, not {reviewer}"
        )


def _validate_image_generation(
    manifest: dict[str, Any], errors: list[str]
) -> str | None:
    if "image_generation" not in manifest or manifest["image_generation"] is None:
        return None
    config = _mapping(manifest.get("image_generation"), "image_generation", errors)
    if not isinstance(manifest.get("image_generation"), dict):
        return None
    if any(key in config for key in FORBIDDEN_API_KEY_FIELDS):
        errors.append(
            "image_generation must use built-in runtime capabilities without external API keys"
        )
    runtime = config.get("runtime")
    if not isinstance(runtime, str) or runtime not in SUPPORTED_RUNTIMES:
        errors.append(
            "image_generation.runtime must be one of: "
            f"{', '.join(sorted(SUPPORTED_RUNTIMES))}"
        )
    provider = config.get("provider")
    _required_string(config, "provider", "image_generation.provider", errors)
    if (
        isinstance(runtime, str)
        and runtime in RUNTIME_PROVIDERS
        and isinstance(provider, str)
        and provider.strip()
        and provider not in RUNTIME_PROVIDERS[runtime]
    ):
        errors.append(
            f"image_generation.provider for {runtime} must be one of: "
            f"{', '.join(sorted(RUNTIME_PROVIDERS[runtime]))}"
        )
    model_preference = config.get("model_preference")
    _required_string(
        config, "model_preference", "image_generation.model_preference", errors
    )
    if (
        isinstance(runtime, str)
        and runtime in RUNTIME_MODEL_PREFIXES
        and isinstance(model_preference, str)
        and model_preference.strip()
        and not model_preference.strip().lower().startswith(
            RUNTIME_MODEL_PREFIXES[runtime]
        )
    ):
        errors.append(
            f"image_generation.model_preference for {runtime} must start with "
            f"{RUNTIME_MODEL_PREFIXES[runtime]}"
        )
    return provider if isinstance(provider, str) and provider.strip() else None


def _stage_review(
    reviews: dict[str, Any],
    stage_name: str,
    generator_provider: str | None,
    errors: list[str],
) -> None:
    field = f"reviews.{stage_name}"
    stage = _mapping(reviews.get(stage_name), field, errors)
    if stage.get("status") != "passed":
        errors.append(f"{field}.status must be passed")
    _required_string(stage, "reviewer", f"{field}.reviewer", errors)
    _validate_independent_reviewer(
        stage.get("reviewer"), f"{field}.reviewer", generator_provider, errors
    )
    _required_string(stage, "reviewed_at", f"{field}.reviewed_at", errors)
    if stage_name == "anchor" and "reused_brand_anchor" in stage:
        if not isinstance(stage["reused_brand_anchor"], bool):
            errors.append("reviews.anchor.reused_brand_anchor must be true or false")


def _validate_delivery_and_finalization(
    project_dir: Path,
    manifest: dict[str, Any],
    post_status: object,
    register_artifact: Any,
    errors: list[str],
) -> None:
    delivery_raw = manifest.get("delivery")
    finalization_raw = manifest.get("finalization")
    if post_status in {"passed", "limit_reached"}:
        expected_delivery_status = (
            "auto_finalized"
            if post_status == "passed"
            else "auto_finalized_with_limitations"
        )
        expected_verdict = "pass" if post_status == "passed" else "limit_reached"
        delivery = _mapping(delivery_raw, "delivery", errors)
        if delivery.get("status") != expected_delivery_status:
            errors.append(
                f"delivery.status must be {expected_delivery_status} "
                f"when post.status is {post_status}"
            )
        _required_string(delivery, "finalized_at", "delivery.finalized_at", errors)
        final_review_relative = safe_relative_path(
            delivery.get("final_review"), "delivery.final_review", errors
        )
        if final_review_relative is not None:
            if FINAL_REVIEW_PATTERN.fullmatch(final_review_relative.as_posix()) is None:
                errors.append(
                    "delivery.final_review must match reviews/final.yaml or "
                    "reviews/final-rev-NN.yaml"
                )
            if _output_uses_symlink(project_dir, final_review_relative):
                errors.append("delivery.final_review: output path must not use symlinks")
        final_review_resolved = _resolved_project_path(
            project_dir, final_review_relative, "delivery.final_review", errors
        )
        register_artifact("delivery.final_review", final_review_resolved)
        if final_review_resolved is not None:
            final_doc = _load_project_yaml(
                final_review_resolved, "delivery.final_review", errors
            )
            if final_doc is not None:
                if final_doc.get("verdict") != expected_verdict:
                    errors.append(
                        f"delivery.final_review.verdict must be {expected_verdict}"
                    )
                if final_doc.get("delivery_status") != expected_delivery_status:
                    errors.append(
                        "delivery.final_review.delivery_status must be "
                        f"{expected_delivery_status}"
                    )

        finalization = _mapping(finalization_raw, "finalization", errors)
        if finalization.get("verdict") != expected_verdict:
            errors.append(f"finalization.verdict must be {expected_verdict}")
        _counter(
            finalization.get("generation_rounds_used"),
            "finalization.generation_rounds_used",
            1,
            MAX_GENERATION_ROUNDS,
            errors,
        )
        review_rounds = finalization.get("review_rounds")
        if (
            not isinstance(review_rounds, int)
            or isinstance(review_rounds, bool)
            or review_rounds < 1
        ):
            errors.append("finalization.review_rounds must be a positive integer")
        best_versions = finalization.get("best_versions")
        if (
            not isinstance(best_versions, list)
            or not best_versions
            or not all(isinstance(item, dict) for item in best_versions)
        ):
            errors.append(
                "finalization.best_versions must be a non-empty list of mappings"
            )
        if post_status == "passed":
            if finalization.get("stop_reason") is not None:
                errors.append(
                    "finalization.stop_reason must be null when post.status is passed"
                )
        else:
            stop_reason = _mapping(
                finalization.get("stop_reason"), "finalization.stop_reason", errors
            )
            if stop_reason.get("code") not in STOP_REASON_CODES:
                errors.append(
                    "finalization.stop_reason.code must be one of: "
                    f"{', '.join(sorted(STOP_REASON_CODES))}"
                )
            _required_string(
                stop_reason, "detail", "finalization.stop_reason.detail", errors
            )
    elif post_status in {"generating", "reviewing", "revising"} and delivery_raw is not None:
        delivery = _mapping(delivery_raw, "delivery", errors)
        if delivery.get("status") not in DELIVERY_ACTIVE_STATUSES:
            errors.append(
                "delivery.status must be one of: "
                f"{', '.join(sorted(DELIVERY_ACTIVE_STATUSES))} "
                f"while post.status is {post_status}"
            )


def _review_issue_ids(review: dict[str, Any]) -> set[str]:
    unresolved: set[str] = set()
    issue_groups: list[object] = [review.get("global_issues", [])]
    pages = review.get("pages", [])
    if isinstance(pages, list):
        for page in pages:
            if isinstance(page, dict):
                issue_groups.append(page.get("issues", []))
    for group in issue_groups:
        if not isinstance(group, list):
            continue
        for issue in group:
            if not isinstance(issue, dict) or issue.get("severity") == "minor":
                continue
            issue_id = issue.get("id")
            resolution = issue.get("resolution")
            if isinstance(issue_id, str) and issue_id and resolution in (
                None,
                "unresolved",
            ):
                unresolved.add(issue_id)
    return unresolved


def _check_round_reviews(
    project_dir: Path,
    phase: str,
    generator_provider: str | None,
    errors: list[str],
) -> None:
    review_paths = sorted((project_dir / "reviews").glob("round-*.yaml"))
    loaded_reviews: list[tuple[Path, dict[str, Any]]] = []
    for path in review_paths:
        try:
            review = load_yaml(path)
        except (OSError, ValueError, yaml.YAMLError) as error:
            errors.append(f"reviews/{path.name}: {error}")
            return
        loaded_reviews.append((path, review))
        reviewer = review.get("reviewer")
        if reviewer is not None:
            _validate_independent_reviewer(
                reviewer, f"reviews/{path.name}.reviewer", generator_provider, errors
            )

    if phase == "pre-generation" and len(loaded_reviews) >= 2:
        recent = [_review_issue_ids(review) for _, review in loaded_reviews[-2:]]
        for issue_id in sorted(recent[0] & recent[1]):
            errors.append(
                f"review issue {issue_id} is unresolved in two consecutive review rounds"
            )


def validate_project(
    project_dir: Path,
    phase: str = "complete",
    page_ids: Iterable[str] | None = None,
) -> list[str]:
    """Return all deterministic schema, counter, path, and file errors."""
    if phase not in VALIDATION_PHASES:
        raise ValueError(f"phase must be one of: {', '.join(VALIDATION_PHASES)}")
    project_dir = Path(project_dir)
    errors: list[str] = []
    manifest = _load_project_yaml(project_dir / "manifest.yaml", "manifest", errors)
    if manifest is None:
        return errors

    if "approvals" in manifest:
        errors.append(
            "approvals is obsolete; use reviews.script, reviews.anchor, and delivery instead"
        )

    post = _mapping(manifest.get("post"), "post", errors)
    for key in ("slug", "thesis"):
        _required_string(post, key, f"post.{key}", errors)
    _workflow_state(post.get("status"), "post.status", errors)
    _phase_state(post.get("status"), "post.status", phase, errors)
    generation_round = post.get("generation_round")
    max_generation_rounds = post.get("max_generation_rounds")
    _counter(generation_round, "post.generation_round", 0, MAX_GENERATION_ROUNDS, errors)
    if not _is_exact_integer(max_generation_rounds, MAX_GENERATION_ROUNDS):
        errors.append(
            f"post.max_generation_rounds must be exactly {MAX_GENERATION_ROUNDS}"
        )
    if (
        isinstance(generation_round, int)
        and not isinstance(generation_round, bool)
        and isinstance(max_generation_rounds, int)
        and not isinstance(max_generation_rounds, bool)
        and generation_round > max_generation_rounds
    ):
        errors.append(
            "post.generation_round must not exceed post.max_generation_rounds"
        )
    if (
        phase == "pre-generation"
        and isinstance(generation_round, int)
        and not isinstance(generation_round, bool)
        and generation_round >= MAX_GENERATION_ROUNDS
    ):
        errors.append("post.generation_round has reached the generation limit")

    generator_provider = _validate_image_generation(manifest, errors)

    reviews = _mapping(manifest.get("reviews"), "reviews", errors)
    for stage_name in ("script", "anchor"):
        _stage_review(reviews, stage_name, generator_provider, errors)

    source_relative = _canonical_relative_path(
        manifest.get("source"), "source.md", "source", errors
    )
    source_path = _resolved_project_path(project_dir, source_relative, "source", errors)
    visual_bible_relative = _canonical_relative_path(
        manifest.get("visual_bible"),
        "visual-bible.yaml",
        "visual_bible",
        errors,
    )
    visual_bible_path = _resolved_project_path(
        project_dir, visual_bible_relative, "visual_bible", errors
    )
    if source_path is not None and not source_path.is_file():
        errors.append(f"source: {source_relative.name} does not exist")

    visual_bible = None
    visual_layout: dict[str, Any] = {}
    if visual_bible_path is not None:
        visual_bible = _load_project_yaml(
            project_dir / visual_bible_path, "visual_bible", errors
        )
    if visual_bible is not None:
        canvas = _mapping(visual_bible.get("canvas"), "canvas", errors)
        if not _is_exact_integer(canvas.get("width"), 1080) or not _is_exact_integer(
            canvas.get("height"), 1440
        ):
            errors.append("canvas must be exactly 1080x1440")
        typography = _mapping(visual_bible.get("typography"), "typography", errors)
        if typography.get("family") != REQUIRED_FONT_FAMILY:
            errors.append(f"typography.family must be {REQUIRED_FONT_FAMILY}")
        palette = _mapping(visual_bible.get("palette"), "palette", errors)
        for token, expected in REQUIRED_PALETTE.items():
            if palette.get(token) != expected:
                errors.append(f"palette.{token} must be {expected}")
        visual_layout = _mapping(visual_bible.get("layout"), "layout", errors)
        for key, expected in REQUIRED_LAYOUT.items():
            value = visual_layout.get(key)
            valid = (
                _is_exact_integer(value, expected)
                if isinstance(expected, int)
                else _is_number(value) and value == expected
            )
            if not valid:
                errors.append(f"layout.{key} must be exactly {expected}")

    anchors = _mapping(manifest.get("anchors"), "anchors", errors)
    anchor_relatives: list[tuple[str, Path | None]] = []
    style_relative = _canonical_relative_path(
        anchors.get("style"), "style-anchor.png", "anchors.style", errors
    )
    anchor_relatives.append(("anchors.style", style_relative))
    character_enabled = False
    if visual_bible is not None:
        illustration_config = _mapping(
            visual_bible.get("illustration"), "illustration", errors
        )
        character_enabled_value = illustration_config.get("character_enabled")
        if not isinstance(character_enabled_value, bool):
            errors.append("illustration.character_enabled must be true or false")
        character_enabled = character_enabled_value is True
    if character_enabled:
        character_relative = _canonical_relative_path(
            anchors.get("character"),
            "character-sheet.png",
            "anchors.character",
            errors,
        )
        anchor_relatives.append(("anchors.character", character_relative))
    else:
        character_relative = None
    for field, relative in anchor_relatives:
        resolved = _resolved_project_path(project_dir, relative, field, errors)
        if resolved is not None and not resolved.is_file():
            errors.append(f"{field}: {relative.name} does not exist")

    pages = manifest.get("pages")
    if not isinstance(pages, list) or not pages:
        errors.append("pages: expected a non-empty list")
        return errors

    seen_page_ids: set[str] = set()
    declared_page_ids = {
        value.get("id")
        for value in pages
        if isinstance(value, dict) and isinstance(value.get("id"), str)
    }
    requested_page_ids = list(dict.fromkeys(page_ids or ()))
    target_page_ids = (
        set(requested_page_ids) if requested_page_ids else set(declared_page_ids)
    )
    for target_page_id in requested_page_ids:
        if target_page_id not in declared_page_ids:
            errors.append(f"unknown target page id: {target_page_id}")

    artifact_paths: dict[Path, str] = {}

    def register_artifact(field: str, resolved: Path | None) -> None:
        if resolved is None:
            return
        previous = artifact_paths.get(resolved)
        if previous is not None:
            errors.append(f"artifact paths must be unique: {field} aliases {previous}")
        else:
            artifact_paths[resolved] = field

    register_artifact("manifest", (project_dir / "manifest.yaml").resolve(strict=False))
    register_artifact("source", source_path)
    register_artifact("visual_bible", visual_bible_path)
    register_artifact(
        "anchors.style",
        _resolved_project_path(project_dir, style_relative, "anchors.style", errors),
    )
    if character_enabled:
        register_artifact(
            "anchors.character",
            _resolved_project_path(
                project_dir, character_relative, "anchors.character", errors
            ),
        )

    _validate_delivery_and_finalization(
        project_dir, manifest, post.get("status"), register_artifact, errors
    )

    required_page_strings = (
        "id",
        "title",
        "kicker",
        "subtitle",
        "body",
        "visual_metaphor",
        "illustration_prompt",
    )
    for index, value in enumerate(pages):
        field = f"pages[{index}]"
        page = _mapping(value, field, errors)
        if not isinstance(value, dict):
            continue

        for key in required_page_strings:
            _required_string(page, key, f"{field}.{key}", errors)
        valid_lists = {
            key: _string_list(page.get(key), f"{field}.{key}", errors)
            for key in ("emphasis", "must_keep", "compressible")
        }
        if valid_lists["must_keep"]:
            displayed_copy = [
                page[key]
                for key in ("title", "kicker", "subtitle", "body")
                if isinstance(page.get(key), str)
            ]
            if valid_lists["emphasis"]:
                displayed_copy.extend(page["emphasis"])
            for must_keep_index, must_keep in enumerate(page["must_keep"]):
                if not any(must_keep in copy for copy in displayed_copy):
                    errors.append(
                        f"{field}.must_keep[{must_keep_index}] must appear verbatim "
                        "in displayed copy"
                    )
        _workflow_state(page.get("status"), f"{field}.status", errors)

        page_id = page.get("id")
        if isinstance(page_id, str) and page_id:
            if page_id in seen_page_ids:
                errors.append(f"duplicate page id: {page_id}")
            seen_page_ids.add(page_id)
            if PAGE_ID_PATTERN.fullmatch(page_id) is None:
                errors.append(f"{field}.id must be a safe page-id segment")
        is_target = isinstance(page_id, str) and page_id in target_page_ids
        page_phase = (
            "pre-generation" if phase == "pre-generation" and is_target else "complete"
        )
        _phase_state(page.get("status"), f"{field}.status", page_phase, errors)

        page_type = page.get("type")
        if not isinstance(page_type, str):
            errors.append(f"{field}.type: expected a string")
        elif page_type not in PAGE_TYPES:
            errors.append(f"{field}.type must be one of: {', '.join(sorted(PAGE_TYPES))}")

        page_layout = _mapping(page.get("layout"), f"{field}.layout", errors)
        if not _is_exact_integer(page_layout.get("version"), LAYOUT_VERSION):
            errors.append(
                f"{field}.layout.version must be exactly {LAYOUT_VERSION}"
            )
        fingerprint = page_layout.get("fingerprint")
        if (
            visual_bible is not None
            and fingerprint != layout_fingerprint(page, visual_bible)
        ):
            errors.append(
                f"{field}.layout.fingerprint is stale; recalculate the layout"
            )
        for key in ("copy_bottom", "divider_y"):
            value = page_layout.get(key)
            if not isinstance(value, int) or isinstance(value, bool):
                errors.append(f"{field}.layout.{key} must be an integer")

        box = _mapping(
            page_layout.get("illustration_box"),
            f"{field}.layout.illustration_box",
            errors,
        )
        for key in ("x", "y", "width", "height"):
            value = box.get(key)
            if not isinstance(value, int) or isinstance(value, bool):
                errors.append(
                    f"{field}.layout.illustration_box.{key} must be an integer"
                )
        share = page_layout.get("illustration_share")
        if not _is_number(share):
            errors.append(f"{field}.layout.illustration_share must be a number")
        elif share < REQUIRED_LAYOUT["min_illustration_share"]:
            errors.append(
                f"{field}.layout.illustration_share must be at least "
                f"{REQUIRED_LAYOUT['min_illustration_share']}"
            )

        if all(
            isinstance(box.get(key), int) and not isinstance(box.get(key), bool)
            for key in ("x", "y", "width", "height")
        ):
            margin_x = REQUIRED_LAYOUT["margin_x"]
            expected_width = 1080 - 2 * margin_x
            if box["x"] != margin_x or box["width"] != expected_width:
                errors.append(
                    f"{field}.layout.illustration_box must use the horizontal "
                    "safe margins"
                )
            if (
                box["y"] < REQUIRED_LAYOUT["margin_top"]
                or box["height"] <= 0
                or box["y"] + box["height"] > 1440 - REQUIRED_LAYOUT["margin_bottom"]
            ):
                errors.append(
                    f"{field}.layout.illustration_box must stay inside the "
                    "vertical safe area"
                )
            copy_bottom = page_layout.get("copy_bottom")
            divider_y = page_layout.get("divider_y")
            if (
                isinstance(copy_bottom, int)
                and not isinstance(copy_bottom, bool)
                and isinstance(divider_y, int)
                and not isinstance(divider_y, bool)
                and not (
                    REQUIRED_LAYOUT["margin_top"]
                    <= copy_bottom
                    < divider_y
                    < box["y"]
                )
            ):
                errors.append(
                    f"{field}.layout must place copy before the divider and "
                    "illustration"
                )
            usable_height = (
                box["y"] + box["height"] - REQUIRED_LAYOUT["margin_top"]
            )
            if usable_height > 0 and _is_number(share):
                expected_share = round(box["height"] / usable_height, 4)
                if share != expected_share:
                    errors.append(
                        f"{field}.layout.illustration_share must match the "
                        "illustration box"
                    )

        image_generation_count = page.get("image_generation_count")
        max_image_generations = page.get("max_image_generations")
        _counter(
            image_generation_count,
            f"{field}.image_generation_count",
            0,
            MAX_GENERATION_ROUNDS,
            errors,
        )
        if not _is_exact_integer(max_image_generations, MAX_GENERATION_ROUNDS):
            errors.append(
                f"{field}.max_image_generations must be exactly {MAX_GENERATION_ROUNDS}"
            )
        if (
            isinstance(image_generation_count, int)
            and not isinstance(image_generation_count, bool)
            and isinstance(max_image_generations, int)
            and not isinstance(max_image_generations, bool)
            and image_generation_count > max_image_generations
        ):
            errors.append(
                f"{field}.image_generation_count must not exceed "
                f"{field}.max_image_generations"
            )
        if (
            phase == "pre-generation"
            and is_target
            and isinstance(image_generation_count, int)
            and not isinstance(image_generation_count, bool)
            and image_generation_count >= MAX_GENERATION_ROUNDS
        ):
            errors.append(
                f"{field}.image_generation_count has reached the generation limit"
            )

        illustration_relative = safe_relative_path(
            page.get("illustration"), f"{field}.illustration", errors
        )
        if illustration_relative is not None and isinstance(page_id, str):
            illustration_pattern = re.compile(
                rf"illustrations/{re.escape(page_id)}-v([0-9]{{2}})\.png\Z"
            )
            match = illustration_pattern.fullmatch(illustration_relative.as_posix())
            if match is None or match.group(1) == "00":
                errors.append(
                    f"{field}.illustration must match "
                    f"illustrations/{page_id}-vNN.png"
                )
        illustration = _resolved_project_path(
            project_dir, illustration_relative, f"{field}.illustration", errors
        )
        card_relative = safe_relative_path(page.get("card"), f"{field}.card", errors)
        if card_relative is not None and isinstance(page_id, str):
            expected_card = f"cards/{page_id}.png"
            if card_relative.as_posix() != expected_card:
                errors.append(f"{field}.card must be exactly {expected_card}")
        card = _resolved_project_path(
            project_dir, card_relative, f"{field}.card", errors
        )
        register_artifact(f"{field}.illustration", illustration)
        register_artifact(f"{field}.card", card)
        for output_field, relative in (
            (f"{field}.illustration", illustration_relative),
            (f"{field}.card", card_relative),
        ):
            if relative is not None and _output_uses_symlink(project_dir, relative):
                errors.append(f"{output_field}: output path must not use symlinks")
        illustration_requires_file = (
            illustration is not None
            and (phase == "complete" or not is_target or illustration.exists())
        )
        if illustration_requires_file and not illustration.is_file():
            errors.append(
                f"{field}.illustration: {illustration_relative.name} does not exist"
            )

    _check_round_reviews(project_dir, phase, generator_provider, errors)

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--phase",
        choices=VALIDATION_PHASES,
        default="complete",
        help="validation phase (default: complete)",
    )
    parser.add_argument(
        "--page-id",
        action="append",
        dest="page_ids",
        help="page to generate; repeat for multiple pages (default: all pages)",
    )
    parser.add_argument("project_dir", type=Path, help="post project directory")
    args = parser.parse_args(argv)

    errors = validate_project(
        args.project_dir,
        phase=args.phase,
        page_ids=args.page_ids,
    )
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print(f"OK: {args.project_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
