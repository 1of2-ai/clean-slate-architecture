#!/usr/bin/env python3
"""Initialize, sync, or verify a consuming repo's root AGENTS.md against the pinned CSA submodule.

Usage:
  python3 docs/clean-slate-architecture/scripts/sync-agents.py --init
  python3 docs/clean-slate-architecture/scripts/sync-agents.py
  python3 docs/clean-slate-architecture/scripts/sync-agents.py --check
  python3 docs/clean-slate-architecture/scripts/sync-agents.py --repo-root /path/to/repo --check
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

START_MARKER = "<!-- csa-kernel:start -->"
END_MARKER = "<!-- csa-kernel:end -->"
START_PATTERN = re.compile(r"^<!--\s*csa-kernel:start\b.*?-->$", re.MULTILINE)
END_PATTERN = re.compile(r"^<!--\s*csa-kernel:end\s*-->$", re.MULTILINE)
AUTHORING_RULES_PATTERN = re.compile(
    r"^(## Authoring Rules\b[\s\S]*?)(?=^## |\Z)",
    re.MULTILINE,
)


def find_repo_root(csa_dir: Path, explicit_root: str | None) -> Path:
    if explicit_root is not None:
        return Path(explicit_root).resolve()

    for candidate in csa_dir.parents:
        if (candidate / ".git").exists():
            return candidate.resolve()

    raise SystemExit(
        "CSA sync error: could not locate consuming repository root above "
        f"{csa_dir}. Pass --repo-root <path> or invoke from a repository where "
        "clean-slate-architecture is pinned as a submodule."
    )


def read_version(csa_dir: Path) -> str:
    version_path = csa_dir / "VERSION"
    if not version_path.is_file():
        raise SystemExit(
            f"CSA sync error: upstream version file is missing at {version_path}."
        )
    raw = version_path.read_text(encoding="utf-8").strip()
    if not raw:
        raise SystemExit(f"CSA sync error: upstream version file {version_path} is empty.")
    return raw if raw.startswith("v") else f"v{raw}"


def extract_authoring_rules(upstream_text: str, rel_upstream: str) -> str:
    match = AUTHORING_RULES_PATTERN.search(upstream_text)
    if not match:
        raise SystemExit(
            f"CSA sync error: could not locate '## Authoring Rules' in {rel_upstream}."
        )
    return match.group(1).strip()


def build_synced_block(rel_csa: str, version_label: str, authoring_rules: str) -> str:
    rel_upstream = f"{rel_csa}/AGENTS.md"
    rel_script = f"{rel_csa}/scripts/sync-agents.py"
    notice = (
        f"<!-- Synced from {rel_upstream} (CSA {version_label}) — "
        f"do not edit manually; run `python3 {rel_script}`. -->"
    )
    return f"{START_MARKER}\n{notice}\n{authoring_rules}\n{END_MARKER}"


def build_starter_agents(rel_csa: str, synced_block: str) -> str:
    rel_spec = f"{rel_csa}/SPEC.md"
    rel_upstream = f"{rel_csa}/AGENTS.md"
    rel_script = f"{rel_csa}/scripts/sync-agents.py"
    return (
        "# Architecture: Clean-Slate Architecture\n\n"
        f"Standard: [`{rel_spec}`]({rel_spec}) "
        f"(pinned submodule; upstream kernel: [`{rel_upstream}`]({rel_upstream})).\n\n"
        "## Commands\n"
        f"- Populate CSA submodule (fresh clones/worktrees): `git submodule update --init {rel_csa}`\n"
        f"- Sync CSA authoring rules after bumping submodule: `python3 {rel_script}`\n"
        f"- Verify `AGENTS.md` and `CLAUDE.md` sync: `python3 {rel_script} --check`\n"
        "- Test one slice (sub-second): `<run-slice-tests> slices/<target>`\n"
        "- Test shell wiring & isolation proofs: `<run-app-tests> app`\n"
        "- Verify build & DAG boundaries: `<check-dag>`\n\n"
        f"{synced_block}\n\n"
        "## Repo-Specific Rules\n"
        "<!-- Tag each repo-specific rule with `[why: ...]` -->\n"
    )


def render_agents(current_text: str, synced_block: str, *, allow_append: bool = False) -> str:
    starts = list(START_PATTERN.finditer(current_text))
    ends = list(END_PATTERN.finditer(current_text))

    if len(starts) == 0 and len(ends) == 0 and allow_append:
        prefix = current_text.rstrip("\n")
        if prefix:
            return f"{prefix}\n\n{synced_block}\n"
        return f"{synced_block}\n"

    if len(starts) != 1 or len(ends) != 1:
        raise SystemExit(
            "CSA sync error: AGENTS.md must contain exactly one csa-kernel start "
            "marker and one end marker.\n"
            f"Expected:\n  {START_MARKER}\n  ...\n  {END_MARKER}"
        )

    start_match = starts[0]
    end_match = ends[0]
    if end_match.start() < start_match.end():
        raise SystemExit(
            "CSA sync error: AGENTS.md has inverted csa-kernel markers "
            "(end marker appears before start marker)."
        )

    return (
        current_text[: start_match.start()]
        + synced_block
        + current_text[end_match.end() :]
    )


def validate_claude_md(
    repo_root: Path, agents_path: Path, strict_symlink: bool
) -> str | None:
    claude_path = repo_root / "CLAUDE.md"
    if not os.path.lexists(claude_path):
        return None

    if os.path.islink(claude_path):
        if not claude_path.exists():
            return (
                "CSA sync error: CLAUDE.md is a broken symlink. "
                "Point it at AGENTS.md (`ln -sf AGENTS.md CLAUDE.md`)."
            )
        if os.path.realpath(claude_path) != os.path.realpath(agents_path):
            return (
                "CSA sync error: CLAUDE.md symlink must resolve to AGENTS.md "
                "(`ln -sf AGENTS.md CLAUDE.md`)."
            )
        return None

    if strict_symlink:
        return (
            "CSA sync error: CLAUDE.md must be a symlink to AGENTS.md "
            "(`ln -sf AGENTS.md CLAUDE.md`)."
        )

    if claude_path.is_file():
        body = claude_path.read_text(encoding="utf-8").strip()
        if body == "@AGENTS.md":
            return None

    return (
        "CSA sync error: CLAUDE.md must symlink to AGENTS.md "
        "(`ln -sf AGENTS.md CLAUDE.md`) or contain `@AGENTS.md` on non-symlink "
        "platforms so it cannot drift from AGENTS.md."
    )


def atomic_write(target_path: Path, content: str) -> None:
    existing_mode = (
        stat.S_IMODE(target_path.stat().st_mode) if target_path.exists() else 0o644
    )
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target_path.parent,
            prefix=f".{target_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as fh:
            tmp_path = Path(fh.name)
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        os.chmod(tmp_path, existing_mode)
        os.replace(tmp_path, target_path)
    except Exception:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="Verify AGENTS.md and CLAUDE.md match the pinned CSA submodule without writing files.",
    )
    mode.add_argument(
        "--init",
        action="store_true",
        help="Scaffold root AGENTS.md (or append markers to an existing one) and create CLAUDE.md -> AGENTS.md symlink if absent.",
    )
    parser.add_argument(
        "--repo-root",
        default=None,
        help="Explicit path to the consuming repository root (auto-detected by default).",
    )
    parser.add_argument(
        "--strict-claude-symlink",
        action="store_true",
        help="Require CLAUDE.md (when present) to be a symlink to AGENTS.md, disallowing `@AGENTS.md`.",
    )
    args = parser.parse_args(argv)

    csa_dir = Path(__file__).resolve().parent.parent
    repo_root = find_repo_root(csa_dir, args.repo_root)

    if repo_root == csa_dir:
        print(
            "CSA sync error: sync-agents.py targets a consuming repository, not the "
            "standalone clean-slate-architecture repository itself.",
            file=sys.stderr,
        )
        return 1

    try:
        rel_csa = csa_dir.relative_to(repo_root).as_posix()
    except ValueError:
        rel_csa = Path(os.path.relpath(csa_dir, repo_root)).as_posix()

    upstream_path = csa_dir / "AGENTS.md"
    rel_upstream = f"{rel_csa}/AGENTS.md"
    if not upstream_path.is_file():
        print(
            f"CSA sync error: {rel_upstream} is missing. "
            f"Run `git submodule update --init {rel_csa}` to populate the CSA submodule.",
            file=sys.stderr,
        )
        return 1

    version_label = read_version(csa_dir)
    upstream_text = upstream_path.read_text(encoding="utf-8")
    authoring_rules = extract_authoring_rules(upstream_text, rel_upstream)
    synced_block = build_synced_block(rel_csa, version_label, authoring_rules)

    agents_path = repo_root / "AGENTS.md"
    claude_path = repo_root / "CLAUDE.md"

    if args.init:
        if os.path.lexists(claude_path):
            if agents_path.is_file():
                claude_error = validate_claude_md(
                    repo_root, agents_path, args.strict_claude_symlink
                )
            else:
                claude_error = (
                    "CSA init error: CLAUDE.md already exists without AGENTS.md. "
                    "Move its instructions into AGENTS.md or remove it before running --init."
                )
            if claude_error is not None:
                print(claude_error, file=sys.stderr)
                return 1

        if not agents_path.is_file():
            expected_text = build_starter_agents(rel_csa, synced_block)
            atomic_write(agents_path, expected_text)
            print(f"Created AGENTS.md from {rel_upstream} (CSA {version_label}).")
        else:
            current_text = agents_path.read_text(encoding="utf-8")
            expected_text = render_agents(current_text, synced_block, allow_append=True)
            if current_text != expected_text:
                atomic_write(agents_path, expected_text)
                print(f"Updated AGENTS.md from {rel_upstream} (CSA {version_label}).")
            else:
                print(
                    f"AGENTS.md is already in sync with {rel_upstream} (CSA {version_label})."
                )

        if not os.path.lexists(claude_path):
            os.symlink("AGENTS.md", claude_path)
            print("Created symlink CLAUDE.md -> AGENTS.md.")
        return 0

    if not agents_path.is_file():
        print(
            f"CSA sync error: root AGENTS.md is missing at {agents_path}. "
            f"Run `python3 {rel_csa}/scripts/sync-agents.py --init` to scaffold it.",
            file=sys.stderr,
        )
        return 1

    current_text = agents_path.read_text(encoding="utf-8")
    expected_text = render_agents(current_text, synced_block)

    claude_error = validate_claude_md(repo_root, agents_path, args.strict_claude_symlink)
    if claude_error is not None:
        print(claude_error, file=sys.stderr)
        return 1

    if args.check:
        if current_text != expected_text:
            print(
                "CSA sync violation: AGENTS.md's synced CSA kernel block is out of date "
                f"with {rel_upstream} (CSA {version_label}).\n"
                f"Run `python3 {rel_csa}/scripts/sync-agents.py` after updating the submodule, "
                "and place repo-specific overrides under `## Repo-Specific Rules` instead of "
                "editing inside the csa-kernel markers.",
                file=sys.stderr,
            )
            return 1
        print(
            f"CSA AGENTS.md kernel sync OK (CSA {version_label}, matches {rel_upstream})."
        )
        return 0

    if current_text != expected_text:
        atomic_write(agents_path, expected_text)
        print(f"Updated AGENTS.md from {rel_upstream} (CSA {version_label}).")
    else:
        print(f"AGENTS.md is already in sync with {rel_upstream} (CSA {version_label}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
