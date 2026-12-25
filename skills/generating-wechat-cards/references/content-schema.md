# Content and review schemas

Read this reference before creating or changing project files, writing a review, or finalizing delivery. Store every post in a user-selected Git project, never inside the skill.

## Project invariants

Use `manifest.yaml` as the single source of truth for current state, reviewed copy, calculated page geometry, prompts, artifact paths, dependencies, invalidations, independent stage review records, runtime image-generation configuration, counters, and auto-finalization delivery records. Do not create a second storyboard, task-state file, or delivery manifest.

Keep each `reviews/round-NN.yaml` immutable after writing it. Corrections belong in a new round file. Write `reviews/final.yaml` once as an immutable snapshot derived from `manifest.yaml` upon auto-finalization; never use it as mutable workflow state. If the user requests post-delivery rework after inspecting the delivered cards, keep `reviews/final.yaml` untouched and write a new immutable `reviews/final-rev-NN.yaml` (starting at `reviews/final-rev-01.yaml`) when that rework auto-finalizes. Use the exact role paths shown below: `source.md`, `visual-bible.yaml`, `cards/<page-id>.png`, and versioned `illustrations/<page-id>-vNN.png`. Use lowercase `.png`, unique page/card/illustration paths, and real output directories; never use a symlink as an output or output parent.

```text
<post-dir>/
├── source.md
├── manifest.yaml
├── visual-bible.yaml
├── style-anchor.png
├── character-sheet.png        # only when enabled
├── illustrations/             # retain versioned page layers
├── cards/                     # current valid pNN.png files
└── reviews/
    ├── round-01.yaml
    ├── final.yaml             # initial auto-finalized snapshot (immutable)
    └── final-rev-01.yaml      # optional post-delivery rework snapshot (immutable)
```

## `manifest.yaml`

Use one page entry per output card in publication order. Keep maximum counters fixed at three; count an initial image generation as one and do not count layout-only rerenders.

```yaml
post:
  slug: durable-task-lists
  thesis: 任务清单必须保存判断所需的上下文
  status: reviewing
  generation_round: 1
  max_generation_rounds: 3
  user_overrides:
    page_count: 2
    character_enabled: true
source: source.md
visual_bible: visual-bible.yaml
image_generation:
  runtime: antigravity
  provider: image-generator
  model_preference: nano-banana-latest
anchors:
  style: style-anchor.png
  character: character-sheet.png
reviews:
  script:
    status: passed
    reviewer: independent-script-reviewer
    reviewed_at: "2026-07-21T09:30:00+08:00"
  anchor:
    status: passed
    reviewer: independent-anchor-reviewer
    reviewed_at: "2026-07-21T10:10:00+08:00"
    reused_brand_anchor: false
delivery:
  status: pending
  finalized_at: null
  final_review: null
finalization: null
invalidations: []
pages:
  - id: p01
    order: 1
    type: cover
    status: reviewing
    central_claim: 清单失效，是因为动作与判断上下文分离
    title: 任务清单为什么总会失效
    kicker: CONTEXT / DECISIONS
    subtitle: 动作留下了，判断依据却丢了
    body: 清单记录动作，却经常丢失决定动作的上下文。
    emphasis:
      - 判断上下文
    must_keep:
      - 清单记录动作
    compressible:
      - 判断依据却丢了
    visual_metaphor: 原创抽象角色拖动清单，背景卡片从连接处脱落
    illustration_prompt: >-
      Original minimal editorial line art of an abstract character pulling a task
      list while detached context cards fall behind; no text, logo, or watermark.
    layout:
      version: 1
      fingerprint: "<calculated SHA-256>"
      copy_bottom: 581
      divider_y: 605
      illustration_box: {x: 80, y: 625, width: 920, height: 673}
      illustration_share: 0.5489
    depends_on: []
    image_generation_count: 1
    max_image_generations: 3
    illustration: illustrations/p01-v01.png
    card: cards/p01.png
    invalidated_by: []
  - id: p02
    order: 2
    type: list
    status: reviewing
    central_claim: 先区分目标、约束和下一步
    title: 先分清三件事
    kicker: GOAL / CONSTRAINT / NEXT
    subtitle: 三种信息承担不同职责
    body: 目标决定方向，约束限定空间，下一步只负责推进。
    emphasis:
      - 目标
      - 约束
      - 下一步
    must_keep: []
    compressible: []
    visual_metaphor: 三个不同形状的容器按决策顺序连接
    illustration_prompt: >-
      Original minimal editorial line art of three distinct containers connected
      in sequence; no text, logo, or watermark.
    layout:
      version: 1
      fingerprint: "<calculated SHA-256>"
      copy_bottom: 483
      divider_y: 507
      illustration_box: {x: 80, y: 527, width: 920, height: 771}
      illustration_share: 0.6289
    depends_on:
      - p01
    image_generation_count: 1
    max_image_generations: 3
    illustration: illustrations/p02-v01.png
    card: cards/p02.png
    invalidated_by: []
```

