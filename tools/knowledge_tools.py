"""Small, filesystem-scoped tools for the BoTorch knowledge base."""

from __future__ import annotations

import re
from pathlib import Path

from smolagents import tool


ALLOWED_SUFFIXES = {".md", ".json", ".py", ".txt"}
DEFAULT_KNOWLEDGE_ROOT = (
    Path(__file__).resolve().parents[1]
    / "memory-wiki"
    / "botorch-tool"
)


class KnowledgeBase:
    def __init__(self, root: str | Path):
        self.root = Path(root).expanduser().resolve()
        if not self.root.is_dir():
            raise ValueError(f"Knowledge root does not exist or is not a directory: {self.root}")

    def safe_path(self, requested_path: str) -> Path:
        candidate = Path(requested_path)
        if not candidate.is_absolute():
            candidate = self.root / candidate
        resolved = candidate.resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise ValueError("Path is outside the configured knowledge root.") from exc
        if resolved.suffix.lower() not in ALLOWED_SUFFIXES:
            raise ValueError(
                f"Unsupported file type {resolved.suffix or '<none>'}; "
                f"allowed types are {', '.join(sorted(ALLOWED_SUFFIXES))}."
            )
        return resolved

    def read(self, requested_path: str, max_chars: int = 12000) -> str:
        path = self.safe_path(requested_path)
        if not path.is_file():
            return f"File not found: {requested_path}"
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return f"Cannot decode file as UTF-8: {requested_path}"
        if len(text) > max_chars:
            text = text[:max_chars] + f"\n\n[truncated at {max_chars} characters]"
        return f"FILE: {path.relative_to(self.root)}\n\n{text}"

    def index(self) -> str:
        return self.read("index.md")

    def search(self, query: str, max_results: int = 8) -> str:
        terms = [term.lower() for term in re.findall(r"\w+", query, flags=re.UNICODE)]
        if not terms:
            return "Please provide a non-empty search query."

        index_text = self.index()
        candidates = [self.root / "index.md"]
        for line in index_text.splitlines():
            match = re.search(r"\(([^)]+\.(?:md|json|py|txt))\)", line)
            if match:
                candidates.append((self.root / match.group(1)).resolve())
        candidates.extend(
            path
            for path in self.root.rglob("*")
            if path.is_file() and path.suffix.lower() in ALLOWED_SUFFIXES
        )

        unique_candidates = []
        seen: set[Path] = set()
        for path in candidates:
            try:
                safe = self.safe_path(str(path))
            except ValueError:
                continue
            if safe not in seen and safe.is_file():
                seen.add(safe)
                unique_candidates.append(safe)

        matches: list[tuple[int, Path, str]] = []
        for path in unique_candidates:
            text = path.read_text(encoding="utf-8", errors="replace")
            haystack = f"{path.stem} {path.parent.name} {text}".lower()
            score = sum(haystack.count(term) for term in terms)
            if score:
                snippets = [
                    line.strip()
                    for line in text.splitlines()
                    if any(term in line.lower() for term in terms)
                ][:3]
                matches.append((score, path, " ".join(snippets)))

        matches.sort(key=lambda item: (-item[0], str(item[1])))
        if not matches:
            return f"No knowledge files matched: {query}"
        result = [f"Search results for: {query}"]
        for score, path, snippet in matches[:max_results]:
            result.append(
                f"- {path.relative_to(self.root)} (score={score}): {snippet or '[path match]'}"
            )
        return "\n".join(result)


_knowledge_base: KnowledgeBase | None = None


def configure_knowledge_root(root: str | Path) -> None:
    global _knowledge_base
    _knowledge_base = KnowledgeBase(root)


def _get_knowledge_base() -> KnowledgeBase:
    if _knowledge_base is None:
        configure_knowledge_root(DEFAULT_KNOWLEDGE_ROOT)
    assert _knowledge_base is not None
    return _knowledge_base


@tool
def list_knowledge_index() -> str:
    """Read the BoTorch knowledge base index and return its navigation contents."""
    return _get_knowledge_base().index()


@tool
def search_knowledge(query: str) -> str:
    """Find relevant BoTorch profiles, metadata, rules, indexes, or examples by keywords.
search_kno
    Args:
        query: Keywords or a natural-language question to search for.
    """
    return _get_knowledge_base().search(query)


@tool
def read_knowledge_file(path: str) -> str:
    """Read one Markdown, JSON, Python, or text file within the configured knowledge root.

    Args:
        path: Relative knowledge-base path, such as surrogate-models/SingleTaskGP/model.md.
    """
    try:
        return _get_knowledge_base().read(path)
    except ValueError as exc:
        return f"Invalid knowledge file path: {exc}"
