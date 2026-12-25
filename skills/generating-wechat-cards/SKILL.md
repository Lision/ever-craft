---
name: generating-wechat-cards
description: Use when turning Chinese articles or outlines into image-first WeChat posts, 微信公众号贴图, multi-card editorial graphics, or a consistent series of Chinese social cards.
---

# Generating WeChat Cards

## Core principle

Run an end-to-end automated SOP with independent sub-agent reviews at every quality checkpoint—never pause for manual human approval gates. Draft copy and calculate deterministic layout (`>= 50%` illustration share, zero broken words, zero type shrinking), pass independent script-and-layout review, generate or verify visual anchors through independent anchor review, generate original text-free illustration layers for the calculated regions using the active runtime's built-in image generator, compose Chinese text deterministically, pass independent card review, and auto-finalize directly into final cards plus accompanying post copy for the user.

Prevent repeated metaphors during planning; leave duplication judgments between finished illustrations to the user. Keep automatic review focused on reading quality, cover appeal, and the existing accuracy and visual checks. Preserve an on-demand post-delivery rework path so the user can still request targeted edits or duplicate-pair fixes after inspecting the delivered cards.

Keep every post in a user-selected Git project at `<git-project>/<post-slug>/`; never store a post project inside this skill. Treat `manifest.yaml` as the single source of truth for state, copy, prompts, paths, dependencies, invalidations, independent review records, runtime image-generation config, counters, and auto-finalization delivery state. Keep the machine-readable visual contract in `visual-bible.yaml`.

`<skill-dir>` means the directory containing this `SKILL.md`. Use it in every bundled-script command because `<post-dir>` normally lives elsewhere.

## Load references only when needed

- Read [references/content-schema.md](references/content-schema.md) before creating or updating project YAML, recording reviews, or finalizing a post.
- Read [references/visual-system.md](references/visual-system.md) before planning pages, writing illustration prompts, creating visual anchors, selecting runtime image-generation settings, or checking originality.
- Run each bundled CLI with `--help` if its interface is uncertain. Do not invent options.

## Maintain the workflow state

Use this state machine exactly:

```text
draft → script_review → script_passed → anchor_review → anchor_passed
→ generating → reviewing → revising → passed | limit_reached
                         ↑           |
                         └───────────┘
```

| State | Permitted action and exit condition |
| --- | --- |
| `draft` | Save `source.md`; extract the thesis, sections, and user overrides. Move immediately to `script_review`. |
| `script_review` | Draft one central claim, copy, and metaphor per page in `manifest.yaml`. Create the fixed `visual-bible.yaml` and run `calculate_layout.py --write` (requiring `>= 50%` illustration share on every page). Dispatch an independent script-and-layout review sub-agent; revise any `critical`/`major` findings in dependency order, recalculate, and re-review. Do not pause for human confirmation. |
| `script_passed` | Enter only after the independent script reviewer passes (`reviews.script.status: passed`) with current layouts and at least 50% illustration share on every page. Immediately proceed to `anchor_review` without pausing. Changed copy requires returning to `script_review`, recalculating, and re-running independent script review. |
| `anchor_review` | Generate `style-anchor.png` and optional `character-sheet.png` from the reviewed copy and calculated illustration boxes (or copy and verify a persistent brand anchor when configured). Dispatch an independent anchor review sub-agent against `visual-bible.yaml`; stay here while revising anchors until passed. Do not pause for human confirmation. |
| `anchor_passed` | Enter only after the independent anchor reviewer passes (`reviews.anchor.status: passed`) and required anchor files exist. Prepare validated page dispatches and immediately move to `generating`. |
| `generating` | Generate only assigned text-free illustration layers via the active runtime's built-in generator, update paths and counters, run `complete` validation, then render deterministically. Move to `reviewing`. |
| `reviewing` | Dispatch an independent card reviewer (strictly separate from every generator) and save a new immutable `reviews/round-NN.yaml`. Move to `passed`, `revising`, or `limit_reached`. |
| `revising` | Resolve issues in dependency order, invalidate affected artifacts, then loop through `generating` and `reviewing` (or return to `script_review` / `anchor_review` when copy or visual system changes). Layout-only work may render directly but must still return to `reviewing`. |
| `passed` | Independent card review passed with zero open `critical`/`major` issues. Auto-finalize immediately without waiting for user confirmation: update `manifest.yaml` (`delivery.status: auto_finalized`, `finalization`), derive and write immutable `reviews/final.yaml`, pass `validate_manifest.py --phase complete`, and deliver the final cards plus accompanying post copy directly to the user. |
| `limit_reached` | Stop automatic image generation; select and retain the best current versions, record unresolved limitations honestly in `manifest.yaml` (`delivery.status: auto_finalized_with_limitations`, `finalization`), derive and write immutable `reviews/final.yaml`, pass `validate_manifest.py --phase complete`, and deliver the best cards plus accompanying post copy and explicit limitations directly to the user. Never claim `pass`. |

