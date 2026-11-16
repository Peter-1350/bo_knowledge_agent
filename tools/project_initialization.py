"""Deterministic first-stage project initialization workflow."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from smolagents import tool

from scripts.match_candidates import match_candidates


SUPPORTED_SUFFIXES = {".md", ".xlsx"}
STATE_FILE = ".initialization_state.json"
MAX_EXTRACTED_CHARS = 100_000
INVALID_PROJECT_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


class InitializationError(Exception):
    """An expected validation or workflow error."""

    def __init__(self, stage: str, message: str, unresolved: list[str] | None = None):
        super().__init__(message)
        self.stage = stage
        self.unresolved = unresolved or []


def _json_result(
    status: str,
    project_name: str,
    project_path: Path | None = None,
    *,
    source_files: list[str] | None = None,
    generated_files: list[str] | None = None,
    unresolved: list[str] | None = None,
    error: str | None = None,
    stage: str | None = None,
) -> str:
    result: dict[str, Any] = {
        "status": status,
        "project_name": project_name,
        "project_path": str(project_path) if project_path else None,
        "source_files": source_files or [],
        "generated_files": generated_files or [],
    }
    if unresolved:
        result["unresolved"] = unresolved
    if error:
        result["error"] = error
    if stage:
        result["failure_stage"] = stage
    return json.dumps(result, ensure_ascii=False, indent=2)


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_text(path: Path, content: str, *, overwrite: bool = False) -> None:
    if path.exists() and not overwrite:
        raise InitializationError("writing", f"Refusing to overwrite existing file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        temporary.write_text(content, encoding="utf-8")
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _validate_project_name(project_name: str) -> None:
    if (
        not project_name
        or project_name in {".", ".."}
        or Path(project_name).name != project_name
        or INVALID_PROJECT_NAME.search(project_name)
        or project_name.endswith((" ", "."))
        or project_name.upper() in {"CON", "PRN", "AUX", "NUL"}
    ):
        raise InitializationError("validate_inputs", f"Invalid project name: {project_name!r}")


def _validate_inputs(
    project_name: str,
    source_files: list[str],
    workspace_root: Path,
) -> list[tuple[Path, Path]]:
    _validate_project_name(project_name)
    if not source_files:
        raise InitializationError("validate_inputs", "source_files must not be empty")

    workspace = workspace_root.resolve()
    project_root = (workspace / "project").resolve()
    validated: list[tuple[Path, Path]] = []
    seen_destinations: set[Path] = set()
    for source_name in source_files:
        source = Path(source_name).expanduser()
        if not source.is_absolute():
            source = workspace / source
        resolved = source.resolve(strict=False)
        try:
            relative = resolved.relative_to(workspace)
        except ValueError as exc:
            raise InitializationError(
                "validate_inputs", f"Source file is outside the workspace: {source_name}"
            ) from exc
        try:
            resolved.relative_to(project_root)
        except ValueError:
            pass
        else:
            raise InitializationError(
                "validate_inputs",
                "workspace/project cannot be used as a source-material directory",
            )
        if not resolved.is_file():
            raise InitializationError("validate_inputs", f"Source file does not exist: {source_name}")
        if resolved.suffix.lower() not in SUPPORTED_SUFFIXES:
            raise InitializationError(
                "validate_inputs",
                f"Unsupported source file type: {resolved.suffix or '<none>'}",
            )
        if resolved in (item[0] for item in validated):
            raise InitializationError("validate_inputs", f"Duplicate source file: {source_name}")
        destination = Path("data") / relative
        if destination in seen_destinations:
            raise InitializationError("validate_inputs", f"Source destination collision: {source_name}")
        seen_destinations.add(destination)
        validated.append((resolved, destination))
    return validated


def _read_materials(copied_files: list[Path], project_root: Path) -> str:
    sections: list[str] = []
    for path in copied_files:
        relative = path.relative_to(project_root / "data")
        if path.suffix.lower() == ".md":
            content = path.read_text(encoding="utf-8")
            if len(content) > MAX_EXTRACTED_CHARS:
                content = (
                    content[:MAX_EXTRACTED_CHARS]
                    + f"\n\n[truncated after {MAX_EXTRACTED_CHARS} characters]"
                )
            sections.append(f"## Source: {relative}\n\n{content}")
            continue

        try:
            import openpyxl
        except ImportError as exc:
            raise InitializationError(
                "read_source_materials", "openpyxl is required to read .xlsx source files"
            ) from exc
        workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            lines = [f"## Source: {relative}"]
            for sheet in workbook.worksheets:
                lines.append(f"\n### Sheet: {sheet.title}")
                for row in sheet.iter_rows(values_only=True):
                    values = ["" if value is None else str(value) for value in row]
                    if any(values):
                        lines.append(" | ".join(values))
            content = "\n".join(lines)
            if len(content) > MAX_EXTRACTED_CHARS:
                content = (
                    content[:MAX_EXTRACTED_CHARS]
                    + f"\n\n[truncated after {MAX_EXTRACTED_CHARS} characters]"
                )
            sections.append(content)
        finally:
            workbook.close()
    return "\n\n".join(sections)


def _model_text(model: Any, prompt: str) -> str:
    response = model.generate([{"role": "user", "content": prompt}])
    content = getattr(response, "content", response)
    if not isinstance(content, str) or not content.strip():
        raise InitializationError("llm_generation", "The configured model returned no text")
    return content.strip()


def _generate_question(model: Any, template: str, materials: str, context: str) -> str:
    return _model_text(
        model,
        "Generate only a project-specific Markdown problem definition using the supplied "
        "template. Use only supported facts; mark missing or ambiguous values explicitly and "
        "include source-file traceability. Do not invent objectives, bounds, units, constraints, "
        "or experimental conditions.\n\nTEMPLATE:\n"
        + template
        + "\n\nMATERIALS:\n"
        + materials
        + "\n\nUSER CONTEXT:\n"
        + (context or "[none]"),
    )


def _generate_profile(model: Any, question: str, template: str, context: str) -> dict[str, Any]:
    raw = _model_text(
        model,
        "Return only valid JSON matching this profile template. Do not use Markdown fences. "
        "Do not invent values; use empty arrays for unresolved feature lists and identify "
        "essential missing information in the JSON only when the template supports it.\n\n"
        f"TEMPLATE:\n{template}\n\nQUESTION DEFINITION:\n{question}\n\n"
        f"USER CONTEXT:\n{context or '[none]'}",
    )
    raw = raw.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        profile = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InitializationError("generate_profile", f"Model returned invalid JSON: {exc}") from exc
    if not isinstance(profile, dict):
        raise InitializationError("generate_profile", "Generated profile must be a JSON object")
    return profile


def _validate_profile(profile: dict[str, Any]) -> list[str]:
    unresolved: list[str] = []
    if not isinstance(profile.get("profile_meta"), dict):
        unresolved.append("profile_meta")
    for role in ("surrogate", "acquisition"):
        value = profile.get(role)
        if not isinstance(value, dict):
            unresolved.append(role)
            continue
        for field in ("must", "nice_to_have"):
            if not isinstance(value.get(field), list) or not all(
                isinstance(item, str) for item in value[field]
            ):
                unresolved.append(f"{role}.{field}")
    if unresolved:
        return unresolved
    return []


def _log(project_root: Path, message: str) -> None:
    log_path = project_root / "log" / "initialization.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(f"{datetime.now().isoformat(timespec='seconds')} {message}\n")


def _state(project_root: Path) -> dict[str, Any]:
    path = project_root / STATE_FILE
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise InitializationError("state", f"Invalid initialization state: {exc}") from exc
    if not isinstance(value, dict):
        raise InitializationError("state", "Initialization state must be a JSON object")
    return value


def _save_state(project_root: Path, value: dict[str, Any]) -> None:
    _write_text(
        project_root / STATE_FILE,
        json.dumps(value, ensure_ascii=False, indent=2),
        overwrite=True,
    )


def _copy_sources(
    project_root: Path,
    sources: list[tuple[Path, Path]],
    prior_state: dict[str, Any],
) -> list[Path]:
    copied: list[Path] = []
    prior_hashes = prior_state.get("source_hashes", {})
    for source, relative_destination in sources:
        destination = project_root / relative_destination
        if destination.exists():
            if prior_hashes.get(str(source)) == _hash_file(destination):
                copied.append(destination)
                continue
            raise InitializationError("copy_source_materials", f"Refusing to overwrite: {destination}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        copied.append(destination)
    return copied


def _validate_outputs(project_root: Path) -> list[str]:
    generated = ["question_define.md", "profile.json", "candidate.json"]
    for name in generated:
        path = project_root / name
        if not path.is_file() or not path.stat().st_size:
            raise InitializationError("validate_outputs", f"Missing or empty output: {name}")
    try:
        profile = json.loads((project_root / "profile.json").read_text(encoding="utf-8"))
        candidate = json.loads((project_root / "candidate.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InitializationError("validate_outputs", f"Invalid generated JSON: {exc}") from exc
    if not isinstance(profile, dict) or not isinstance(candidate, dict):
        raise InitializationError("validate_outputs", "Generated JSON roots must be objects")
    if not {"candidate_meta", "surrogate", "acquisition"} <= candidate.keys():
        raise InitializationError("validate_outputs", "candidate.json has an unexpected structure")
    return generated


def create_initialize_project_tool(
    model: Any,
    workspace_root: str | Path,
    *,
    template_root: str | Path | None = None,
    matcher: Callable[..., Path] = match_candidates,
) -> Any:
    """Create the single Agent-visible initialize_project Tool."""

    workspace = Path(workspace_root).expanduser().resolve()
    templates = Path(template_root).resolve() if template_root else Path(__file__).resolve().parents[1] / "template"
    app_root = Path(__file__).resolve().parents[1]
    surrogate_matrix = app_root / "memory-wiki" / "botorch-tool" / "surrogate-models" / "surrogate_model_matrix.json"
    acquisition_matrix = app_root / "memory-wiki" / "botorch-tool" / "acquisition-functions" / "acquisition_function_matrix.json"

    @tool
    def initialize_project(
        project_name: str,
        source_files: list[str],
        user_context: str = "",
        user_clarifications: str = "",
    ) -> str:
        """Initialize a Bayesian optimization project from Markdown and Excel source files.

        Args:
            project_name: Directory name under workspace/project.
            source_files: Workspace-relative or absolute paths to .md and .xlsx files.
            user_context: Optional context about the optimization task.
            user_clarifications: Information resolving an earlier needs_user_input result.
        """
        project_path = workspace / "project" / project_name
        try:
            sources = _validate_inputs(project_name, source_files, workspace)
            existing = project_path.exists()
            state = _state(project_path) if existing else {}
            if existing and not state:
                raise InitializationError(
                    "create_project", "Project directory exists and is not an initialization created by this tool"
                )
            project_path.mkdir(parents=True, exist_ok=True)
            for directory in ("data", "log"):
                (project_path / directory).mkdir(exist_ok=True)
            agents_path = project_path / "AGENTS.md"
            if not agents_path.exists():
                _write_text(
                    agents_path,
                    f"# {project_name}\n\n"
                    "This project supports Bayesian optimization of the task described in "
                    "`question_define.md`.\n\n"
                    "## Layout\n- `data/`: archived original source materials.\n"
                    "- `log/`: initialization and project logs.\n"
                    "- `question_define.md`: problem definition.\n"
                    "- `profile.json`: matching profile.\n"
                    "- `candidate.json`: matched BoTorch candidates.\n\n"
                    "Original source materials in `data/` must not be modified without "
                    "explicit authorization.\n",
                )
            copied = _copy_sources(project_path, sources, state)
            state.update(
                {
                    "project_name": project_name,
                    "source_files": [str(source) for source, _ in sources],
                    "source_hashes": {
                        str(source): _hash_file(destination)
                        for (source, _), destination in zip(sources, copied)
                    },
                }
            )
            _save_state(project_path, state)
            materials = _read_materials(copied, project_path)
            question = _generate_question(
                model,
                (templates / "formulation_template.md").read_text(encoding="utf-8"),
                materials,
                user_context + "\n" + user_clarifications,
            )
            question_path = project_path / "question_define.md"
            if state and question_path.exists() and state.get("question_hash") != _hash_file(question_path):
                raise InitializationError("generate_question_define", "question_define.md was modified manually")
            _write_text(question_path, question, overwrite=True)
            profile = _generate_profile(
                model,
                question,
                (templates / "profile_template.json").read_text(encoding="utf-8"),
                user_context + "\n" + user_clarifications,
            )
            unresolved = _validate_profile(profile)
            profile_path = project_path / "profile.json"
            if (
                state
                and profile_path.exists()
                and state.get("profile_hash")
                and state.get("profile_hash") != _hash_file(profile_path)
            ):
                raise InitializationError("generate_profile", "profile.json was modified manually")
            _write_text(
                profile_path,
                json.dumps(profile, ensure_ascii=False, indent=2) + "\n",
                overwrite=True,
            )
            state["question_hash"] = _hash_file(question_path)
            state["profile_hash"] = _hash_file(profile_path)
            _save_state(project_path, state)
            if unresolved:
                _log(project_path, f"needs_user_input: {', '.join(unresolved)}")
                return _json_result(
                    "needs_user_input",
                    project_name,
                    project_path,
                    source_files=[str(source) for source, _ in sources],
                    generated_files=["question_define.md", "profile.json"],
                    unresolved=unresolved,
                )
            candidate_path = matcher(
                project_path / "profile.json",
                project_path / "candidate.json",
                surrogate_matrix,
                acquisition_matrix,
            )
            if candidate_path != project_path / "candidate.json":
                raise InitializationError("candidate_matching", "Matcher wrote to an unexpected path")
            generated = _validate_outputs(project_path)
            _log(project_path, "completed")
            return _json_result(
                "completed",
                project_name,
                project_path,
                source_files=[str(source) for source, _ in sources],
                generated_files=generated,
            )
        except InitializationError as exc:
            if project_path.exists():
                _log(project_path, f"failed at {exc.stage}: {exc}")
            return _json_result(
                "failed",
                project_name,
                project_path if project_path.exists() else None,
                source_files=source_files,
                error=str(exc),
                stage=exc.stage,
            )
        except Exception as exc:
            if project_path.exists():
                _log(project_path, f"failed unexpectedly: {exc}")
            return _json_result(
                "failed",
                project_name,
                project_path if project_path.exists() else None,
                source_files=source_files,
                error=str(exc),
                stage="unexpected",
            )

    initialize_project.name = "initialize_project"
    return initialize_project
