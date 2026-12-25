# dogfooded-skills

A cross-platform agent skill library compatible with 41+ agents via the [Vercel `npx skills`](https://skills.new) ecosystem. Built and battle-tested internally at [fellowship-dev](https://github.com/fellowship-dev) — established skills come from real production workflows. New experimental entries are identified explicitly and do not inherit those usage claims.

## What Are Skills?

Agent **skills** are markdown files placed at `.claude/skills/<skill-name>/SKILL.md`. When invoked via skill invocation or referenced in the project instructions file, the skill's content is loaded into the agent's context — giving it persistent, reusable capabilities without burning prompt space on every message.

Skills are not prompts. They are **runbooks**: structured, concrete instructions with real commands, decision tables, and explicit gotchas. A good skill makes the agent behave like a domain expert, not a generalist guesser.

## Install

Install all skills:

```bash
npx skills add fellowship-dev/dogfooded-skills --full-depth --skill '*' -y
```

Install specific skills by name:

```bash
npx skills add fellowship-dev/dogfooded-skills --full-depth --skill 'entropy-check' --skill 'hookshot' -y
```

> **Note:** `--full-depth` is required because skills are organized in namespace subdirectories (`ops/`, `product/`, `meta/`). Without it, only top-level skills are discovered.

## Skill Catalog

### meta

Skills about the skills system itself.

| Skill | Description |
|-------|-------------|
| [`meta/skill-builder`](skills/meta/skill-builder/) | How to write a high-quality agent skill for this library |

### product

Skills for product development workflows.

| Skill | Description |
|-------|-------------|
| [`product/spec-plan`](skills/product/spec-plan/) | Relentless design interview — walk the decision tree one branch at a time until shared understanding |
| [`product/create-compelling-prs`](skills/product/create-compelling-prs/) | Body templates, visual evidence, and the self-audit checklist for a PR that convinces in 2 minutes |
| [`product/create-compelling-issues`](skills/product/create-compelling-issues/) | Search open/closed issues and merged PRs first, resolve filing policy from the repo playbook, file evidence-grounded issues |

### ops

Skills for CI, deployment, operations, and evidence workflows.

| Skill | Description |
|-------|-------------|
| [`ops/jev-label-and-act`](skills/ops/jev-label-and-act/) | Experimental: extract reusable stored-evidence labeling, local action selection, budget controls and feedback from a working consumer |
| [`ops/entropy-check`](skills/ops/entropy-check/) | Sensor — checks doc freshness and computes domain quality grades. Updates QUALITY_SCORE.md |
| [`ops/hookshot`](skills/ops/hookshot/) | Agent enforcement hooks for Claude Code and Codex — doc reminders before edits, skill-drift and markdown-lint warnings, session preflight and the delivery gate that checks a session against its outcome contract |
| [`ops/visual-evidence`](skills/ops/visual-evidence/) | Playwright screenshots and GIF recordings for PR evidence |
| [`ops/docs-review`](skills/ops/docs-review/) | Detect drift between docs/ and source code — flags, states, config keys, and paths |
| [`ops/setup-github`](skills/ops/setup-github/) | Set up GitHub Actions workflows, labels, and project board |
| [`ops/daily-report`](skills/ops/daily-report/) | Standard format for daily/rollcall team reports |
| [`ops/write-report`](skills/ops/write-report/) | Write a mission report to reports/ — resolves paths, generates timestamps, posts to Quest |
| [`ops/weekly-plan`](skills/ops/weekly-plan/) | Interactive weekly planning session for ONE team (CC / pylot chat) — plan-vs-actual scorecard, full linked briefing (last week, in-flight, half-done epics, colleagues' work), then a spec-plan-style interview (one question per turn, recommendation-first), anti-ghost triage, agent-ready epic slices, goals with done-conditions + expiring focus block, budget + hourly auto-pylot tuning. Run once per team, sequentially |
| [`ops/seo-workflows`](skills/ops/seo-workflows/) | **Frozen October 2026 version:** development moved to Fellowship's private Unzip Marketing. Bounded site-owned audit, links, keywords, complete content and weekly/monthly evidence workflows |
| [`ops/seo-ops`](skills/ops/seo-ops/) | Evidence-first pre-launch, production, incident, and recurring SEO audits with deterministic static checks, browser boundaries, multilingual controls, and a reusable casebook |
| [`ops/vercel-ops`](skills/ops/vercel-ops/) | Safe project guards, environment-variable synchronization, explicit previews, deployment-protection checks, and custom-domain verification for existing Vercel projects |
| [`ops/cloudflare-ops`](skills/ops/cloudflare-ops/) | Audit-before-mutation Cloudflare operations: token capability checks, DNS changes and cutovers, Workers, Turnstile, Email Routing, and canonical-host Redirect Rules with verification and rollback |
| [`ops/dx-metrics`](skills/ops/dx-metrics/) | Measure AI-agent adoption and its effect on delivery — DX Core 4 speed/quality/impact, `Co-Authored-By` adoption curves, cycle time, ownership risk — from git + the GitHub API into a self-contained HTML dashboard. Aggregate by default; per-person data is opt-in and never a throughput leaderboard |
| [`ops/jev-search-and-rerank`](skills/ops/jev-search-and-rerank/) | Experimental query-specific retrieval, bounded reranking and conversational feedback; host integration required, production gains unmeasured |
| [`ops/trash-truck`](skills/ops/trash-truck/) | Investigate product, code, and operational surfaces for evidence-backed retirement; nominate up to three material candidates and require bounded owner selection before action. Scheduled runs only maintain the review record. — **breaking:** the `focus:<name>` invocation grammar was replaced by `mode:` / `candidate:` / `persist:`; see note below. |

> **Trash Truck migration:** the former `focus:<name>` invocation is no longer accepted. Use `mode:interactive` with optional `candidate:"<description>"`, or `mode:scheduled` with the optional `persist:github` grant.

## Jev label-and-act migration

`jev-label-and-act` is the current name of the former `label-and-act` skill.
The procedure and action authority are unchanged. Existing pinned installs remain
available at their old revision; new installations use the canonical name:

```bash
npx skills add fellowship-dev/dogfooded-skills --full-depth --skill jev-label-and-act -y
```

For an existing installation, record its source revision and local metadata,
install the new name in a staging project first, then update active wrapper links
and discovery entries to `jev-label-and-act`. Preserve host-owned metadata and
invocation policy. Verify the new installation before retiring the old entry;
keep one installed implementation. Installers do not automatically migrate
renamed lock entries, home discovery links, or wrapper references.

Retain historical receipts and observed usage names. Where a host aggregates
usage, map `label-and-act` to `jev-label-and-act` at read time and retain the
observed name as provenance. Do not rewrite past evidence. Rollback uses the
recorded old revision, lock entry, metadata and discovery targets together.
This rename establishes identity and distribution only, not capability quality.

## Namespace Convention

Skills are organized into three namespaces:

| Namespace | Purpose |
|-----------|---------|
| `meta/` | Skills about building and managing skills |
| `product/` | Skills for product development: PRDs, planning, requirements |
| `ops/` | Skills for operations: CI, auditing, evidence capture |

Each skill lives at `skills/<namespace>/<skill-name>/SKILL.md`.

## Install Gotchas

- **`--full-depth` is required** for bulk install (`--skill` flag). Without it, only top-level skills are discovered — namespaced skills under `ops/`, `product/`, `meta/` are silently skipped.
- **`--skill` must be repeated per skill**, not comma-separated: `--skill 'entropy-check' --skill 'hookshot'` (not `--skill 'entropy-check,hookshot'`).
- **Subpath syntax** works for single skills but needs the full path including the `skills/` prefix: `fellowship-dev/dogfooded-skills/skills/ops/entropy-check`.
- **`--skill '*'`** installs all discovered skills.

## Design Principles

1. **Agent-agnostic** — skills work with any agent that supports the Vercel skill format, not just one tool
2. **Concrete over abstract** — every skill ships with real commands, not pseudocode
3. **Explicit gotchas** — if something can go wrong, the skill says so
4. **Decision tables** — when there are multiple paths, a table makes the choice clear
5. **Minimal frontmatter** — only Vercel standard fields (`name`, `description`, `allowed-tools`)
6. **Self-contained** — a skill can be dropped into any project and work without external docs

## Contributing

`specs/<number>-<slug>/` is the authoritative store for active implementation specs. `docs/plans/` contains non-normative delivery records and `docs/evidence/` contains immutable verification receipts; executable skill behavior remains owned by `skills/`.

See the [`meta/skill-builder`](skills/meta/skill-builder/) skill for the complete authoring standard.

In short:
1. Write the skill following the skill-builder standard
2. Place it in the correct namespace (`meta/`, `product/`, or `ops/`)
3. Use only Vercel standard frontmatter: `name`, `description`, and optionally `allowed-tools`
4. Run it at least five times against real workloads
5. Open a PR — the benchmark results go in the PR body

### Jev evidence companion

`jev-label-and-act` and `jev-search-and-rerank` share the non-invokable
[`jev-evidence`](skills/ops/jev-evidence/SKILL.md) companion. Install it explicitly
alongside either pattern at the same immutable revision. The pattern entry points
check a version and byte manifest before validation, portable export or zero-call
numerical replay. This distribution provides offline L1 mechanics; host adapters
and independently measured workflow quality remain the installing host's work.