Required validator-facing values are `post.slug`, `post.thesis`, `post.status`, both post counters, exact `source` and `visual_bible` paths, both independent stage review records (`reviews.script` and `reviews.anchor`, each with `status: passed`, independent non-empty `reviewer`, and non-empty `reviewed_at`), the required anchor paths, and a non-empty `pages` list. Legacy human-approval `approvals` mappings are obsolete and rejected by the validator. Every page requires `id`, a type from `cover|standard|comparison|list|summary`, `title`, `kicker`, non-empty `subtitle`, `body`, non-empty-string lists `emphasis`, `must_keep`, and `compressible` (each list may be empty), `visual_metaphor`, `illustration_prompt`, a current calculated `layout`, both page counters, canonical `illustration` and `card`, and `status`.

`image_generation` is optional in minimal manifests and strictly validated whenever present:
- **Antigravity**: `runtime: antigravity`, `provider: image-generator`, `model_preference: nano-banana-latest` (must start with `nano-banana`).
- **CodeX**: `runtime: codex`, `provider: gpt-6.3-astra`, `model_preference: gpt-6.3-astra` (must start with `gpt-6.3-astra`).
- Never include external third-party API key fields (`api_key`, `api_key_env`, `external_api_key`).
- Reviewer identifiers (`reviews.script.reviewer`, `reviews.anchor.reviewer`, and `reviews/round-NN.yaml` `reviewer`) must identify an independent reviewer and must never match a generator/self-review role or the declared `image_generation.provider`.

`reviews.anchor.reused_brand_anchor` is an optional boolean (`true` when reusing a verified persistent brand anchor copied into `<post-dir>`, `false` otherwise).

Every `must_keep` item must appear verbatim within one displayed `title`, `kicker`, `subtitle`, `body`, or `emphasis` value. The renderer draws those displayed fields; `compressible` is non-displayed editing metadata, and neither metadata list is drawn or glyph-checked separately. All displayed copy uses the bundled fixed font sizes and measured flow. Create the fixed `visual-bible.yaml` and run `scripts/calculate_layout.py --write <post-dir>` in `script_review`, before dispatching independent script review, to create the layout object; never invent its fingerprint or geometry. Require `illustration_share >= 0.5`. Resolve glyph or space failures in `script_review`, never by automatic shrinking. If already-reviewed copy changes, invalidate `reviews.script`, recalculate, and re-run independent script review.

Use only these post workflow states: `draft`, `script_review`, `script_passed`, `anchor_review`, `anchor_passed`, `generating`, `reviewing`, `revising`, `passed`, or `limit_reached`. Record every invalidation with affected page, invalidated artifacts, reason, originating issue, and timestamp.

For targeted pre-generation validation, set the post and target pages to `generating` or `revising`. Non-target pages can retain any complete-phase state: `generating`, `reviewing`, `revising`, `passed`, or `limit_reached`. Their illustrations must exist and their layouts and other deterministic constraints must still be valid. Omitting `--page-id` makes every page a generation target.

## `visual-bible.yaml`

Record the complete visual system. Keep all eight palette tokens exact; per-post replacement themes are forbidden. Independent anchor review verifies only the style and optional character anchors made with those fixed values. Use null font paths only when local discovery can locate and verify both required Maple weights.

```yaml
canvas: {width: 1080, height: 1440}
typography:
  family: Maple Mono NF CN
  regular_path: null
  bold_path: null
palette:
  background: "#FAFAF8"
  surface: "#F0F0EE"
  ink: "#0A0A08"
  solid: "#000000"
  accent: "#012FA7"
  annotation: "#854953"
  muted: "#747472"
  divider: "#D1D1CF"
layout:
  margin_x: 80
  margin_top: 72
  margin_bottom: 72
  block_gap: 24
  copy_to_divider_gap: 24
  divider_to_illustration_gap: 20
  illustration_to_footer_gap: 40
  min_illustration_share: 0.5
line_art:
  quality: irregular-hand-drawn
  complexity: sparse
  shading: flat
illustration:
  character_enabled: true
  character:
    silhouette: original rounded wedge body
    proportions: "head:body = 1:2"
    eyes: two uneven solid dots
    viewpoints: [front, side, three-quarter]
  prohibited:
    - photorealism
    - 3d rendering
    - readable text or pseudo-Chinese glyphs
    - copied reference mascot
    - copied page composition
    - logo, signature, or watermark
anchors:
  style: style-anchor.png
  character: character-sheet.png
originality:
  reference_use: high-level style only
  reject_page_specific_similarity: true
footer:
  signature: "长期项目笔记"
```