Never pause for manual human approval during initial execution. Every stage transition is gated strictly by deterministic validation and an independent review sub-agent.

## Plan the post and run script review

1. Save the original article or outline, user overrides, and reference links in `source.md`.
2. Create one cover and normally three to eight section cards; add a summary only when it advances the conclusion. Use `cover`, `standard`, `comparison`, `list`, or `summary` page types.
3. Give every page one central claim. Draft natural, unambiguous Chinese copy from the original input; apply the copy and cover checks below. Compare different cover copy–illustration combinations using the cover criteria in `references/visual-system.md`, then select the strongest grounded candidate. Split dense content instead of shrinking type. Preserve user-designated sentences.
4. Define the title, kicker, non-empty subtitle, body, emphasis list, `must_keep` and `compressible` metadata, visual metaphor, text-free illustration prompt, dependencies, canonical output paths, and retry counters in `manifest.yaml`. Record the active runtime's built-in `image_generation` configuration (`antigravity` or `codex`). Every `must_keep` item must be a verbatim substring of one displayed copy field; `compressible` is non-displayed editing metadata.
5. Read the complete metaphor list in publication order, including cover and summary. Avoid repeating the core scene, action relationship, or metaphor mechanism across any pages. Keep this planning check textual; use the differentiation criteria in `references/visual-system.md`.
6. While still in `script_review`, create `visual-bible.yaml` with the fixed visual contract, then calculate and atomically record every page's actual text flow, divider, illustration box, and illustration share:

```bash
python3 <skill-dir>/scripts/calculate_layout.py --write <post-dir>
```

7. Treat the usable content area as the full-width safe column between the top margin and the illustration/footer boundary. Flow draft copy downward at fixed type scales, reserve the footer and all configured gaps, and assign the remaining space to the illustration. Require every illustration box to occupy at least 50% of that usable area. If any page fails, stay in `script_review`, shorten or split the copy, and rerun the calculation. Do not create anchors yet, and do not run pre-generation validation before `anchor_passed`.
8. Dispatch an **independent script-and-layout review sub-agent** (separate from drafting and later image generation) with this contract:

```text
Role: independent script-and-layout reviewer; inspect but do not modify any project artifact.
Inputs: source.md, manifest.yaml (with calculated layouts), visual-bible.yaml, and cover/metaphor
criteria from references/visual-system.md.
Task: verify copy clarity (clear subjects, explicit logic, idiomatic Chinese, zero awkward line
breaks or split words), source fidelity and verbatim must_keep preservation, cover reading hook
and copy–illustration synergy, cross-page metaphor differentiation in publication order, and
calculated layout share (>= 50% on every page).
Output: verdict (pass | revise) and atomic issues with severity (critical | major | minor),
single owner (content | system), exact issue, action, and optional depends_on.
Constraints: do not edit source.md, manifest.yaml, or visual-bible.yaml; do not pass with open
critical or major issues.
```

If any `critical` or `major` issue is returned, revise in dependency order, re-run `calculate_layout.py --write`, and re-dispatch independent script review. Once it passes, record `reviews.script` (`status: passed`, independent `reviewer`, `reviewed_at`) in `manifest.yaml`, transition to `script_passed`, and proceed immediately to `anchor_review`.

## Create and review visual anchors

1. After `script_passed`, enter `anchor_review`. Generate `style-anchor.png` from the reviewed copy themes and calculated illustration boxes using the active runtime's built-in image generator (see runtime strategy below). Use the most constrained illustration box to prove the style still holds at the tightest aspect ratio. When `illustration.character_enabled: true`, also generate `character-sheet.png`; omit `character-sheet.png` when characters are disabled.
2. If the project reuses an existing verified persistent brand anchor, copy it into `style-anchor.png` (and `character-sheet.png` when enabled) inside `<post-dir>`, set `reviews.anchor.reused_brand_anchor: true`, and still run independent anchor review against the current `visual-bible.yaml` and calculated boxes.
3. Dispatch an **independent anchor review sub-agent** (strictly separate from the anchor generator) with this contract:

```text
Role: independent visual anchor reviewer; inspect but do not modify any project artifact.
Inputs: visual-bible.yaml, manifest.yaml (calculated illustration boxes), style-anchor.png,
and character-sheet.png when enabled.
Task: verify exact adherence to the fixed 8-token palette, irregular hand-drawn ink line quality,
sparse flat shading, generous warm-white negative space, complete absence of text/letters/numbers/
pseudo-Chinese glyphs/logos/watermarks, originality (no copied reference mascot or composition),
and character/aspect-ratio suitability for the calculated boxes.
Output: verdict (pass | revise) and atomic issues with severity (critical | major | minor),
single owner (image | system), exact issue, and action.
Constraints: do not edit project files or generate images; do not pass with open critical or
major issues; never self-review your own generated anchors.
```

Revise anchors on any `critical`/`major` issue and re-review. Once passed, record `reviews.anchor` (`status: passed`, independent `reviewer`, `reviewed_at`, optional `reused_brand_anchor`) in `manifest.yaml`, transition to `anchor_passed`, and immediately proceed to pre-generation validation and batch illustration generation.

## Check copy and cover quality

- During `script_review`, read every displayed field in page order. Require clear subjects and referents, explicit logical relationships, consistent terms, and idiomatic Chinese that reads smoothly with no awkward word splits. Rewrite ambiguous, compressed, or awkward sentences without changing the source claim or designated wording.
- After rendering, inspect the actual cards at normal reading size for legibility, disruptive line breaks, hierarchy, contrast, and overflow. A successful schema or layout check does not prove semantic or visual readability.
- Require the cover to give readers a concrete reason to continue and make its copy and illustration reinforce each other. Check the criteria and examples in `references/visual-system.md`; a topic summary with a question mark is insufficient.
- Classify wording that obstructs understanding, an unsupported cover promise, or a cover with no reading hook or meaningful copy–image connection as at least `major`. Keep harmless stylistic preferences `minor`; do not generate another image round for minor suggestions alone. Route each issue by its actual cause using the owner table below.

## Validate and render

Require a current calculated layout for every page and a zero exit code from pre-generation validation before every page-illustration generation phase:

```bash
python3 <skill-dir>/scripts/validate_manifest.py --phase pre-generation <post-dir>
```

This phase validates independent stage review records (`reviews.script` and `reviews.anchor` with `status: passed`, independent `reviewer`, and `reviewed_at`), optional dual-runtime `image_generation` config and generator/reviewer isolation, current layout fingerprints, the 50% illustration minimum, required anchors, phase states, retry limits, consecutive unresolved non-minor issues, canonical non-symlinked output paths, containment, source, and visual-bible files. With no target every page is a generation target. For a local revision, repeat `--page-id`: target pages must be `generating` or `revising`, and only their illustrations may be missing. Non-target pages may retain any complete-phase state (`generating`, `reviewing`, `revising`, `passed`, `limit_reached`), but their illustrations and all other deterministic constraints must remain valid:

```bash
python3 <skill-dir>/scripts/validate_manifest.py --phase pre-generation \
  --page-id p03 --page-id p05 <post-dir>
```

Do not dispatch generation on any validation error, and never let validation modify `manifest.yaml`.

After all requested illustration paths exist, require a zero exit code from complete validation, then render every page or one page:

```bash
python3 <skill-dir>/scripts/validate_manifest.py --phase complete <post-dir>
python3 <skill-dir>/scripts/render_cards.py <post-dir>
python3 <skill-dir>/scripts/render_cards.py <post-dir> <page-id>
```

Run `validate_manifest.py --phase complete <post-dir>` again after auto-finalizing `manifest.yaml` and writing immutable `reviews/final.yaml` (or `reviews/final-rev-NN.yaml` after post-delivery rework) to confirm final delivery integrity before presenting the cards to the user.

