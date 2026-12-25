# Visual system

Read this reference before planning pages, writing prompts, creating anchors, selecting runtime image-generation settings, or reviewing originality. Keep these decisions in the post's `visual-bible.yaml`.

## Fixed foundation

Produce 1080×1440 RGB PNG cards on a stable grid with generous whitespace, thin dividers, strong hierarchy, and low visual noise.

Use this exact fixed palette:

| Token | Hex | Use |
| --- | --- | --- |
| `background` | `#FAFAF8` | Warm-white page background |
| `surface` | `#F0F0EE` | Information blocks and pale sections |
| `ink` | `#0A0A08` | Titles, body text, and principal line art |
| `solid` | `#000000` | Character solids and maximum contrast |
| `accent` | `#012FA7` | Blue headings, labels, and emphasis blocks |
| `annotation` | `#854953` | Hand-drawn underline, arrow, or sparse annotation |
| `muted` | `#747472` | Headers, English kickers, and secondary information |
| `divider` | `#D1D1CF` | Dividers and weak boundaries |

Do not override colors per post, including during anchor review. Independent anchor review verifies only the anchors made with these exact values; it is not a theme-selection step. To introduce another theme, first update the skill's fixed palette, bundled theme, validator, documentation, and regression fixtures together, then revalidate the skill before generating any post.

Use `Maple Mono NF CN` for every composed text element. Provide regular and bold font paths when discovery is unavailable. Fail explicitly if the family, required weight, Chinese glyph, or punctuation glyph is missing. Never fall back silently, bundle a font in the public skill, rasterize model-generated copy, shrink type to hide overflow, or bypass the renderer's checks.

## Choose one of four layouts

1. **Cover (`cover`)** — Use the largest title, least copy, strongest original metaphor, and broadest whitespace. Make readers want to open the article through a compelling copy–illustration combination grounded in its thesis.
2. **Standard chapter (`standard`)** — Explain one chapter claim with one illustration region and a small number of supporting text blocks.
3. **Comparison/list (`comparison` or `list`)** — Use only for genuinely parallel, classified, sequential, or contrasted material. Give peer items equal visual rank; do not force prose into boxes.
4. **Summary (`summary`)** — Recombine the thesis into a conclusion, action, or interaction prompt. Do not repeat the entire article.

Split a page when its single claim cannot leave enough illustration space at the approved type scale. Keep title, body, illustration, divider, footer, signature, and safe margins inside the deterministic grid.

Render every reviewed display field at its bundled fixed scale: `kicker` 24, cover `title` 90 or other `title` 72, `subtitle` 30, `body` 34, and `emphasis` 28. Flow the fields downward using actual Maple Mono NF CN metrics and the bundled gaps; do not assign fixed-height copy boxes. Include every display field in glyph and layout preflight. Keep `must_keep` and `compressible` as validated workflow metadata; do not draw them a second time. Never shrink a field to make it fit.

## Build a cover that earns the next read

Compare different copy–illustration combinations during `script_review`, then select one and explain its reading hook to the independent script reviewer. Start from a concrete reader problem, a question, a rhetorical challenge, or a counterintuitive implication of the source. Keep the language natural and specific; do not merely summarize the topic or attach a question mark to it. The article must answer the question or substantiate the promised insight.

Use contrast, humor, analogy, or personification when it makes that hook clearer. Let the copy pose the tension and the illustration add an unexpected relationship, consequence, or emotion. Keep one readable focal idea within the same minimal editorial line art, fixed palette, flat treatment, and sparse detail. These are expressive options, not requirements to combine every device. With characters disabled, use object or spatial analogies instead.

| Combination | Assessment |
| --- | --- |
| “任务清单与上下文？” + an ordinary checklist | A topic label with a question mark; neither element gives a concrete reason to keep reading. |
| “清单写满了，先做哪件？” + a character holding an enormous checklist at a fork with no directional cues | The copy names a recognizable dilemma; the image adds the contrast between many recorded tasks and missing decision context. Use only when supported by the source. |
| “一个清单，让效率暴涨十倍！” + a triumphant character | An unsupported outcome for the fixture article; attention alone does not make a valid cover. |