Set `illustration.character_enabled: false`, `illustration.character: null`, and `anchors.character: null` when characters are disabled; do not create `character-sheet.png`.

## `reviews/round-NN.yaml`

Write one immutable file after each independent card review. Use `pass` or `revise` for a round verdict. Give each atomic issue exactly one `owner` from `content`, `image`, `layout`, or `system`. Use `depends_on` only for issue IDs that must be resolved first. On re-review, set every previously reported issue's `resolution` to exactly `resolved`, `partially_resolved`, or `unresolved`.

Use the existing issue fields to name the exact wording, rendered defect, or failed cover criterion and give an actionable correction. For user-reported duplicate illustrations, file the issue under the later page, identify the earlier page and repeated mechanism in `issue`, and specify the different expression in `action`. Do not add automated whole-set illustration duplication checks. A pass requires the copy and cover criteria in `SKILL.md` and the normal quality checks, not an automated guarantee of distinct illustrations.

Give every issue a `critical`, `major`, or `minor` severity. Keep harmless style preferences `minor`: they neither initiate automatic image generation nor count toward consecutive-unresolved stopping. Explicitly marked minor issues are excluded; reviews lacking severity retain the validator's existing conservative stopping behavior. Keep first-round and partial-resolution handling unchanged.

```yaml
round: 2
generation_round: 2
reviewer: independent-review-agent
verdict: revise
reviewed_at: "2026-07-21T11:40:00+08:00"
inputs:
  manifest: manifest.yaml
  visual_bible: visual-bible.yaml
  prior_review: reviews/round-01.yaml
global_issues: []
pages:
  - page: p03
    issues:
      - id: p3-content-01
        severity: major
        owner: content
        issue: 核心结论没有说明权限边界
        action: 将副标题改为明确的权限判断句
        resolution: resolved
      - id: p3-image-01
        severity: major
        owner: image
        issue: 插图只表达连接，没有表达受控访问
        action: 保留原创角色，增加闸门和权限凭证隐喻
        depends_on:
          - p3-content-01
        resolution: partially_resolved
      - id: p3-layout-01
        severity: major
        owner: layout
        issue: 当前成图仍显示上一版副标题，与已评审文案和当前有效布局不符
        action: 使用当前有效输入重新渲染 p03，保留仍适配插图区域的插画
        depends_on:
          - p3-content-01
        resolution: unresolved
```

For a first-round issue, omit `resolution` because no previous correction exists. Do not use `area`, joint owners, free-form resolution values, or a compound issue covering unrelated corrections.

For crowding caused by copy, use `owner: content` with an action such as “合并重复说明，重新计算布局并重跑独立脚本评审”; rerendering identical valid inputs will not change the result. Route an unclear illustration composition to `image`. Fixed type, spacing, palette, and the illustration minimum are not reviewer-adjustable layout options.

## Auto-finalization manifest record: pass

As soon as independent card review has no open `critical` or `major` issue, auto-finalize directly in `manifest.yaml` without pausing for manual approval:

```yaml
post:
  status: passed
delivery:
  status: auto_finalized
  finalized_at: "2026-07-21T12:20:00+08:00"
  final_review: reviews/final.yaml
finalization:
  verdict: pass
  generation_rounds_used: 2
  review_rounds: 2
  stop_reason: null
  best_versions:
    - {page: p01, illustration: illustrations/p01-v01.png, card: cards/p01.png}
    - {page: p02, illustration: illustrations/p02-v02.png, card: cards/p02.png}
  remaining_issue_ids: [p2-layout-02]
```

After updating `manifest.yaml`, immediately derive and write immutable `reviews/final.yaml`, run `validate_manifest.py --phase complete <post-dir>`, and present the finished cards plus accompanying post copy directly to the user.

## `reviews/final.yaml`: auto-finalized pass snapshot

