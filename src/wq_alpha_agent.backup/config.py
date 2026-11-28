from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: Path) -> None:
    """Populate os.environ from a .env file.

    Hand-rolled so the agent needs no dependency beyond requests. Real environment
    variables always win, which keeps CI and one-off overrides predictable.
    """
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(slots=True)
class Settings:
    project_root: Path
    claude_path: Path
    memory_path: Path
    submitted_alphas_path: Path
    operators_path: Path
    log_dir: Path
    brain_email: str
    brain_password: str
    brain_platform_url: str
    brain_api_url: str
    brain_login_path: str
    brain_simulation_path: str
    brain_alpha_path: str
    brain_timeout_seconds: int
    brain_poll_seconds: int
    brain_submit_confirm_phrase: str
    llm_provider: str
    llm_model: str
    llm_api_base: str
    llm_api_key: str
    llm_site_url: str
    llm_site_name: str
    brain_mock_result_path: str

    @classmethod
    def load(cls, project_root: Path | None = None) -> "Settings":
        root = project_root or Path(__file__).resolve().parents[2]
        load_dotenv(root / ".env")
        return cls(
            project_root=root,
            claude_path=root / "CLAUDE.md",
            memory_path=root / "memory.md",
            submitted_alphas_path=root / "submitted-alphas.md",
            operators_path=root / "wq-brain-operators.md",
            log_dir=root / "run_logs",
            brain_email=os.getenv("WQ_BRAIN_EMAIL", ""),
            brain_password=os.getenv("WQ_BRAIN_PASSWORD", ""),
            brain_platform_url=os.getenv("WQ_BRAIN_PLATFORM_URL", "https://platform.worldquantbrain.com"),
            brain_api_url=os.getenv("WQ_BRAIN_API_URL", "https://api.worldquantbrain.com"),
            brain_login_path=os.getenv("WQ_BRAIN_LOGIN_PATH", "/authentication"),
            brain_simulation_path=os.getenv("WQ_BRAIN_SIMULATION_PATH", "/simulations"),
            brain_alpha_path=os.getenv("WQ_BRAIN_ALPHA_PATH", "/alphas"),
            brain_timeout_seconds=int(os.getenv("WQ_BRAIN_TIMEOUT_SECONDS", "60")),
            brain_poll_seconds=int(os.getenv("WQ_BRAIN_POLL_SECONDS", "10")),
            brain_submit_confirm_phrase=os.getenv("WQ_BRAIN_SUBMIT_CONFIRM_PHRASE", "SUBMIT"),
            llm_provider=os.getenv("WQ_LLM_PROVIDER", "openrouter"),
            llm_model=os.getenv("WQ_LLM_MODEL", "openai/gpt-oss-20b:free"),
            llm_api_base=os.getenv("WQ_LLM_API_BASE", "https://openrouter.ai/api/v1"),
            llm_api_key=os.getenv("WQ_LLM_API_KEY", ""),
            llm_site_url=os.getenv("WQ_LLM_SITE_URL", ""),
            llm_site_name=os.getenv("WQ_LLM_SITE_NAME", ""),
            brain_mock_result_path=os.getenv("WQ_BRAIN_MOCK_RESULT_PATH", ""),
        )

    def ensure_log_dir(self) -> None:
        self.log_dir.mkdir(parents=True, exist_ok=True)