Judge the pair together: identify the reader's reason to continue, what the image contributes beyond the title, and where the source delivers on the promise. A literal restatement of the title, an unrelated joke, or a merely decorative illustration requires revision. Do not require measured click-through rates or fabricate an effectiveness score.

## Differentiate planned metaphors

Read all page claims and metaphors together during planning and `script_review`, including non-adjacent pages, cover, and summary. Compare the core scene, the subject's action or relationship, and the meaning carried by the metaphor. Change a later concept that tells the same visual story; a new viewpoint, pose, or differently shaped prop alone is insufficient.

Preserve the original character and visual anchors across pages. For example, the same character dragging a list that loses context cards and later dragging a board that loses notes repeat the same mechanism. A later scene where that character chooses among containers for goals, constraints, and next steps can express a distinct claim while retaining continuity.

Keep this check at the brief level. The user judges duplication between finished illustrations after delivery; do not run automatic whole-set image comparisons or similarity scoring. When the user reports a duplicate, replace the later expression and review only the reported pair for that repair. Originality checks against external references remain separate and required.

## Calculate the illustration region

Use the fixed 1080×1440 canvas and the bundled layout contract:

- keep 80 px left/right margins and 72 px top/bottom margins;
- treat the kicker as the page header and reserve the measured footer for page number and signature;
- place 24 px between non-empty copy blocks, 24 px before the divider, 20 px after it, and 40 px between illustration and footer;
- start the illustration after the measured copy and divider, then extend it to the footer safety gap.

Calculate `illustration_share` as:

```text
illustration box area
────────────────────────────────────────────────────────────
safe-column area from top margin to illustration bottom
```

The illustration box and safe column have the same width, so the ratio is also their height ratio. Require `illustration_share >= 0.5` for every page. If a page falls below 50%, shorten or split its copy in `script_review`, then recalculate before dispatching independent script review; invalidate any prior `reviews.script` pass if the copy changes. Never reduce type, margins, footer clearance, or the threshold.

Run `scripts/calculate_layout.py --write <post-dir>` on the draft in `script_review`. Record its versioned fingerprint, copy bottom, divider, illustration box, and share in each manifest page. Any change to displayed copy, page type, font family, footer, canvas, or layout rules makes the fingerprint stale and requires recalculation. Passing review alone does not change geometry; retain the valid calculation when its inputs are unchanged.

## Generate illustrations across runtimes (Antigravity & CodeX)

Use the active runtime's built-in subscription image-generation capability out of the box so the skill works cleanly in both Antigravity and CodeX without requiring external third-party image API keys:

- **Antigravity runtime (`runtime: antigravity`)**: Prefer dispatching Antigravity's built-in **`image-generator` sub-agent** (powered by **Nano Banana**, explicitly preferring the **Nano Banana latest** capability, `model_preference: nano-banana-latest`). Supply the exact calculated canvas/illustration box pixel dimensions and aspect ratio from `manifest.yaml`, the `visual-bible.yaml` visual constraints, and the exact reference image paths (`style-anchor.png`, plus `character-sheet.png` when enabled; for revisions, also include the current illustration and routed actions).
- **CodeX runtime (`runtime: codex`)**: Prefer using the built-in **GPT-6.3 Astra** image generation capability/skill included in the CodeX plan (`provider: gpt-6.3-astra`, `model_preference: gpt-6.3-astra`). Supply the same exact calculated illustration box dimensions and aspect ratio, `visual-bible.yaml` constraints, and visual anchor reference image paths (`style-anchor.png`, plus `character-sheet.png` when enabled; and current illustration + routed actions for revisions).
- **Universal role isolation**: On both Antigravity and CodeX, keep image generation (`generator`) strictly separated from visual review (`reviewer`). Never allow the generator sub-agent or generation pass to review or approve its own anchors or page illustrations.