Derive this file from the auto-finalized manifest and write it once. Do not mutate it later.

```yaml
verdict: pass
delivery_status: auto_finalized
finalized_at: "2026-07-21T12:20:00+08:00"
generation_rounds_used: 2
review_rounds: 2
stop_reason: null
best_versions:
  - {page: p01, illustration: illustrations/p01-v01.png, card: cards/p01.png}
  - {page: p02, illustration: illustrations/p02-v02.png, card: cards/p02.png}
remaining_issues:
  - id: p2-layout-02
    severity: minor
    owner: layout
    issue: 页脚上方留白略多，但不影响阅读或一致性
    action: 保留固定页脚与留白，仅记录审美建议
    resolution: unresolved
review_summary:
  script_reviewer: independent-script-reviewer
  anchor_reviewer: independent-anchor-reviewer
  card_reviewer: independent-review-agent
```

The snapshot must match `manifest.yaml`'s `finalization.verdict` and `delivery.status`.

## Auto-finalization manifest record: limit reached

When the set or a page reaches three image generations, or the same non-minor issue is unresolved for two consecutive rounds, stop automatic generation, select the best existing version per page (rerendering any card whose best version differs from the latest output while still in `reviewing`/`revising`), and auto-finalize directly in `manifest.yaml`:

```yaml
post:
  status: limit_reached
delivery:
  status: auto_finalized_with_limitations
  finalized_at: "2026-07-21T12:25:00+08:00"
  final_review: reviews/final.yaml
finalization:
  verdict: limit_reached
  generation_rounds_used: 3
  review_rounds: 3
  stop_reason:
    code: consecutive_unresolved
    issue_id: p3-image-01
    detail: p3-image-01 remained unresolved in rounds 2 and 3
  best_versions:
    - page: p03
      illustration: illustrations/p03-v02.png
      card: cards/p03.png
      selected_because: v02 communicates the access boundary more clearly than v01 or v03
      limitation: 闸门与凭证的先后关系仍不够明确
  unresolved_issue_ids: [p3-image-01]
```

After updating `manifest.yaml`, immediately derive and write immutable `reviews/final.yaml`, run `validate_manifest.py --phase complete <post-dir>`, and deliver the best cards, accompanying post copy, and unresolved limitations directly to the user. Never claim `pass`.

## `reviews/final.yaml`: auto-finalized limit-reached snapshot

Derive this file from the auto-finalized manifest and write it once. State the concrete limitation and never use a `pass` verdict.

```yaml
verdict: limit_reached
delivery_status: auto_finalized_with_limitations
finalized_at: "2026-07-21T12:25:00+08:00"
generation_rounds_used: 3
review_rounds: 3
stop_reason:
  code: consecutive_unresolved
  issue_id: p3-image-01
  detail: p3-image-01 remained unresolved in rounds 2 and 3
best_versions:
  - page: p03
    illustration: illustrations/p03-v02.png
    card: cards/p03.png
    selected_because: v02 communicates the access boundary more clearly than v01 or v03
    limitation: 闸门与凭证的先后关系仍不够明确
unresolved_issues:
  - id: p3-image-01
    severity: major
    owner: image
    issue: 插图仍未清楚表达受控访问
    action: 需要人工重绘或更强的局部编辑能力
    depends_on:
      - p3-content-01
    resolution: unresolved
review_summary:
  script_reviewer: independent-script-reviewer
  anchor_reviewer: independent-anchor-reviewer
  card_reviewer: independent-review-agent
```

Use stop code `set_generation_limit`, `page_generation_limit`, or `consecutive_unresolved`. Keep unresolved issue IDs stable across rounds so the consecutive-round rule is auditable.

## Post-delivery user rework record

When the user requests follow-up edits or reports duplicate illustrations after seeing the auto-finalized delivery:
- Keep existing `reviews/round-NN.yaml` and `reviews/final.yaml` untouched on disk.
- Record the user request, affected pages, and routed issue ID in `manifest.yaml`'s `invalidations`.
- Transition `post.status` (and affected pages) to `revising` (or `script_review` / `anchor_review` when copy or visual system changed), set `delivery: {status: revising_after_delivery, finalized_at: null, final_review: null}`, and set `finalization: null`.
- Once rework finishes (`passed` or `limit_reached`), update `manifest.yaml` with `delivery.final_review: reviews/final-rev-01.yaml` (incrementing `rev-NN` for later rework rounds), write that new immutable snapshot, and run `validate_manifest.py --phase complete <post-dir>`.
