from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class PromptContext:
    claude: str
    memory: str
    submitted_alphas: str
    operators: str


def load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def build_prompt_context(claude_path: Path, memory_path: Path, submitted_path: Path, operators_path: Path) -> PromptContext:
    return PromptContext(
        claude=load_text(claude_path),
        memory=load_text(memory_path),
        submitted_alphas=load_text(submitted_path),
        operators=load_text(operators_path),
    )


def extract_verified_operators(operators_markdown: str) -> set[str]:
    return set(re.findall(r"`([a-zA-Z_][a-zA-Z0-9_]*)\(", operators_markdown))
