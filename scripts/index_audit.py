import argparse
import fnmatch
import json
import re
from datetime import datetime
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_IGNORE = [
    ".git",
    ".vscode",
    "__pycache__",
    ".pytest_cache",
    "*.tmp",
    "*.bak",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit INDEX.md coverage and consistency."
    )
    parser.add_argument(
        "--root",
        default=str(ROOT_DIR),
        help="Root directory of Memory_Wiki",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        help="Ignore pattern (can be used multiple times)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Fail if a folder with subfolders lacks INDEX.md",
    )
    return parser.parse_args()


def resolve_index_path(folder: Path) -> Path:
    lower = folder / "index.md"
    upper = folder / "INDEX.md"
    if lower.exists():
        return lower
    return upper


def should_ignore(name: str, patterns: list[str]) -> bool:
    for pattern in patterns:
        if fnmatch.fnmatch(name, pattern):
            return True
    return False


def normalize_child_path(path_text: str) -> str:
    path_text = path_text.strip()
    if path_text.startswith("./"):
        path_text = path_text[2:]
    if path_text.endswith("/"):
        path_text = path_text[:-1]
    return path_text


def parse_index(index_path: Path) -> dict:
    content = index_path.read_text(encoding="utf-8")
    lines = content.splitlines()

    meta = {
        "name": None,
        "path": None,
        "description": None,
        "last_updated": None,
    }
    children = []
    parse_warnings = []

    name_re = re.compile(r"^- \*\*Name\*\*: `([^`]+)`")
    path_re = re.compile(r"^- \*\*Path\*\*: `([^`]+)`")
    desc_re = re.compile(r"^- \*\*Description\*\*: (.+)$")
    updated_re = re.compile(r"^- \*\*Last Updated\*\*: `([^`]+)`")
    child_re = re.compile(r"^-\s+([^\(]+)\(([^\)]+)\)\s*-\s*(.+)$")

    in_children = False
    for line in lines:
        name_match = name_re.match(line)
        if name_match:
            meta["name"] = name_match.group(1)
            continue

        path_match = path_re.match(line)
        if path_match:
            meta["path"] = path_match.group(1)
            continue

        desc_match = desc_re.match(line)
        if desc_match:
            meta["description"] = desc_match.group(1).strip()
            continue

        updated_match = updated_re.match(line)
        if updated_match:
            meta["last_updated"] = updated_match.group(1)
            continue

        if line.strip().startswith("## Children"):
            in_children = True
            continue
        if line.strip().startswith("## ") and in_children:
            in_children = False
            continue
        if not in_children:
            continue

        if line.strip().startswith("- (empty) -"):
            continue

        child_match = child_re.match(line)
        if not child_match:
            if line.strip().startswith("-"):
                parse_warnings.append(line.strip())
            continue

        name = child_match.group(1).strip().strip("`")
        path_text = child_match.group(2).strip().strip("`")
        desc = child_match.group(3).strip().strip("`")
        children.append(
            {
                "name": name,
                "path": path_text,
                "description": desc,
                "raw": line.strip(),
            }
        )

    return {
        "meta": meta,
        "children": children,
        "parse_warnings": parse_warnings,
    }


def get_expected_meta_path(root_dir: Path, index_dir: Path, base_path: str) -> str:
    rel_path = index_dir.relative_to(root_dir).as_posix()
    if rel_path:
        rel_path = f"{rel_path}/"
    return f"{base_path}{rel_path}"


def audit_folder(
    root_dir: Path,
    folder: Path,
    ignore_patterns: list[str],
    base_path: str,
    strict: bool,
) -> list[dict]:
    issues = []
    index_path = resolve_index_path(folder)

    children = [
        child
        for child in folder.iterdir()
        if not should_ignore(child.name, ignore_patterns)
    ]

    has_subdirs = any(child.is_dir() for child in children)
    if not index_path.exists():
        if strict and has_subdirs:
            issues.append(
                {
                    "type": "missing_index",
                    "path": str(folder),
                    "details": "Folder has subdirectories but no INDEX.md",
                }
            )
        return issues

    parsed = parse_index(index_path)
    meta = parsed["meta"]

    for key, label in (
        ("name", "Name"),
        ("path", "Path"),
        ("description", "Description"),
        ("last_updated", "Last Updated"),
    ):
        if not meta.get(key):
            issues.append(
                {
                    "type": "missing_meta",
                    "path": str(index_path),
                    "details": f"Missing {label} field",
                }
            )

    if meta.get("path"):
        expected_path = get_expected_meta_path(root_dir, folder, base_path)
        if meta["path"] != expected_path:
            issues.append(
                {
                    "type": "path_mismatch",
                    "path": str(index_path),
                    "details": f"Expected {expected_path}, got {meta['path']}",
                }
            )

    if parsed["parse_warnings"]:
        issues.append(
            {
                "type": "child_format",
                "path": str(index_path),
                "details": "Unparsed child entries",
                "items": parsed["parse_warnings"],
            }
        )

    listed_children = {}
    for entry in parsed["children"]:
        child_path = normalize_child_path(entry["path"])
        listed_children[child_path] = entry
        if "/" in child_path:
            issues.append(
                {
                    "type": "nested_child_path",
                    "path": str(index_path),
                    "details": f"Child path is nested: {entry['path']}",
                }
            )

        if not entry.get("description"):
            issues.append(
                {
                    "type": "missing_child_description",
                    "path": str(index_path),
                    "details": f"Missing description for {entry['raw']}",
                }
            )

    actual_children = [
        child
        for child in children
        if child.name.lower() not in {"index.md"} and not should_ignore(child.name, ignore_patterns)
    ]
    for child in actual_children:
        child_path = child.name
        child_key = normalize_child_path(
            f"{child_path}/" if child.is_dir() else child_path
        )
        if child_key not in listed_children:
            issues.append(
                {
                    "type": "missing_child_entry",
                    "path": str(index_path),
                    "details": f"Missing entry for {child.name}",
                }
            )

    for child_key, entry in listed_children.items():
        resolved = folder / entry["path"]
        if not resolved.exists():
            issues.append(
                {
                    "type": "stale_child_entry",
                    "path": str(index_path),
                    "details": f"Listed child not found: {entry['path']}",
                }
            )

    return issues


def main() -> None:
    args = parse_args()
    root_dir = Path(args.root).resolve()
    ignore_patterns = DEFAULT_IGNORE + args.ignore
    strict = args.strict

    root_index = root_dir / "INDEX.md"
    if not root_index.exists():
        print(f"Missing root INDEX.md at {root_index}")
        return

    root_meta = parse_index(root_index)["meta"]
    base_path = root_meta.get("path") or ""

    issues = []
    for folder in sorted(root_dir.rglob("*")):
        if not folder.is_dir():
            continue
        if should_ignore(folder.name, ignore_patterns):
            continue

        issues.extend(
            audit_folder(root_dir, folder, ignore_patterns, base_path, strict)
        )

    summary = {
        "root": str(root_dir),
        "generated_at": datetime.now().strftime("%Y-%m-%d"),
        "issue_count": len(issues),
        "issues": issues,
    }

    print("INDEX audit summary")
    print(f"Root: {summary['root']}")
    print(f"Issues: {summary['issue_count']}")
    print("--- JSON ---")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
