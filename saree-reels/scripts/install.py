#!/usr/bin/env python3
"""Copy this skill to where Claude Code, Codex and Antigravity look for skills. Run again after changing the skill."""
import shutil
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
H = Path.home()
TARGETS = {"Claude Code": H / ".claude/skills", "Codex + Antigravity": H / ".agents/skills", "Antigravity IDE": H / ".gemini/config/skills"}

for who, d in TARGETS.items():
    dst = d / SKILL.name
    if dst.resolve() == SKILL:
        print(f"{who}: already here"); continue
    if dst.exists():
        if not (dst / "SKILL.md").exists() or "name: saree-reels" not in (dst / "SKILL.md").read_text(encoding="utf-8"):
            print(f"{who}: SKIPPED, {dst} holds something else"); continue
        shutil.rmtree(dst)
    shutil.copytree(SKILL, dst, ignore=shutil.ignore_patterns("__pycache__"))
    print(f"{who}: {dst}")
