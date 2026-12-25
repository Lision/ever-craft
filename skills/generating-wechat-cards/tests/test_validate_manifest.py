import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml
from PIL import Image

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))
from layout_engine import layout_fingerprint
from validate_manifest import validate_project


EXPECTED_PALETTE = {
    "background": "#FAFAF8",
    "surface": "#F0F0EE",
    "ink": "#0A0A08",
    "solid": "#000000",
    "accent": "#012FA7",
    "annotation": "#854953",
    "muted": "#747472",
    "divider": "#D1D1CF",
}


class ManifestValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project = Path(self.temp_dir.name)
        fixture = SKILL_DIR / "tests" / "fixtures"
        for name in ("source.md", "manifest.yaml", "visual-bible.yaml"):
            shutil.copy2(fixture / name, self.project / name)
        (self.project / "illustrations").mkdir()
        Image.new("RGB", (64, 64), "white").save(self.project / "style-anchor.png")
        Image.new("RGB", (64, 64), "white").save(
            self.project / "character-sheet.png"
        )
        for page_id in ("p01", "p02"):
            Image.new("RGB", (800, 520), "white").save(
                self.project / "illustrations" / f"{page_id}-v01.png"
            )

    def tearDown(self):
        self.temp_dir.cleanup()

    def mutate(self, filename, callback):
        path = self.project / filename
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        callback(data)
        path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def assert_error_contains(self, text):
        self.assertTrue(any(text in error for error in validate_project(self.project)))

    def refresh_layout_fingerprints(self):
        manifest_path = self.project / "manifest.yaml"
        visual_bible = yaml.safe_load(
            (self.project / "visual-bible.yaml").read_text(encoding="utf-8")
        )
        manifest = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
        for page in manifest["pages"]:
            page["layout"]["fingerprint"] = layout_fingerprint(page, visual_bible)
        manifest_path.write_text(
            yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False),
            encoding="utf-8",
        )

    def test_valid_project_has_no_errors(self):
        self.assertEqual(validate_project(self.project), [])

    def test_rejects_canvas_other_than_1080_by_1440(self):
        self.mutate("visual-bible.yaml", lambda data: data["canvas"].update(width=1200))
        self.assert_error_contains("canvas must be exactly 1080x1440")

    def test_canvas_dimensions_require_actual_integers(self):
        for dimension, expected in (("width", 1080), ("height", 1440)):
            for invalid in (float(expected), True, False):
                with self.subTest(dimension=dimension, invalid=invalid):
                    self.mutate(
                        "visual-bible.yaml",
                        lambda data, dimension=dimension, invalid=invalid: data[
                            "canvas"
                        ].update({dimension: invalid}),
                    )
                    errors = validate_project(self.project)
                    self.mutate(
                        "visual-bible.yaml",
                        lambda data, dimension=dimension, expected=expected: data[
                            "canvas"
                        ].update({dimension: expected}),
                    )
                    self.assertTrue(
                        any("canvas must be exactly 1080x1440" in error for error in errors)
                    )

    def test_requires_maple_mono_nf_cn(self):
        self.mutate("visual-bible.yaml", lambda data: data["typography"].update(family="Arial"))
        self.assert_error_contains("typography.family must be Maple Mono NF CN")

    def test_rejects_wrong_value_for_every_palette_token(self):
        for token, expected in EXPECTED_PALETTE.items():
            with self.subTest(token=token):
                self.mutate(
                    "visual-bible.yaml",
                    lambda data, token=token: data["palette"].update({token: "wrong"}),
                )
                self.assert_error_contains(f"palette.{token} must be {expected}")
                self.mutate(
                    "visual-bible.yaml",
                    lambda data, token=token, expected=expected: data["palette"].update(
                        {token: expected}
                    ),
                )

    def test_requires_every_palette_token(self):
        for token, expected in EXPECTED_PALETTE.items():
            with self.subTest(token=token):
                self.mutate(
                    "visual-bible.yaml",
                    lambda data, token=token: data["palette"].pop(token),
                )
                self.assert_error_contains(f"palette.{token} must be {expected}")
                self.mutate(
                    "visual-bible.yaml",
                    lambda data, token=token, expected=expected: data["palette"].update(
                        {token: expected}
                    ),
                )

    def test_requires_current_calculated_layout(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][0].pop("layout"),
        )
        self.assert_error_contains("pages[0].layout: expected a mapping")

    def test_copy_change_makes_layout_fingerprint_stale(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][0].update(body="修改后的正文"),
        )
        self.assert_error_contains(
            "pages[0].layout.fingerprint is stale; recalculate the layout"
        )

    def test_rejects_illustration_share_below_half(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][0]["layout"].update(
                illustration_box={
                    "x": 80,
                    "y": 900,
                    "width": 920,
                    "height": 398,
                },
                illustration_share=0.4,
            ),
        )
        self.assert_error_contains(
            "pages[0].layout.illustration_share must be at least 0.5"
        )

    def test_layout_contract_is_fixed(self):
        expected = {
            "margin_x": 80,
            "margin_top": 72,
            "margin_bottom": 72,
            "block_gap": 24,
            "copy_to_divider_gap": 24,
            "divider_to_illustration_gap": 20,
            "illustration_to_footer_gap": 40,
            "min_illustration_share": 0.5,
        }
        for key, value in expected.items():
            with self.subTest(key=key):
                invalid = True if isinstance(value, int) else 0.49
                self.mutate(
                    "visual-bible.yaml",
                    lambda data, key=key, invalid=invalid: data["layout"].update(
                        {key: invalid}
                    ),
                )
                self.assert_error_contains(f"layout.{key} must be exactly {value}")
                self.mutate(
                    "visual-bible.yaml",
                    lambda data, key=key, value=value: data["layout"].update(
                        {key: value}
                    ),
                )

    def test_rejects_duplicate_page_ids(self):
        self.mutate("manifest.yaml", lambda data: data["pages"][1].update(id="p01"))
        self.assert_error_contains("duplicate page id: p01")

    def test_empty_page_mapping_reports_every_required_field(self):
        self.mutate("manifest.yaml", lambda data: data.update(pages=[{}]))
        errors = validate_project(self.project)
        for field in (
            "id",
            "type",
            "title",
            "kicker",
            "subtitle",
            "body",
            "emphasis",
            "must_keep",
            "compressible",
            "visual_metaphor",
            "illustration_prompt",
            "image_generation_count",
            "max_image_generations",
            "illustration",
            "card",
            "status",
        ):
            with self.subTest(field=field):
                self.assertTrue(any(f"pages[0].{field}" in error for error in errors))

    def test_requires_subtitle_as_a_nonempty_string(self):
        for invalid in (None, "", [], 42):
            with self.subTest(invalid=invalid):
                self.mutate(
                    "manifest.yaml",
                    lambda data, invalid=invalid: data["pages"][0].update(
                        subtitle=invalid
                    ),
                )
                self.assert_error_contains(
                    "pages[0].subtitle: expected a non-empty string"
                )
                self.mutate(
                    "manifest.yaml",
                    lambda data: data["pages"][0].update(subtitle="有效副标题"),
                )

    def test_requires_copy_metadata_as_lists_of_nonempty_strings(self):
        for field in ("emphasis", "must_keep", "compressible"):
            invalid_values = (None, "text", ["ok", 42], ["ok", ""], ["ok", "   "])
            for invalid in invalid_values:
                with self.subTest(field=field, invalid=invalid):
                    self.mutate(
                        "manifest.yaml",
                        lambda data, field=field, invalid=invalid: data["pages"][0].update(
                            {field: invalid}
                        ),
                    )
                    self.assert_error_contains(
                        f"pages[0].{field}: expected a list of non-empty strings"
                    )
                    self.mutate(
                        "manifest.yaml",
                        lambda data, field=field: data["pages"][0].update({field: []}),
                    )

    def test_rejects_must_keep_absent_from_displayed_copy(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][0].update(must_keep=["必须逐字显示的句子"]),
        )

        self.assert_error_contains(
            "pages[0].must_keep[0] must appear verbatim in displayed copy"
        )

    def test_accepts_must_keep_present_in_any_displayed_copy_field(self):
        sentence = "必须逐字显示的句子"

        def put_sentence_in_field(data, field):
            page = data["pages"][0]
            page.update(
                title="标题",
                kicker="KICKER",
                subtitle="副标题",
                body="正文",
                emphasis=["强调"],
                must_keep=[sentence],
            )
            page[field] = [sentence] if field == "emphasis" else sentence

        for field in ("title", "kicker", "subtitle", "body", "emphasis"):
            with self.subTest(field=field):
                self.mutate(
                    "manifest.yaml",
                    lambda data, field=field: put_sentence_in_field(data, field),
                )
                self.refresh_layout_fingerprints()
                self.assertEqual(validate_project(self.project), [])

    def test_must_keep_validation_does_not_modify_manifest(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][0].update(must_keep=["未显示句子"]),
        )
        before = (self.project / "manifest.yaml").read_bytes()

        validate_project(self.project)

        self.assertEqual((self.project / "manifest.yaml").read_bytes(), before)

    def test_validation_does_not_modify_manifest(self):
        before = (self.project / "manifest.yaml").read_bytes()
        validate_project(self.project, phase="pre-generation", page_ids=["p01"])
        self.assertEqual((self.project / "manifest.yaml").read_bytes(), before)

    def test_rejects_unknown_page_type(self):
        self.mutate("manifest.yaml", lambda data: data["pages"][0].update(type="poster"))
        self.assert_error_contains("pages[0].type")

    def test_rejects_non_string_page_type_without_crashing(self):
        self.mutate("manifest.yaml", lambda data: data["pages"][0].update(type=[]))
        errors = validate_project(self.project)
        self.assertTrue(
            any("pages[0].type: expected a string" in error for error in errors)
        )

    def test_cli_reports_non_string_page_type_without_traceback(self):
        self.mutate("manifest.yaml", lambda data: data["pages"][0].update(type=[]))
        result = subprocess.run(
            [sys.executable, str(SKILL_DIR / "scripts" / "validate_manifest.py"), str(self.project)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("ERROR: pages[0].type: expected a string", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_rejects_generation_round_above_three(self):
        self.mutate("manifest.yaml", lambda data: data["post"].update(generation_round=4))
        self.assert_error_contains("post.generation_round must be between 0 and 3")

    def test_requires_post_max_generation_rounds_to_equal_three(self):
        self.mutate("manifest.yaml", lambda data: data["post"].update(max_generation_rounds=2))
        self.assert_error_contains("post.max_generation_rounds must be exactly 3")

    def test_post_max_generation_rounds_requires_an_actual_integer(self):
        for invalid in (3.0, True, False):
            with self.subTest(invalid=invalid):
                self.mutate(
                    "manifest.yaml",
                    lambda data, invalid=invalid: data["post"].update(
                        max_generation_rounds=invalid
                    ),
                )
                errors = validate_project(self.project)
                self.mutate(
                    "manifest.yaml",
                    lambda data: data["post"].update(max_generation_rounds=3),
                )
                self.assertTrue(
                    any(
                        "post.max_generation_rounds must be exactly 3" in error
                        for error in errors
                    )
                )

    def test_rejects_post_round_above_configured_maximum(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["post"].update(generation_round=3, max_generation_rounds=2),
        )
        self.assert_error_contains(
            "post.generation_round must not exceed post.max_generation_rounds"
        )

    def test_rejects_page_generation_count_above_three(self):
        self.mutate("manifest.yaml", lambda data: data["pages"][0].update(image_generation_count=4))
        self.assert_error_contains("pages[0].image_generation_count must be between 0 and 3")

    def test_requires_page_max_image_generations_to_equal_three(self):
        self.mutate(
            "manifest.yaml", lambda data: data["pages"][0].update(max_image_generations=2)
        )
        self.assert_error_contains("pages[0].max_image_generations must be exactly 3")

    def test_page_max_image_generations_requires_an_actual_integer(self):
        for invalid in (3.0, True, False):
            with self.subTest(invalid=invalid):
                self.mutate(
                    "manifest.yaml",
                    lambda data, invalid=invalid: data["pages"][0].update(
                        max_image_generations=invalid
                    ),
                )
                errors = validate_project(self.project)
                self.mutate(
                    "manifest.yaml",
                    lambda data: data["pages"][0].update(max_image_generations=3),
                )
                self.assertTrue(
                    any(
                        "pages[0].max_image_generations must be exactly 3" in error
                        for error in errors
                    )
                )

    def test_rejects_page_count_above_configured_maximum(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][0].update(
                image_generation_count=3, max_image_generations=2
            ),
        )
        self.assert_error_contains(
            "pages[0].image_generation_count must not exceed pages[0].max_image_generations"
        )

    def test_rejects_absolute_and_parent_paths(self):
        self.mutate("manifest.yaml", lambda data: data.update(source="../source.md"))
        self.assert_error_contains("source: path must stay inside the post directory")

    def test_rejects_source_symlink_resolving_outside_project(self):
        with tempfile.TemporaryDirectory() as external_dir:
            external_source = Path(external_dir) / "source.md"
            shutil.copy2(self.project / "source.md", external_source)
            (self.project / "source-link.md").symlink_to(external_source)
            self.mutate("manifest.yaml", lambda data: data.update(source="source-link.md"))
            self.assert_error_contains("source: path must stay inside the post directory")

    def test_rejects_visual_bible_symlink_resolving_outside_project(self):
        with tempfile.TemporaryDirectory() as external_dir:
            external_bible = Path(external_dir) / "visual-bible.yaml"
            shutil.copy2(self.project / "visual-bible.yaml", external_bible)
            (self.project / "visual-bible-link.yaml").symlink_to(external_bible)
            self.mutate(
                "manifest.yaml",
                lambda data: data.update(visual_bible="visual-bible-link.yaml"),
            )
            self.assert_error_contains(
                "visual_bible: path must stay inside the post directory"
            )

    def test_rejects_illustration_symlink_resolving_outside_project(self):
        with tempfile.TemporaryDirectory() as external_dir:
            external_image = Path(external_dir) / "p01-v01.png"
            shutil.copy2(self.project / "illustrations" / "p01-v01.png", external_image)
            (self.project / "illustrations" / "p01-link.png").symlink_to(external_image)
            self.mutate(
                "manifest.yaml",
                lambda data: data["pages"][0].update(
                    illustration="illustrations/p01-link.png"
                ),
            )
            self.assert_error_contains(
                "pages[0].illustration: path must stay inside the post directory"
            )

    def test_rejects_noncanonical_source_and_visual_bible_roles(self):
        for field, value, expected in (
            ("source", "article.md", "source must be exactly source.md"),
            (
                "visual_bible",
                "theme.yaml",
                "visual_bible must be exactly visual-bible.yaml",
            ),
        ):
            with self.subTest(field=field):
                self.mutate("manifest.yaml", lambda data: data.update({field: value}))
                self.assert_error_contains(expected)
                self.mutate(
                    "manifest.yaml",
                    lambda data: data.update(
                        {field: {"source": "source.md", "visual_bible": "visual-bible.yaml"}[field]}
                    ),
                )

    def test_rejects_card_paths_that_alias_canonical_inputs(self):
        for value in ("source.md", "manifest.yaml"):
            with self.subTest(value=value):
                self.mutate(
                    "manifest.yaml",
                    lambda data, value=value: data["pages"][0].update(card=value),
                )
                self.assert_error_contains("pages[0].card must be exactly cards/p01.png")
                self.mutate(
                    "manifest.yaml",
                    lambda data: data["pages"][0].update(card="cards/p01.png"),
                )

    def test_rejects_card_and_illustration_alias(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][0].update(card="illustrations/p01-v01.png"),
        )
        errors = validate_project(self.project)
        self.assertTrue(any("pages[0].card must be exactly cards/p01.png" in e for e in errors))
        self.assertTrue(any("artifact paths must be unique" in e for e in errors))

    def test_rejects_duplicate_card_paths(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][1].update(card="cards/p01.png"),
        )
        errors = validate_project(self.project)
        self.assertTrue(any("pages[1].card must be exactly cards/p02.png" in e for e in errors))
        self.assertTrue(any("artifact paths must be unique" in e for e in errors))

    def test_rejects_noncanonical_png_output_names(self):
        for field, value, expected in (
            ("card", "cards/p01.PNG", "pages[0].card must be exactly cards/p01.png"),
            (
                "illustration",
                "illustrations/p01.png",
                "pages[0].illustration must match illustrations/p01-vNN.png",
            ),
        ):
            with self.subTest(field=field):
                self.mutate(
                    "manifest.yaml",
                    lambda data, field=field, value=value: data["pages"][0].update(
                        {field: value}
                    ),
                )
                self.assert_error_contains(expected)
                self.mutate(
                    "manifest.yaml",
                    lambda data, field=field: data["pages"][0].update(
                        {
                            field: {
                                "card": "cards/p01.png",
                                "illustration": "illustrations/p01-v01.png",
                            }[field]
                        }
                    ),
                )

    def test_rejects_symlinked_output_parent_even_when_it_resolves_inside(self):
        (self.project / "real-cards").mkdir()
        (self.project / "cards").symlink_to(self.project / "real-cards", target_is_directory=True)
        self.assert_error_contains("pages[0].card: output path must not use symlinks")

    def test_rejects_symlinked_output_file_even_when_it_resolves_inside(self):
        (self.project / "cards").mkdir()
        (self.project / "cards" / "target.png").write_bytes(b"sentinel")
        (self.project / "cards" / "p01.png").symlink_to(
            self.project / "cards" / "target.png"
        )
        self.assert_error_contains("pages[0].card: output path must not use symlinks")

    def test_requires_existing_source_visual_bible_and_illustration(self):
        (self.project / "source.md").unlink()
        (self.project / "illustrations" / "p01-v01.png").unlink()
        errors = validate_project(self.project)
        self.assertTrue(any("source.md does not exist" in error for error in errors))
        self.assertTrue(any("p01-v01.png does not exist" in error for error in errors))

    def test_pre_generation_accepts_only_missing_illustration_files(self):
        for illustration in (self.project / "illustrations").iterdir():
            illustration.unlink()

        self.assertEqual(
            validate_project(self.project, phase="pre-generation"),
            [],
        )

    def test_both_phases_require_passed_stage_reviews_with_independent_reviewer(self):
        for phase in ("pre-generation", "complete"):
            for stage in ("script", "anchor"):
                with self.subTest(phase=phase, stage=stage, missing="status"):
                    self.mutate(
                        "manifest.yaml",
                        lambda data, stage=stage: data["reviews"][stage].update(
                            status="pending"
                        ),
                    )
                    errors = validate_project(self.project, phase=phase)
                    self.assertTrue(
                        any(f"reviews.{stage}.status must be passed" in e for e in errors),
                        errors,
                    )
                    self.mutate(
                        "manifest.yaml",
                        lambda data, stage=stage: data["reviews"][stage].update(
                            status="passed"
                        ),
                    )
                with self.subTest(phase=phase, stage=stage, missing="reviewer"):
                    self.mutate(
                        "manifest.yaml",
                        lambda data, stage=stage: data["reviews"][stage].update(
                            reviewer=""
                        ),
                    )
                    errors = validate_project(self.project, phase=phase)
                    self.assertTrue(
                        any(
                            f"reviews.{stage}.reviewer: expected a non-empty string"
                            in e
                            for e in errors
                        ),
                        errors,
                    )
                    self.mutate(
                        "manifest.yaml",
                        lambda data, stage=stage: data["reviews"][stage].update(
                            reviewer=f"independent-{stage}-reviewer"
                        ),
                    )
                with self.subTest(phase=phase, stage=stage, missing="timestamp"):
                    self.mutate(
                        "manifest.yaml",
                        lambda data, stage=stage: data["reviews"][stage].update(
                            reviewed_at=""
                        ),
                    )
                    errors = validate_project(self.project, phase=phase)
                    self.assertTrue(
                        any(
                            f"reviews.{stage}.reviewed_at: expected a non-empty string"
                            in e
                            for e in errors
                        ),
                        errors,
                    )
                    self.mutate(
                        "manifest.yaml",
                        lambda data, stage=stage: data["reviews"][stage].update(
                            reviewed_at="2026-07-21T10:10:00+08:00"
                        ),
                    )

    def test_rejects_obsolete_human_approvals_and_legacy_gate_states(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data.update(
                approvals={
                    "script": {"status": "approved", "approved_at": "2026-07-21T09:30:00+08:00"}
                }
            ),
        )
        self.assert_error_contains("approvals is obsolete")
        self.mutate("manifest.yaml", lambda data: data.pop("approvals"))

        for legacy_state in (
            "script_pending",
            "script_approved",
            "anchor_pending",
            "anchor_approved",
        ):
            with self.subTest(legacy_state=legacy_state):
                self.mutate(
                    "manifest.yaml",
                    lambda data, legacy_state=legacy_state: data["post"].update(
                        status=legacy_state
                    ),
                )
                self.assert_error_contains("post.status must be one of:")
                self.mutate(
                    "manifest.yaml",
                    lambda data: data["post"].update(status="generating"),
                )

    def test_stage_and_round_reviewers_cannot_self_review_as_generator(self):
        for forbidden in ("self", "generator", "image-generator", "gpt-6.3-astra"):
            with self.subTest(stage="anchor", forbidden=forbidden):
                self.mutate(
                    "manifest.yaml",
                    lambda data, forbidden=forbidden: data["reviews"]["anchor"].update(
                        reviewer=forbidden
                    ),
                )
                self.assert_error_contains(
                    "reviews.anchor.reviewer must identify an independent reviewer"
                )
                self.mutate(
                    "manifest.yaml",
                    lambda data: data["reviews"]["anchor"].update(
                        reviewer="independent-anchor-reviewer"
                    ),
                )

        reviews_dir = self.project / "reviews"
        reviews_dir.mkdir(exist_ok=True)
        (reviews_dir / "round-01.yaml").write_text(
            yaml.safe_dump(
                {
                    "round": 1,
                    "reviewer": "image-generator",
                    "verdict": "pass",
                    "global_issues": [],
                    "pages": [],
                },
                sort_keys=False,
            ),
            encoding="utf-8",
        )
        self.assert_error_contains(
            "reviews/round-01.yaml.reviewer must identify an independent reviewer"
        )

    def test_anchor_reused_brand_anchor_must_be_boolean(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["reviews"]["anchor"].update(reused_brand_anchor=True),
        )
        self.assertEqual(validate_project(self.project), [])

        self.mutate(
            "manifest.yaml",
            lambda data: data["reviews"]["anchor"].update(reused_brand_anchor="yes"),
        )
        self.assert_error_contains(
            "reviews.anchor.reused_brand_anchor must be true or false"
        )

    def test_both_phases_reject_draft_and_script_review_states(self):
        for phase in ("pre-generation", "complete"):
            for status in ("draft", "script_review", "script_passed", "anchor_review", "anchor_passed"):
                with self.subTest(phase=phase, status=status):
                    self.mutate(
                        "manifest.yaml",
                        lambda data, status=status: data["post"].update(status=status),
                    )
                    errors = validate_project(self.project, phase=phase)
                    self.assertTrue(
                        any(f"post.status is not valid for {phase}" in e for e in errors),
                        errors,
                    )
                    self.mutate(
                        "manifest.yaml",
                        lambda data: data["post"].update(status="generating"),
                    )

    def test_targeted_pre_generation_preserves_non_target_complete_states(self):
        for status in ("generating", "reviewing", "revising", "passed", "limit_reached"):
            with self.subTest(status=status):
                self.mutate(
                    "manifest.yaml",
                    lambda data, status=status: data["pages"][1].update(status=status),
                )
                self.assertEqual(
                    validate_project(self.project, phase="pre-generation", page_ids=["p01"]),
                    [],
                )

    def test_pre_generation_requires_target_pages_to_be_generating_or_revising(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][1].update(status="passed"),
        )
        for targets in (None, ["p02"], ["p01", "p02"]):
            with self.subTest(targets=targets):
                errors = validate_project(
                    self.project, phase="pre-generation", page_ids=targets
                )
                self.assertTrue(
                    any("pages[1].status is not valid for pre-generation" in e for e in errors),
                    errors,
                )

    def test_targeted_pre_generation_rejects_non_target_unready_states(self):
        for status in ("draft", "script_review", "script_passed", "anchor_review", "anchor_passed"):
            with self.subTest(status=status):
                self.mutate(
                    "manifest.yaml",
                    lambda data, status=status: data["pages"][1].update(status=status),
                )
                errors = validate_project(
                    self.project, phase="pre-generation", page_ids=["p01"]
                )
                self.assertTrue(
                    any("pages[1].status is not valid for complete" in e for e in errors),
                    errors,
                )

    def test_targeted_pre_generation_rejects_non_target_stale_layout(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][1].update(status="passed", title="已经修改的标题"),
        )
        errors = validate_project(self.project, phase="pre-generation", page_ids=["p01"])
        self.assertTrue(
            any("pages[1].layout.fingerprint is stale" in e for e in errors),
            errors,
        )

    def test_both_phases_require_style_anchor_file(self):
        (self.project / "style-anchor.png").unlink()
        for phase in ("pre-generation", "complete"):
            with self.subTest(phase=phase):
                errors = validate_project(self.project, phase=phase)
                self.assertTrue(
                    any("anchors.style: style-anchor.png does not exist" in e for e in errors),
                    errors,
                )

    def test_character_anchor_is_required_only_when_characters_are_enabled(self):
        (self.project / "character-sheet.png").unlink()
        errors = validate_project(self.project, phase="complete")
        self.assertTrue(
            any("anchors.character: character-sheet.png does not exist" in e for e in errors),
            errors,
        )

        self.mutate(
            "visual-bible.yaml",
            lambda data: data["illustration"].update(character_enabled=False),
        )
        self.mutate(
            "manifest.yaml",
            lambda data: data["anchors"].update(character=None),
        )
        self.assertEqual(validate_project(self.project, phase="complete"), [])

    def test_character_enabled_requires_a_boolean(self):
        for invalid in (None, 1, "false"):
            with self.subTest(invalid=invalid):
                self.mutate(
                    "visual-bible.yaml",
                    lambda data, invalid=invalid: data["illustration"].update(
                        character_enabled=invalid
                    ),
                )
                self.assert_error_contains(
                    "illustration.character_enabled must be true or false"
                )
                self.mutate(
                    "visual-bible.yaml",
                    lambda data: data["illustration"].update(character_enabled=True),
                )

    def test_pre_generation_rejects_exhausted_set_but_complete_allows_it(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["post"].update(generation_round=3),
        )
        self.assertTrue(
            any(
                "post.generation_round has reached the generation limit" in e
                for e in validate_project(self.project, phase="pre-generation")
            )
        )
        self.assertEqual(validate_project(self.project, phase="complete"), [])

    def test_pre_generation_rejects_only_exhausted_target_pages(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][0].update(image_generation_count=3),
        )
        errors = validate_project(
            self.project, phase="pre-generation", page_ids=["p01"]
        )
        self.assertTrue(
            any("pages[0].image_generation_count has reached the generation limit" in e for e in errors),
            errors,
        )
        self.assertEqual(
            validate_project(self.project, phase="pre-generation", page_ids=["p02"]),
            [],
        )

    def test_complete_allows_page_generation_count_at_limit(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][0].update(image_generation_count=3),
        )
        self.assertEqual(validate_project(self.project, phase="complete"), [])

    def test_pre_generation_rejects_issue_unresolved_in_two_consecutive_rounds(self):
        reviews = self.project / "reviews"
        reviews.mkdir()
        for round_number in (1, 2):
            (reviews / f"round-{round_number:02d}.yaml").write_text(
                yaml.safe_dump(
                    {
                        "round": round_number,
                        "pages": [
                            {
                                "page": "p01",
                                "issues": [
                                    {
                                        "id": "p1-image-01",
                                        "severity": "major",
                                        "resolution": "unresolved",
                                    }
                                ],
                            }
                        ],
                    },
                    sort_keys=False,
                ),
                encoding="utf-8",
            )

        errors = validate_project(
            self.project, phase="pre-generation", page_ids=["p01"]
        )
        self.assertTrue(
            any("p1-image-01 is unresolved in two consecutive review rounds" in e for e in errors),
            errors,
        )

    def test_consecutive_review_limit_ignores_only_minor_suggestions(self):
        reviews = self.project / "reviews"
        reviews.mkdir()
        for scope in ("page", "global"):
            for severity in ("minor", "major", "critical", None):
                with self.subTest(scope=scope, severity=severity):
                    for round_number in (1, 2):
                        issue = {"id": "repeated-issue"}
                        if severity is not None:
                            issue["severity"] = severity
                        if round_number == 2:
                            issue["resolution"] = "unresolved"
                        review = {"round": round_number}
                        if scope == "global":
                            review["global_issues"] = [issue]
                        else:
                            review["pages"] = [{"page": "p01", "issues": [issue]}]
                        (reviews / f"round-{round_number:02d}.yaml").write_text(
                            yaml.safe_dump(review), encoding="utf-8"
                        )
                    errors = validate_project(
                        self.project, phase="pre-generation", page_ids=["p01"]
                    )
                    if severity == "minor":
                        self.assertEqual(errors, [])
                    else:
                        self.assertTrue(
                            any("repeated-issue is unresolved in two consecutive" in e for e in errors),
                            errors,
                        )

    def test_targeted_pre_generation_only_permits_missing_target_illustrations(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][1].update(status="passed"),
        )
        (self.project / "illustrations" / "p01-v01.png").unlink()
        self.assertEqual(
            validate_project(
                self.project, phase="pre-generation", page_ids=["p01"]
            ),
            [],
        )

        (self.project / "illustrations" / "p02-v01.png").unlink()
        errors = validate_project(
            self.project, phase="pre-generation", page_ids=["p01"]
        )
        self.assertTrue(
            any("pages[1].illustration: p02-v01.png does not exist" in e for e in errors),
            errors,
        )

    def test_pre_generation_rejects_unknown_target_page(self):
        errors = validate_project(
            self.project, phase="pre-generation", page_ids=["p99"]
        )
        self.assertIn("unknown target page id: p99", errors)

    def test_pre_generation_still_reports_all_other_validation_errors(self):
        for illustration in (self.project / "illustrations").iterdir():
            illustration.unlink()
        (self.project / "source.md").unlink()
        self.mutate(
            "manifest.yaml",
            lambda data: (
                data["post"].update(
                    status="not-a-workflow-state",
                    generation_round=4,
                    max_generation_rounds=2,
                ),
                data["pages"][0].update(
                    image_generation_count=4,
                    max_image_generations=2,
                ),
                data["pages"][0].pop("illustration"),
                data["pages"][1].pop("card"),
            ),
        )
        self.mutate(
            "visual-bible.yaml",
            lambda data: (
                data["canvas"].update(width=1200),
                data["typography"].update(family="Arial"),
                data["palette"].update(accent="#FFFFFF"),
            ),
        )

        errors = validate_project(self.project, phase="pre-generation")

        for expected in (
            "post.status must be one of:",
            "post.generation_round must be between 0 and 3",
            "post.max_generation_rounds must be exactly 3",
            "source: source.md does not exist",
            "canvas must be exactly 1080x1440",
            "typography.family must be Maple Mono NF CN",
            "palette.accent must be #012FA7",
            "pages[0].image_generation_count must be between 0 and 3",
            "pages[0].max_image_generations must be exactly 3",
            "pages[0].illustration: expected a non-empty relative path",
            "pages[1].card: expected a non-empty relative path",
        ):
            with self.subTest(expected=expected):
                self.assertTrue(any(expected in error for error in errors), errors)

    def test_accepts_generating_and_rejects_legacy_approved_for_render_state(self):
        def set_all_statuses(data, status):
            data["post"]["status"] = status
            for page in data["pages"]:
                page["status"] = status

        self.mutate(
            "manifest.yaml",
            lambda data: set_all_statuses(data, "generating"),
        )
        self.assertEqual(validate_project(self.project), [])

        self.mutate(
            "manifest.yaml",
            lambda data: set_all_statuses(data, "approved_for_render"),
        )
        errors = validate_project(self.project)
        for field in ("post.status", "pages[0].status", "pages[1].status"):
            with self.subTest(field=field):
                self.assertTrue(
                    any(f"{field} must be one of:" in error for error in errors),
                    errors,
                )

    def test_pre_generation_rejects_unsafe_illustration_paths(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data["pages"][0].update(illustration="../p01.png"),
        )
        errors = validate_project(self.project, phase="pre-generation")
        self.assertTrue(
            any(
                "pages[0].illustration: path must stay inside the post directory"
                in error
                for error in errors
            )
        )

    def test_pre_generation_rejects_existing_illustration_symlink_escape(self):
        with tempfile.TemporaryDirectory() as external_dir:
            external_image = Path(external_dir) / "p01-v01.png"
            Image.new("RGB", (800, 520), "white").save(external_image)
            link = self.project / "illustrations" / "p01-external.png"
            link.symlink_to(external_image)
            self.mutate(
                "manifest.yaml",
                lambda data: data["pages"][0].update(
                    illustration="illustrations/p01-external.png"
                ),
            )

            errors = validate_project(self.project, phase="pre-generation")

            self.assertTrue(
                any(
                    "pages[0].illustration: path must stay inside the post directory"
                    in error
                    for error in errors
                )
            )

    def test_pre_generation_rejects_existing_non_file_illustration(self):
        illustration = self.project / "illustrations" / "p01-v01.png"
        illustration.unlink()
        illustration.mkdir()

        errors = validate_project(self.project, phase="pre-generation")

        self.assertTrue(any("p01-v01.png does not exist" in error for error in errors))

    def test_complete_phase_rejects_missing_illustration(self):
        (self.project / "illustrations" / "p01-v01.png").unlink()
        errors = validate_project(self.project, phase="complete")
        self.assertTrue(any("p01-v01.png does not exist" in error for error in errors))

    def test_default_phase_remains_complete(self):
        (self.project / "illustrations" / "p01-v01.png").unlink()
        self.assertEqual(
            validate_project(self.project),
            validate_project(self.project, phase="complete"),
        )

    def test_api_rejects_unknown_phase(self):
        with self.assertRaisesRegex(
            ValueError,
            "phase must be one of: complete, pre-generation",
        ):
            validate_project(self.project, phase="draft")

    def test_cli_pre_generation_accepts_missing_illustrations(self):
        for illustration in (self.project / "illustrations").iterdir():
            illustration.unlink()
        result = subprocess.run(
            [
                sys.executable,
                str(SKILL_DIR / "scripts" / "validate_manifest.py"),
                "--phase",
                "pre-generation",
                str(self.project),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), f"OK: {self.project}")
        self.assertEqual(result.stderr, "")

    def test_cli_pre_generation_accepts_repeated_page_id_targets(self):
        (self.project / "illustrations" / "p01-v01.png").unlink()
        result = subprocess.run(
            [
                sys.executable,
                str(SKILL_DIR / "scripts" / "validate_manifest.py"),
                "--phase",
                "pre-generation",
                "--page-id",
                "p01",
                "--page-id",
                "p01",
                str(self.project),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), f"OK: {self.project}")
        self.assertEqual(result.stderr, "")

    def test_cli_rejects_unknown_phase_deterministically(self):
        result = subprocess.run(
            [
                sys.executable,
                str(SKILL_DIR / "scripts" / "validate_manifest.py"),
                "--phase",
                "draft",
                str(self.project),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("invalid choice: 'draft'", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_cli_reports_valid_project(self):
        result = subprocess.run(
            [sys.executable, str(SKILL_DIR / "scripts" / "validate_manifest.py"), str(self.project)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), f"OK: {self.project}")
        self.assertEqual(result.stderr, "")

    def test_cli_reports_errors_to_stderr(self):
        (self.project / "source.md").unlink()
        result = subprocess.run(
            [sys.executable, str(SKILL_DIR / "scripts" / "validate_manifest.py"), str(self.project)],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("ERROR: source: source.md does not exist", result.stderr)
        self.assertEqual(result.stdout, "")

    def _write_final_review(self, filename, verdict, delivery_status):
        reviews = self.project / "reviews"
        reviews.mkdir(exist_ok=True)
        path = reviews / filename
        path.write_text(
            yaml.safe_dump(
                {
                    "verdict": verdict,
                    "delivery_status": delivery_status,
                    "finalized_at": "2026-07-21T12:20:00+08:00",
                    "generation_rounds_used": 1,
                    "review_rounds": 1,
                },
                allow_unicode=True,
                sort_keys=False,
            ),
            encoding="utf-8",
        )
        return path

    def test_auto_finalized_passed_post_validates_cleanly(self):
        self._write_final_review("final.yaml", "pass", "auto_finalized")
        self.mutate(
            "manifest.yaml",
            lambda data: (
                data["post"].update(status="passed"),
                data.update(
                    delivery={
                        "status": "auto_finalized",
                        "finalized_at": "2026-07-21T12:20:00+08:00",
                        "final_review": "reviews/final.yaml",
                    },
                    finalization={
                        "verdict": "pass",
                        "generation_rounds_used": 1,
                        "review_rounds": 1,
                        "stop_reason": None,
                        "best_versions": [
                            {
                                "page": "p01",
                                "illustration": "illustrations/p01-v01.png",
                                "card": "cards/p01.png",
                            }
                        ],
                        "remaining_issue_ids": [],
                    },
                ),
                [page.update(status="passed") for page in data["pages"]],
            ),
        )
        self.assertEqual(validate_project(self.project, phase="complete"), [])

    def test_auto_finalized_passed_rejects_manual_pending_gate_and_missing_snapshot(self):
        self.mutate(
            "manifest.yaml",
            lambda data: (
                data["post"].update(status="passed"),
                data.update(
                    delivery={
                        "status": "pending_user_approval",
                        "finalized_at": None,
                        "final_review": "reviews/final.yaml",
                    },
                    finalization={
                        "verdict": "pass",
                        "generation_rounds_used": 1,
                        "review_rounds": 1,
                        "stop_reason": None,
                        "best_versions": [{"page": "p01"}],
                    },
                ),
            ),
        )
        errors = validate_project(self.project, phase="complete")
        self.assertTrue(
            any("delivery.status must be auto_finalized when post.status is passed" in e for e in errors),
            errors,
        )
        self.assertTrue(
            any("delivery.finalized_at: expected a non-empty string" in e for e in errors),
            errors,
        )
        self.assertTrue(
            any("delivery.final_review: final.yaml does not exist" in e for e in errors),
            errors,
        )

    def test_auto_finalized_limit_reached_validates_and_rejects_pass_verdict(self):
        self._write_final_review(
            "final.yaml", "limit_reached", "auto_finalized_with_limitations"
        )
        self.mutate(
            "manifest.yaml",
            lambda data: (
                data["post"].update(status="limit_reached", generation_round=3),
                data.update(
                    delivery={
                        "status": "auto_finalized_with_limitations",
                        "finalized_at": "2026-07-21T12:25:00+08:00",
                        "final_review": "reviews/final.yaml",
                    },
                    finalization={
                        "verdict": "limit_reached",
                        "generation_rounds_used": 3,
                        "review_rounds": 3,
                        "stop_reason": {
                            "code": "consecutive_unresolved",
                            "issue_id": "p01-image-01",
                            "detail": "p01-image-01 remained unresolved in rounds 2 and 3",
                        },
                        "best_versions": [
                            {
                                "page": "p01",
                                "illustration": "illustrations/p01-v01.png",
                                "card": "cards/p01.png",
                                "limitation": "构图层次仍有局限",
                            }
                        ],
                        "unresolved_issue_ids": ["p01-image-01"],
                    },
                ),
                [page.update(status="limit_reached") for page in data["pages"]],
            ),
        )
        self.assertEqual(validate_project(self.project, phase="complete"), [])

        # Snapshot claiming pass must fail
        self._write_final_review("final.yaml", "pass", "auto_finalized_with_limitations")
        self.assert_error_contains("delivery.final_review.verdict must be limit_reached")

    def test_post_delivery_rework_allows_revising_and_final_rev_snapshot(self):
        self.mutate(
            "manifest.yaml",
            lambda data: (
                data["post"].update(status="revising"),
                data.update(
                    delivery={
                        "status": "revising_after_delivery",
                        "finalized_at": None,
                        "final_review": None,
                    },
                    finalization=None,
                ),
                data["pages"][0].update(status="revising"),
            ),
        )
        self.assertEqual(
            validate_project(self.project, phase="pre-generation", page_ids=["p01"]),
            [],
        )

        # Re-finalizing after post-delivery rework writes immutable reviews/final-rev-01.yaml
        self._write_final_review("final.yaml", "pass", "auto_finalized")
        self._write_final_review("final-rev-01.yaml", "pass", "auto_finalized")
        self.mutate(
            "manifest.yaml",
            lambda data: (
                data["post"].update(status="passed"),
                data.update(
                    delivery={
                        "status": "auto_finalized",
                        "finalized_at": "2026-07-21T13:00:00+08:00",
                        "final_review": "reviews/final-rev-01.yaml",
                    },
                    finalization={
                        "verdict": "pass",
                        "generation_rounds_used": 2,
                        "review_rounds": 2,
                        "stop_reason": None,
                        "best_versions": [{"page": "p01"}],
                    },
                ),
                [page.update(status="passed") for page in data["pages"]],
            ),
        )
        self.assertEqual(validate_project(self.project, phase="complete"), [])

    def test_rejects_invalid_and_symlinked_final_review_paths_and_manual_delivery_status(self):
        self.mutate(
            "manifest.yaml",
            lambda data: data.update(
                delivery={"status": "pending_user_approval", "finalized_at": None, "final_review": None}
            ),
        )
        self.assert_error_contains("delivery.status must be one of:")

        reviews = self.project / "reviews"
        reviews.mkdir(exist_ok=True)
        real_final = self._write_final_review("target.yaml", "pass", "auto_finalized")
        (reviews / "final.yaml").symlink_to(real_final)
        self.mutate(
            "manifest.yaml",
            lambda data: (
                data["post"].update(status="passed"),
                data.update(
                    delivery={
                        "status": "auto_finalized",
                        "finalized_at": "2026-07-21T12:20:00+08:00",
                        "final_review": "reviews/final.yaml",
                    },
                    finalization={
                        "verdict": "pass",
                        "generation_rounds_used": 1,
                        "review_rounds": 1,
                        "stop_reason": None,
                        "best_versions": [{"page": "p01"}],
                    },
                ),
            ),
        )
        self.assert_error_contains("delivery.final_review: output path must not use symlinks")

        self.mutate(
            "manifest.yaml",
            lambda data: data["delivery"].update(final_review="reviews/final-rev-00.yaml"),
        )
        self.assert_error_contains(
            "delivery.final_review must match reviews/final.yaml or reviews/final-rev-NN.yaml"
        )

    def test_dual_runtime_image_generation_supports_antigravity_and_codex(self):
        # Antigravity (default fixture)
        self.assertEqual(validate_project(self.project), [])

        # CodeX runtime with GPT-6.3 Astra
        self.mutate(
            "manifest.yaml",
            lambda data: data.update(
                image_generation={
                    "runtime": "codex",
                    "provider": "gpt-6.3-astra",
                    "model_preference": "gpt-6.3-astra",
                }
            ),
        )
        self.assertEqual(validate_project(self.project), [])

        # Omitted image_generation remains valid
        self.mutate("manifest.yaml", lambda data: data.pop("image_generation"))
        self.assertEqual(validate_project(self.project), [])

        # Reject mismatched provider, wrong model preference, unknown runtime, and external API keys
        invalid_cases = [
            (
                {
                    "runtime": "antigravity",
                    "provider": "gpt-6.3-astra",
                    "model_preference": "nano-banana-latest",
                },
                "image_generation.provider for antigravity must be one of: image-generator",
            ),
            (
                {
                    "runtime": "codex",
                    "provider": "image-generator",
                    "model_preference": "gpt-6.3-astra",
                },
                "image_generation.provider for codex must be one of: gpt-6.3-astra",
            ),
            (
                {
                    "runtime": "antigravity",
                    "provider": "image-generator",
                    "model_preference": "dall-e-3",
                },
                "image_generation.model_preference for antigravity must start with nano-banana",
            ),
            (
                {
                    "runtime": "external",
                    "provider": "midjourney",
                    "model_preference": "v7",
                },
                "image_generation.runtime must be one of: antigravity, codex",
            ),
            (
                {
                    "runtime": "antigravity",
                    "provider": "image-generator",
                    "model_preference": "nano-banana-latest",
                    "api_key": "sk-external",
                },
                "without external API keys",
            ),
        ]
        for config, expected_error in invalid_cases:
            with self.subTest(config=config):
                self.mutate(
                    "manifest.yaml",
                    lambda data, config=config: data.update(image_generation=config),
                )
                self.assert_error_contains(expected_error)

    def test_skill_docs_remove_manual_gates_and_specify_dual_runtime_strategy(self):
        docs = {
            "SKILL.md": (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8"),
            "content-schema.md": (
                SKILL_DIR / "references" / "content-schema.md"
            ).read_text(encoding="utf-8"),
            "visual-system.md": (
                SKILL_DIR / "references" / "visual-system.md"
            ).read_text(encoding="utf-8"),
        }
        forbidden_tokens = (
            "Gate 1",
            "Gate 2",
            "Gate 3",
            "pending_user_approval",
            "pending_user_decision",
            "script_approved",
            "anchor_approved",
        )
        for name, content in docs.items():
            for token in forbidden_tokens:
                with self.subTest(doc=name, forbidden=token):
                    self.assertNotIn(token, content)

        for name in ("SKILL.md", "visual-system.md"):
            content = docs[name]
            for required in (
                "Antigravity",
                "image-generator",
                "Nano Banana",
                "CodeX",
                "GPT-6.3 Astra",
            ):
                with self.subTest(doc=name, required=required):
                    self.assertIn(required, content)


if __name__ == "__main__":
    unittest.main()
