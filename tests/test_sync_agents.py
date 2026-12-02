#!/usr/bin/env python3
"""Unit tests for scripts/sync-agents.py."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

CSA_REPO = Path(__file__).resolve().parent.parent
SYNC_SCRIPT = CSA_REPO / "scripts" / "sync-agents.py"
UPSTREAM_AGENTS = CSA_REPO / "AGENTS.md"
UPSTREAM_VERSION = (CSA_REPO / "VERSION").read_text(encoding="utf-8").strip()


class SyncAgentsTest(unittest.TestCase):
    def make_consumer_repo(
        self,
        *,
        subpath: str = "docs/clean-slate-architecture",
        agents_text: str | None = None,
        claude_mode: str = "symlink",
        git_marker: str = "dir",
    ) -> tuple[Path, Path]:
        tmp = Path(tempfile.mkdtemp(prefix="csa-sync-test-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, ignore_errors=True))

        if git_marker == "dir":
            (tmp / ".git").mkdir()
        elif git_marker == "file":
            (tmp / ".git").write_text("gitdir: /tmp/fake-worktree\n", encoding="utf-8")

        sub_dir = tmp / subpath
        (sub_dir / "scripts").mkdir(parents=True)
        shutil.copy2(UPSTREAM_AGENTS, sub_dir / "AGENTS.md")
        shutil.copy2(CSA_REPO / "VERSION", sub_dir / "VERSION")
        shutil.copy2(SYNC_SCRIPT, sub_dir / "scripts" / "sync-agents.py")

        if agents_text is not None:
            (tmp / "AGENTS.md").write_text(agents_text, encoding="utf-8")

        if claude_mode == "symlink":
            os.symlink("AGENTS.md", tmp / "CLAUDE.md")
        elif claude_mode == "include":
            (tmp / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
        elif claude_mode == "see":
            (tmp / "CLAUDE.md").write_text("See AGENTS.md.\n", encoding="utf-8")
        elif claude_mode == "prose":
            (tmp / "CLAUDE.md").write_text("# Custom instructions\nDrift.\n", encoding="utf-8")
        elif claude_mode == "broken-symlink":
            os.symlink("MISSING.md", tmp / "CLAUDE.md")
        elif claude_mode == "none":
            pass
        else:
            raise ValueError(f"Unknown claude_mode: {claude_mode}")

        return tmp, sub_dir / "scripts" / "sync-agents.py"

    def run_sync(self, script: Path, *extra_args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(script), *extra_args],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_fresh_sync_and_check_pass_with_version_stamp(self) -> None:
        initial = (
            "# Architecture: Demo\n\n"
            "<!-- csa-kernel:start -->\n"
            "old placeholder\n"
            "<!-- csa-kernel:end -->\n\n"
            "## Repo-Specific Rules\n"
            "- Keep this rule. `[why: test]`\n"
        )
        repo, script = self.make_consumer_repo(agents_text=initial)

        check_before = self.run_sync(script, "--check")
        self.assertEqual(check_before.returncode, 1)
        self.assertIn("out of date", check_before.stderr)

        sync_res = self.run_sync(script)
        self.assertEqual(sync_res.returncode, 0, sync_res.stderr)
        self.assertIn(f"CSA v{UPSTREAM_VERSION}", sync_res.stdout)

        updated = (repo / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("<!-- csa-kernel:start -->\n", updated)
        self.assertIn(
            f"(CSA v{UPSTREAM_VERSION})",
            updated,
        )
        self.assertIn("## Authoring Rules\n", updated)
        self.assertIn("- Keep this rule. `[why: test]`\n", updated)

        check_after = self.run_sync(script, "--check")
        self.assertEqual(check_after.returncode, 0, check_after.stderr)
        self.assertIn("kernel sync OK", check_after.stdout)

        # Idempotent second run
        second_sync = self.run_sync(script)
        self.assertEqual(second_sync.returncode, 0, second_sync.stderr)
        self.assertIn("already in sync", second_sync.stdout)

    def test_legacy_v1_marker_fails_check_and_upgrades_on_sync(self) -> None:
        legacy = (
            "# Architecture: Legacy\n\n"
            "<!-- csa-kernel:start (synced from docs/clean-slate-architecture/AGENTS.md; "
            "run `make sync-agents` — do not edit) -->\n"
            "stale\n"
            "<!-- csa-kernel:end -->\n"
        )
        repo, script = self.make_consumer_repo(agents_text=legacy)

        self.assertEqual(self.run_sync(script, "--check").returncode, 1)

        res = self.run_sync(script)
        self.assertEqual(res.returncode, 0, res.stderr)
        text = (repo / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("<!-- csa-kernel:start -->\n", text)
        self.assertNotIn("make sync-agents", text)
        self.assertEqual(self.run_sync(script, "--check").returncode, 0)

    def test_custom_submodule_path_and_git_worktree_file(self) -> None:
        initial = (
            "# Architecture: Custom Path\n\n"
            "<!-- csa-kernel:start -->\n"
            "<!-- csa-kernel:end -->\n"
        )
        repo, script = self.make_consumer_repo(
            subpath="documents/clean-slate-architecture",
            agents_text=initial,
            git_marker="file",
        )

        res = self.run_sync(script)
        self.assertEqual(res.returncode, 0, res.stderr)
        text = (repo / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("documents/clean-slate-architecture/AGENTS.md", text)
        self.assertIn("python3 documents/clean-slate-architecture/scripts/sync-agents.py", text)
        self.assertEqual(self.run_sync(script, "--check").returncode, 0)

    def test_claude_md_validation_modes(self) -> None:
        template = "<!-- csa-kernel:start -->\n<!-- csa-kernel:end -->\n"

        # @AGENTS.md allowed by default, rejected under --strict-claude-symlink
        _, script_inc = self.make_consumer_repo(agents_text=template, claude_mode="include")
        self.assertEqual(self.run_sync(script_inc).returncode, 0)
        strict_res = self.run_sync(script_inc, "--check", "--strict-claude-symlink")
        self.assertEqual(strict_res.returncode, 1)
        self.assertIn("symlink", strict_res.stderr)

        # See AGENTS.md. rejected
        _, script_see = self.make_consumer_repo(agents_text=template, claude_mode="see")
        res_see = self.run_sync(script_see, "--check")
        self.assertEqual(res_see.returncode, 1)
        self.assertIn("CLAUDE.md", res_see.stderr)

        # Prose drift rejected
        _, script_prose = self.make_consumer_repo(agents_text=template, claude_mode="prose")
        self.assertEqual(self.run_sync(script_prose, "--check").returncode, 1)

        # Broken symlink rejected
        _, script_broken = self.make_consumer_repo(
            agents_text=template, claude_mode="broken-symlink"
        )
        res_broken = self.run_sync(script_broken, "--check")
        self.assertEqual(res_broken.returncode, 1)
        self.assertIn("broken symlink", res_broken.stderr)

        # Absent CLAUDE.md allowed
        _, script_none = self.make_consumer_repo(agents_text=template, claude_mode="none")
        self.assertEqual(self.run_sync(script_none).returncode, 0)

    def test_missing_or_malformed_agents_errors_cleanly(self) -> None:
        # Missing AGENTS.md
        _, script_missing = self.make_consumer_repo(agents_text=None, claude_mode="none")
        res_missing = self.run_sync(script_missing)
        self.assertEqual(res_missing.returncode, 1)
        self.assertIn("AGENTS.md is missing", res_missing.stderr)

        # Missing markers
        _, script_no_markers = self.make_consumer_repo(agents_text="# No markers\n")
        res_no_markers = self.run_sync(script_no_markers)
        self.assertEqual(res_no_markers.returncode, 1)
        self.assertIn("exactly one csa-kernel start marker", res_no_markers.stderr)

        # Duplicate start markers
        dup = (
            "<!-- csa-kernel:start -->\n"
            "<!-- csa-kernel:start -->\n"
            "<!-- csa-kernel:end -->\n"
        )
        _, script_dup = self.make_consumer_repo(agents_text=dup)
        self.assertEqual(self.run_sync(script_dup).returncode, 1)

        # Inverted markers
        inv = "<!-- csa-kernel:end -->\n<!-- csa-kernel:start -->\n"
        _, script_inv = self.make_consumer_repo(agents_text=inv)
        res_inv = self.run_sync(script_inv)
        self.assertEqual(res_inv.returncode, 1)
        self.assertIn("inverted", res_inv.stderr)

    def test_refuses_standalone_csa_repo(self) -> None:
        res = self.run_sync(SYNC_SCRIPT, "--repo-root", str(CSA_REPO))
        self.assertEqual(res.returncode, 1)
        self.assertIn("standalone clean-slate-architecture", res.stderr)

    def test_init_scaffolds_fresh_repo_and_passes_strict_check(self) -> None:
        repo, script = self.make_consumer_repo(agents_text=None, claude_mode="none")

        res = self.run_sync(script, "--init")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue((repo / "AGENTS.md").is_file())
        self.assertTrue((repo / "CLAUDE.md").is_symlink())
        self.assertEqual(os.readlink(repo / "CLAUDE.md"), "AGENTS.md")

        agents = (repo / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("docs/clean-slate-architecture/SPEC.md", agents)
        self.assertIn(f"(CSA v{UPSTREAM_VERSION})", agents)
        self.assertIn("## Authoring Rules\n", agents)

        check = self.run_sync(script, "--check", "--strict-claude-symlink")
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_init_preserves_existing_agents_without_markers(self) -> None:
        existing = "# Existing Project Guide\n\n- Keep my existing notes.\n"
        repo, script = self.make_consumer_repo(agents_text=existing, claude_mode="none")

        res = self.run_sync(script, "--init")
        self.assertEqual(res.returncode, 0, res.stderr)

        agents = (repo / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("- Keep my existing notes.", agents)
        self.assertIn("<!-- csa-kernel:start -->", agents)
        self.assertTrue((repo / "CLAUDE.md").is_symlink())
        self.assertEqual(self.run_sync(script, "--check", "--strict-claude-symlink").returncode, 0)

    def test_init_refuses_to_overwrite_drifted_claude_md(self) -> None:
        repo, script = self.make_consumer_repo(agents_text=None, claude_mode="prose")

        res = self.run_sync(script, "--init")
        self.assertEqual(res.returncode, 1)
        self.assertIn("CLAUDE.md", res.stderr)
        self.assertFalse((repo / "AGENTS.md").exists())

    def test_init_and_check_are_mutually_exclusive(self) -> None:
        _, script = self.make_consumer_repo(agents_text=None, claude_mode="none")
        res = self.run_sync(script, "--init", "--check")
        self.assertNotEqual(res.returncode, 0)


if __name__ == "__main__":
    unittest.main()
