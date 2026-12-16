"""Regression guard: the homelab-ops Copilot agent stays wired to real skills."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = ROOT / ".github/agents/homelab-ops.agent.md"
SKILL_DIRS = [ROOT / ".github/skills", ROOT / ".agents/skills"]
VALID_TOOLS = {"execute", "read", "edit", "search", "web", "todo", "agent"}


class HomelabOpsAgentTest(unittest.TestCase):
    def test_agent_file_exists_with_required_frontmatter(self):
        self.assertTrue(AGENT.exists(), f"{AGENT} must exist")
        text = AGENT.read_text()
        self.assertTrue(text.startswith("---"), "frontmatter must open the file")
        header = text.split("---", 2)[1]
        self.assertIn("name: homelab-ops", header)
        self.assertRegex(header, r"(?m)^description: >")
        tools = re.search(r"(?m)^tools: \[(.*)\]$", header)
        self.assertIsNotNone(tools, "tools list is required")
        listed = {t.strip().strip("'\"") for t in tools.group(1).split(",")}
        self.assertTrue(listed, "tools list must not be empty")
        self.assertTrue(listed <= VALID_TOOLS, f"unknown tools: {listed - VALID_TOOLS}")

    def test_referenced_skills_exist(self):
        body = AGENT.read_text().split("---", 2)[2]
        referenced = set(re.findall(r"`([a-z0-9-]+)`", body)) & {
            name for d in SKILL_DIRS if d.is_dir()
            for name in (p.name for p in d.iterdir() if p.is_dir())
        }
        # Every skill the agent names must resolve to a real SKILL.md.
        for name in referenced:
            with self.subTest(skill=name):
                paths = [d / name / "SKILL.md" for d in SKILL_DIRS]
                self.assertTrue(
                    any(p.exists() for p in paths),
                    f"agent references skill '{name}' but no SKILL.md exists",
                )

    def test_agent_mentions_key_operational_rules(self):
        body = AGENT.read_text()
        for rule in ("prune: true", "flux reconcile", "AI_CONTEXT.md", "SOPS"):
            with self.subTest(rule=rule):
                self.assertIn(rule, body)


if __name__ == "__main__":
    unittest.main()