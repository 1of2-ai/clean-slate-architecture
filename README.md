# Clean-Slate Architecture

*A software architecture for agent-built codebases: strict build-graph walls, single-owner state, and flat internals that keep Working Set Radius constant as a codebase grows.*

**[Read the Full Specification (`SPEC.md`)](SPEC.md)** · **[`AGENTS.md` Kernel](AGENTS.md)** · **[Research Foundations](RESEARCH.md)**

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/topology-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/topology-light.svg">
  <img width="100%" alt="Clean-Slate Architecture 3-tier topology: App Shell dispatching down to three sealed slices separated by compiler-enforced bulkhead walls, with opt-in shared kits in libs/ and The Spine at the base." src="assets/topology-light.svg">
</picture>

> Looking for the full normative specification? It lives in **[`SPEC.md`](SPEC.md)**. This README covers pinning CSA into a repository and copy-paste prompts for your coding agent.

---

## Quick Start: Give a Prompt to Your Coding Agent

Pick the prompt that matches your repo and paste it into Claude Code, Codex, Cursor, or Antigravity. No manual setup steps required beforehand — the prompt handles pinning the submodule, syncing `AGENTS.md` / `CLAUDE.md`, and wiring checks.

### 1. Set Up a New Repository (Greenfield)

```text
Set up this repository using Clean-Slate Architecture (CSA):

1. Pin https://github.com/1of2-ai/clean-slate-architecture.git as an HTTPS git submodule at `docs/clean-slate-architecture` checked out to its latest release tag (`git -C docs/clean-slate-architecture describe --tags --abbrev=0 origin/main`).
2. Read `docs/clean-slate-architecture/SPEC.md` and `docs/clean-slate-architecture/AGENTS.md`.
3. If the runtime profile or stack is not already obvious from this repo, ask me two brief questions before scaffolding:
   - Profile 1 (multi-surface stateful UI app) or Profile 2 (headless engine, server, harness, or CLI)?
   - Language / native build workspace (SwiftPM, Cargo, pnpm/Nx, Go, Python)?
4. Run `python3 docs/clean-slate-architecture/scripts/sync-agents.py --init` to create root `AGENTS.md` (with canonical `csa-kernel` markers) and symlink `CLAUDE.md -> AGENTS.md`. Fill in the `## Commands` section with this repo's exact test and DAG commands, and never hardcode a CSA version string outside the synced markers.
5. Scaffold the minimal 3-tier native workspace (`spine/`, `slices/`, `app/`, and dev-only `test-support`), plus the Multi-Instance Isolation proof test in `app/tests/`.
6. Wire `sync-agents` and `check-agents` (`python3 docs/clean-slate-architecture/scripts/sync-agents.py [--check]`) into `Makefile` / `package.json`, add a native build-graph DAG check, enable `submodules: true` + `--check` in CI, and protect `/docs/clean-slate-architecture`, `/.gitmodules`, `/AGENTS.md`, and `/CLAUDE.md` in `.github/CODEOWNERS`.
7. Run the sync check, DAG check, and tests to confirm everything passes before finishing.
```

### 2. Pin CSA and Plan a Migration for an Existing Repository (Brownfield)

```text
Pin Clean-Slate Architecture (CSA) into this existing repository and draft a migration plan before moving production code:

1. Pin https://github.com/1of2-ai/clean-slate-architecture.git as an HTTPS git submodule at `docs/clean-slate-architecture` (or this repo's existing docs folder if it uses `documents/`) checked out to its latest release tag.
2. Read `docs/clean-slate-architecture/SPEC.md` and `docs/clean-slate-architecture/AGENTS.md`.
3. Run `python3 <subpath>/scripts/sync-agents.py --init` so root `AGENTS.md` carries the synced `csa-kernel` block (preserving any existing repo-specific instructions under `## Repo-Specific Rules` with `[why: ...]` tags) and `CLAUDE.md` symlinks to `AGENTS.md`. Wire `sync-agents` / `check-agents` into `Makefile` or `package.json`, CI (`submodules: true`), and `.github/CODEOWNERS`.
4. Inspect the existing codebase and present a concrete migration plan for my approval BEFORE moving or rewriting production code:
   - Recommended Profile (1 vs 2) and native build-graph tier layout (`spine/`, opt-in `libs/`, `slices/`, `app/`).
   - Cohesive vertical slice boundaries (flagging any horizontal layers or chatty peers that should merge, and any >2.5k LOC slices that warrant Depth-2 `kernel/ + cells/*`).
   - Subtraction-first migration waves that port one vertical capability end-to-end and delete the legacy state owner in the same cutover (zero dual-brain sync bridges).
```

### 3. Upgrade an Already-Pinned Repository to the Latest CSA Release

```text
Upgrade this repository's pinned Clean-Slate Architecture submodule to the latest upstream release tag:

1. Locate the `clean-slate-architecture` submodule (typically `docs/clean-slate-architecture`), record the currently pinned tag/commit, fetch tags (`git -C <subpath> fetch --tags origin`), and check out the latest release tag.
2. Run `python3 <subpath>/scripts/sync-agents.py` to update the synced `csa-kernel` block in `AGENTS.md` (and delete any legacy per-repo `sync_csa_agents.*` / `agents-csa.*` copy if one still exists, pointing `Makefile` / `package.json` / `check-dag` / CI directly at `<subpath>/scripts/sync-agents.py`).
3. Ensure `CLAUDE.md` symlinks to `AGENTS.md`, remove any hardcoded CSA version numbers outside the synced markers, and update any links to `<subpath>/README.md` to `<subpath>/SPEC.md` where appropriate.
4. Diff `<old-tag>..<new-tag>` on `SPEC.md` and `AGENTS.md` inside the submodule and summarize any architectural or gate changes that affect this repository.
5. Run `<subpath>/scripts/sync-agents.py --check --strict-claude-symlink`, the repo's DAG check, and tests to confirm everything is green.
```

### 4. Audit a CSA Repository Against the Four Outcome Tests

```text
Read `<subpath>/SPEC.md` (especially Section 6: Four Outcome Tests and Section 5.4: No Compliance Theater) and audit this repository strictly against the four outcome tests:

1. Working Set Radius: Can an agent change a feature by reading only the Spine and one slice (or `Spine + Slice Kernel + 1 Cell`)?
2. Single State Owner: Does every piece of mutable domain or lifecycle truth have one owner, with zero shadow copies, re-entrancy booleans, or dual-brain bridges?
3. Fast Boundary Oracles: Do slice tests run offline in under a second against the public entrypoint and catch real invariant bugs?
4. Clean-Slate Regenerability: Could we delete `slices/<x>/src/*` (and `cells/*`) and regenerate it cleanly from `SPEC.md` and `tests/`?

Report concrete violations with file paths and subtraction-first fixes. Do not suggest compliance theater, extra wrapper layers, or style churn on passing slices.
```

---

## Manual Setup & Upgrade Reference

If you prefer wiring it up yourself:

### Pin CSA into a Repository

```sh
git submodule add https://github.com/1of2-ai/clean-slate-architecture.git docs/clean-slate-architecture
git -C docs/clean-slate-architecture fetch --tags origin
git -C docs/clean-slate-architecture checkout "$(git -C docs/clean-slate-architecture describe --tags --abbrev=0 origin/main)"
python3 docs/clean-slate-architecture/scripts/sync-agents.py --init
```

*(Using HTTPS in `.gitmodules` avoids SSH key setup in CI. `sync-agents.py` also auto-detects custom docs directories such as `documents/clean-slate-architecture`.)*

### Wire Local & CI Gates

Add two targets to your `Makefile` (or equivalent `package.json` scripts) and call `--check` from your `check-dag` / CI pipeline:

```makefile
sync-agents:
	python3 docs/clean-slate-architecture/scripts/sync-agents.py

check-agents:
	python3 docs/clean-slate-architecture/scripts/sync-agents.py --check
```

In GitHub Actions, ensure `actions/checkout@v4` populates submodules:

```yaml
- uses: actions/checkout@v4
  with:
    submodules: true
- name: Verify CSA AGENTS.md sync
  run: python3 docs/clean-slate-architecture/scripts/sync-agents.py --check
```

Protect all four pin files in `.github/CODEOWNERS`:

```text
/docs/clean-slate-architecture @your-handle
/.gitmodules                   @your-handle
/AGENTS.md                     @your-handle
/CLAUDE.md                     @your-handle
```

### Day-2 Operations

```sh
# Fresh clone or new git worktree
git submodule update --init docs/clean-slate-architecture

# Upgrade to a newer CSA release tag
git -C docs/clean-slate-architecture fetch --tags origin
git -C docs/clean-slate-architecture checkout vX.Y.Z
python3 docs/clean-slate-architecture/scripts/sync-agents.py
```

---

## Repository Map

| Path | Purpose |
| --- | --- |
| [`SPEC.md`](SPEC.md) | Full normative Clean-Slate Architecture specification (topology, profiles, kernels, Depth-2 cells, verification, Four Outcome Tests). |
| [`AGENTS.md`](AGENTS.md) | Compact machine kernel (`## Authoring Rules`) synced verbatim into consuming repositories. |
| [`RESEARCH.md`](RESEARCH.md) | Verified bibliography of empirical agent studies and architectural lineages behind CSA. |
| [`VERSION`](VERSION) | Tracked semantic version stamped by `sync-agents.py` (deterministic even in shallow CI checkouts). |
| [`scripts/sync-agents.py`](scripts/sync-agents.py) | Zero-dependency Python 3 tool to `--init`, sync, and `--check` root `AGENTS.md` and `CLAUDE.md`. |
