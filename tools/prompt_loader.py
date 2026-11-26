"""Single entry point for every prompt file under prompts/."""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts"

SYSTEM_INSTRUCTIONS = "system_instructions.md"
QUESTION_DEFINE_PROMPT = "question_define.prompt.md"
PROFILE_PROMPT = "profile.prompt.md"
QUESTION_DEFINE_TEMPLATE = "formulation_template.md"
PROFILE_TEMPLATE = "profile_template.json"


def _environment(root: Path) -> Environment:
    # StrictUndefined makes a missing variable fail loudly instead of rendering blank.
    return Environment(
        loader=FileSystemLoader(root),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        autoescape=False,
    )


def render_prompt(name: str, root: str | Path | None = None, **variables: str) -> str:
    """Render one prompt template, raising on any unfilled placeholder."""
    return _environment(Path(root) if root else PROMPTS_DIR).get_template(name).render(**variables).strip()


def read_prompt(name: str, root: str | Path | None = None) -> str:
    """Read a prompt or content template that is used verbatim."""
    return ((Path(root) if root else PROMPTS_DIR) / name).read_text(encoding="utf-8")