Do not generate Chinese layout text inside illustrations. Let the renderer reproduce the calculated text flow and place each illustration inside its recorded box, preserving aspect ratio. Let it add kicker, title, subtitle, body, emphasis, page numbers, and signature with `Maple Mono NF CN`; `must_keep` and `compressible` remain metadata. Do not silently substitute another font, shrink copy, use a stale layout, or bypass glyph/space errors. The eight palette values are fixed per skill and cannot be overridden by a post or during anchor review.

## Dispatch illustration generation

### Dual-runtime built-in image generation strategy

Use the active runtime's built-in subscription image-generation capability out of the box—never require external third-party image API keys:

| Runtime | Built-in capability | Model preference | Required dispatch inputs |
| --- | --- | --- | --- |
| **Antigravity** | Built-in `image-generator` sub-agent | **Nano Banana latest** (`nano-banana-latest`) | Exact canvas/illustration box pixel dimensions & aspect ratio from `manifest.yaml`, `visual-bible.yaml` constraints, `style-anchor.png`, optional `character-sheet.png`, and target output path |
| **CodeX** | Built-in **GPT-6.3 Astra** image generation capability/skill | **GPT-6.3 Astra** (`gpt-6.3-astra`) | Exact canvas/illustration box pixel dimensions & aspect ratio from `manifest.yaml`, `visual-bible.yaml` constraints, `style-anchor.png`, optional `character-sheet.png`, and target output path |

- Record the active runtime selection in `manifest.yaml` under `image_generation` (`runtime`, `provider`, `model_preference`).
- Apply the same runtime strategy to both visual anchor creation (`style-anchor.png`, optional `character-sheet.png`) and page illustration generation (`illustrations/<page-id>-vNN.png`).
- **Universal role isolation**: Regardless of whether you run on Antigravity or CodeX, the illustration/anchor generator and every independent reviewer (script, anchor, and card reviewers) MUST remain separate roles. A generator must never review, score, or approve its own outputs.

### Generation dispatch contract

Dispatch the runtime's image generator with this contract for each assigned page:

```text
Role: illustration generator; do not review or approve your own work.
Runtime: Antigravity built-in image-generator sub-agent (prefer Nano Banana latest)
         OR CodeX built-in GPT-6.3 Astra image generation capability/skill.
Inputs: page ID, reviewed copy and brief, calculated illustration box dimensions and
aspect ratio from manifest.yaml; visual-bible.yaml; style-anchor.png;
character-sheet.png only when enabled; declared output path; a compact list of all
page IDs, claims, and metaphors from the manifest, without the full set of card images.
For a revision also include the current illustration and only the routed review actions.
Task: create one original, text-free illustration layer composed for the exact
illustration box, expressing the current authorized metaphor and following the supplied anchors.
Change only assigned image concerns.
Output: write the image to the declared versioned path; report that path and no verdict.
Constraints: do not alter source.md, manifest copy, review files, cards, or counters;
do not copy a reference mascot, signature, composition, or individual illustration.
```

Pass the anchors on every dispatch. Initial generation counts as one whole-set generation round and one generation for each generated page.

## Dispatch independent review

Use a review sub-agent that is strictly independent from every generator whose work it checks. Dispatch after every image-generation round and after affected cards are rerendered:

```text
Role: independent reviewer; inspect but do not modify any project artifact.
Inputs: source.md; the reviewed card script and manifest.yaml;
visual-bible.yaml; style-anchor.png; optional character-sheet.png; all current cards;
and the prior immutable review from round 2 onward. Include any user-reported duplicate
page pair and its routed issue ID when checking that specific repair.
Task: apply the copy and cover quality checks above; check page accuracy, metaphor,
hierarchy, overflow, contrast, and noise; then check series consistency, progression,
redundant copy, density, cohesion, and originality against external references.
Leave duplication detection between finished illustrations to the user. Verify only
user-reported pairs after repair; do not expand them into a whole-set duplication scan.
Output: one round review matching references/content-schema.md. Give every atomic issue
id, severity, exactly one owner, issue, action, optional depends_on, and resolution when
rechecking. Use only resolved, partially_resolved, or unresolved for resolution.
Constraints: do not edit source, manifest, visual bible, illustrations, cards, or anchors;
do not generate replacements; do not approve with open critical or major issues.
```

Append each result as a new `reviews/round-NN.yaml`; never overwrite a round. Reuse this review for the required quality checks; do not add a deduplication agent, similarity scoring, or exhaustive image-pair comparison. A reviewer pass covers these automatic checks, not a claim that the illustrations are all distinct.