## Create original line art

Build each prompt from this recipe:

```text
Original minimal editorial line-art illustration for a Chinese social card;
[one reviewed subject] expresses [one reviewed relationship or change] through
[new spatial metaphor]; irregular hand-drawn ink contours, sparse flat shapes,
asymmetric balanced composition, generous warm-white negative space, restrained use
of the supplied exact palette, consistent line weight and complexity with the supplied
style anchor; no typography, letters, numbers, labels, signature, logo, or watermark.
```

Specify only the page's subject, relation, viewpoint, focal point, and needed anchor continuity. Ask for a transparent or clean background only when composition requires it. Keep lighting flat and detail sparse so deterministic typography remains dominant.

Include the calculated illustration box width, height, and aspect ratio in every anchor and page-generation brief. Compose the focal subject for that box rather than relying on later cropping. The renderer may only scale the layer proportionally and center it inside the box.

Exclude these concepts:

- photorealism, stock photography, 3D rendering, glossy gradients, cinematic lighting, complex shadows, texture noise, and decorative clutter;
- readable text, pseudo-Chinese glyphs, letters, numbers, labels, logos, watermarks, signatures, and account branding;
- copied mascots, recognizable proprietary characters, traced poses, exact reference compositions, or near-duplicates of individual reference illustrations;
- extra focal subjects, unexplained symbols, ornamental frames, and any element that competes with the page's one central claim.

## Use an optional original character

Default to one newly designed abstract character only when it improves narrative continuity. Define its unique silhouette, head/body ratio, eye form, limb construction, fill/outline treatment, line irregularity, and allowed viewpoints in `visual-bible.yaml`. Vary gesture and role by page while preserving those invariants.

Use the character as observer, actor, or bearer of a problem; do not let it become decorative branding. When the user disables characters, omit `character-sheet.png` and use objects, space, paths, barriers, scale, or abstract relationships instead. Never infer a character from a reference mascot.

## Build and pass anchors

After `script_passed` and successful layout calculation, enter `anchor_review` and create `style-anchor.png` from the reviewed copy themes and calculated illustration boxes using the active runtime's built-in image generator. Use the most constrained box to demonstrate line quality, exact palette, whitespace, density, contrast, and texture without copying any eventual page composition. When characters are enabled, create `character-sheet.png` with neutral front, side, and action views that lock the character invariants.

When a project reuses a verified persistent brand anchor, copy those anchor PNGs into `style-anchor.png` (and `character-sheet.png` when enabled), set `reviews.anchor.reused_brand_anchor: true`, and still run independent anchor review to verify exact compatibility with the current `visual-bible.yaml` and calculated illustration boxes.

Dispatch an independent anchor review sub-agent (separate from the generator) to check the anchors against `visual-bible.yaml`. Once passed, record `reviews.anchor` in `manifest.yaml` and proceed directly to batch illustration generation without waiting for manual confirmation.

Pass `visual-bible.yaml`, `style-anchor.png`, and the optional `character-sheet.png` to every generation. For revisions, also pass the current illustration and only the routed review actions. Do not describe anchors from memory or replace them with a reference URL.

## Check originality

Use external references only to infer high-level qualities such as editorial restraint, whitespace, hierarchy, and simple line work. During independent anchor review and card review, compare the entire set and each card against the references:

- Reject matching character silhouettes, facial systems, distinctive props, poses, signatures, brand marks, or page-specific object combinations.
- Reject substantially matching subject placement, camera angle, visual path, or negative-space contour on a reference page.
- Require the new metaphor to follow the article's claim rather than the reference's scene.
- Record originality as an independent-review concern; route a local copied element to `image` and a repeated system-level resemblance to `system`.

Similarity in broad style alone is not a defect; similarity in protectable or page-specific expression is.