## Route revision work

Resolve cross-page and `system` issues before page-local issues. Within a page, obey `depends_on`, then use the default owner order `content` → `image` → `layout`:

| Owner | Revision action |
| --- | --- |
| `content` | Main agent revises manifest copy in `script_review`, recalculates layout, re-runs independent script review, and invalidates every dependent anchor/image/card whose input changed. Route copy shortening, merging text blocks, and wording or explicit line-break changes here. |
| `image` | Generation sub-agent/runtime receives the original brief, current image, anchors, and routed action; render the replacement afterward. |
| `layout` | Recalculate stale geometry when necessary and rerender a stale, missing, or incorrectly rendered card using current authorized inputs. Preserve the illustration when its box remains valid. The same valid inputs reproduce the same layout: route crowding caused by copy to `content` and composition problems to `image`; never propose arbitrary changes to fixed spacing, type, or palette. Rerenders consume no image-generation count. |
| `system` | Main agent updates `visual-bible.yaml`, invalidates every affected page and `reviews.anchor`, and returns to `anchor_review` when the visual system changes. |

Use this revision dispatch contract:

```text
Inputs: issue IDs, owners, dependencies, exact actions, current artifacts, and counters.
Process: resolve prerequisites first; touch only owner-authorized fields/artifacts; record
every invalidated page and reason in manifest.yaml; rerun deterministic validation/rendering.
Output: changed paths plus an issue-by-issue handoff for a fresh independent review.
Never close an issue yourself or broaden the change beyond its routed action.
```

Propagate content changes: every wording change invalidates the stored layout fingerprint and `reviews.script`, returning to `script_review`. Recalculate and pass independent script review before generating images. If the illustration box or anchor input changes, invalidate `reviews.anchor` and the affected anchor/image/card and return to `anchor_review`. Changed visual objects or relationships invalidate illustration and card; invalidate calculated layout only when a geometry input changes. A changed thesis invalidates the cover plus related pages; a changed visual system returns to `anchor_review` and invalidates all affected pages.

## Auto-finalize and deliver to the user

As soon as independent card review reaches `passed` or triggers `limit_reached`, finalize and deliver automatically in one shot—do not stop to ask for manual approval:

1. **On `passed`** (zero open `critical`/`major` issues):
   - Update `manifest.yaml` with `post.status: passed`, page statuses `passed`, `delivery: {status: auto_finalized, finalized_at: <ISO-8601>, final_review: reviews/final.yaml}`, and `finalization` (`verdict: pass`, `stop_reason: null`, `best_versions`, `remaining_issue_ids`).
   - Derive and write immutable `reviews/final.yaml` once from `manifest.yaml`.
   - Run `validate_manifest.py --phase complete <post-dir>` and verify exit code `0`.
   - Present all final rendered cards (`cards/pNN.png`) along with the accompanying WeChat post copy directly to the user.
2. **On `limit_reached`** (generation limit or consecutive-unresolved non-minor limit hit):
   - Stop automatic image generation immediately. Select the best existing version per page (rerendering `cards/<page-id>.png` from the best retained illustration while still in `revising`/`reviewing` if needed).
   - Update `manifest.yaml` with `post.status: limit_reached`, `delivery: {status: auto_finalized_with_limitations, finalized_at: <ISO-8601>, final_review: reviews/final.yaml}`, and `finalization` (`verdict: limit_reached`, `stop_reason`, `best_versions` with `selected_because` and `limitation`, `unresolved_issue_ids`). Never claim `pass`.
   - Derive and write immutable `reviews/final.yaml` once from `manifest.yaml`.
   - Run `validate_manifest.py --phase complete <post-dir>` and verify exit code `0`.
   - Present the best available cards, accompanying WeChat post copy, and an explicit list of unresolved limitations directly to the user.

## Handle post-delivery user feedback and duplicate illustrations

Initial delivery never waits for human approval, but once the user inspects the delivered cards, any follow-up edit request cleanly re-enters the workflow:

1. Preserve all existing `reviews/round-NN.yaml` and `reviews/final.yaml` files untouched (never overwrite an immutable review snapshot).
2. Record the user's feedback, affected pages, and routed issue ID in `manifest.yaml`'s `invalidations`. Set `delivery: {status: revising_after_delivery, finalized_at: null, final_review: null}` and clear active `finalization`.
3. Route the edit cleanly:
   - Copy or thesis changes → return to `script_review`, recalculate layout, pass independent script review, then continue.
   - Visual-system changes → return to `anchor_review`, regenerate/verify anchors via independent anchor review, then continue.
   - Page-local illustration changes (within remaining generation limits) → move `post.status` and target pages to `revising`, run targeted `validate_manifest.py --phase pre-generation --page-id ...`, regenerate, render, and dispatch independent card review.
   - If the original run already hit `limit_reached` and exhausted automatic counters, do not silently reset counters; inform the user of the counter/consecutive-unresolved boundary and perform a user-directed brief revision or targeted replacement only as explicitly instructed.
4. For **user-reported duplicate illustrations**:
   - Follow publication order in the manifest: preserve the earlier page and change the later page's core scene or metaphor mechanism, rather than only its pose, viewpoint, or prop shape.
   - Update the later page's `visual_metaphor` and `illustration_prompt`, record the user feedback, page pair, and routed issue ID in `invalidations`, and assign a new versioned illustration path.
   - When the claim, reviewed copy, calculated box, and visual contract remain unchanged, reuse the current layout and anchors (`reviews.script` and `reviews.anchor` remain passed).
   - Invalidate only the affected illustration/card, preserve counters, and run targeted `pre-generation` validation before dispatch. Give the generator the reported earlier image as a concrete expression to avoid, the later image to replace, and the routed action.
   - After rendering, dispatch the independent reviewer to verify the reported pair plus standard quality criteria, recording the issue under the later page with the earlier page identified in `issue` and `action`.
5. When post-delivery rework finishes (`passed` or `limit_reached`), update `manifest.yaml` and derive a new immutable revision snapshot `reviews/final-rev-NN.yaml` (e.g. `reviews/final-rev-01.yaml`), run `validate_manifest.py --phase complete <post-dir>`, and present the updated cards.

## Enforce review and stopping limits

- Allow at most three whole-set image-generation rounds and three image generations for any page. Initial generation counts; layout-only rerenders do not.
- Require independent review after each image-generation round, as well as at `script_review` and `anchor_review`.
- Stop retrying a non-minor issue after it remains unresolved for two consecutive review rounds, even if another counter remains. Exclude explicitly marked `minor` suggestions from this stopping rule; preserve the existing treatment of first-round and partially resolved issues.
- Permit `passed` only when no `critical` or `major` issue remains. A reviewer may pass with recorded `minor` suggestions that do not harm reading or consistency.
- When a counter or consecutive-unresolved limit is reached, choose and retain the best available version, list its unresolved limitation, set `limit_reached`, stop automatic generation, and auto-finalize honestly without claiming `pass`.
- Auto-finalize both `passed` and `limit_reached` by updating `manifest.yaml` first, writing immutable `reviews/final.yaml` (or `reviews/final-rev-NN.yaml` for post-delivery rework) once as a derived snapshot, and passing `validate_manifest.py --phase complete`.

## Common mistakes

| Mistake | Correction |
| --- | --- |
| Pausing for manual human approval gates | Run independent sub-agent review at `script_review`, `anchor_review`, and `reviewing`, then auto-finalize and deliver directly. |
| Treating scattered notes as project state | Put state, copy, prompts, paths, dependencies, invalidations, review records, runtime config, and counters in `manifest.yaml` only. |
| Keeping the visual rules in prose | Maintain exact machine-readable tokens and exclusions in `visual-bible.yaml`. |
| Generating art against a guessed region | Run `calculate_layout.py --write`, require at least 50%, and pass the recorded box to anchors and page generation. |
| Letting copy consume the illustration | Shorten or split the page and recalculate in `script_review`; never shrink type or lower the 50% threshold. |
| Requiring external image API keys | Use Antigravity's built-in `image-generator` sub-agent (prefer Nano Banana latest) or CodeX's built-in GPT-6.3 Astra capability. |
| Using `area` or multiple owners | Give each atomic issue exactly one `owner`: `content`, `image`, `layout`, or `system`. |
| Omitting correction order | Add `depends_on` whenever one action changes another action's input. |
| Stopping without a usable handoff | Retain the best card version, state its unresolved limitation, and auto-finalize cleanly. |
| Letting a generator approve its work | Keep generator and reviewer strictly isolated across script, anchor, and card reviews. |
