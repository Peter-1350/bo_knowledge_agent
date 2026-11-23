"""Deterministic routing for explicitly recognizable application workflows."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable


@dataclass(frozen=True)
class RoutedTask:
    name: str
    project_name: str = ""
    source_files: tuple[str, ...] = ()


class TaskRouter:
    def __init__(
        self,
        initialization_runner: Callable[..., str],
        workspace_root: str | Path,
    ):
        self.initialization_runner = initialization_runner
        self.workspace_root = Path(workspace_root).resolve()
        self.pending_project: dict[str, Any] | None = None

    def resolve(self, user_input: str) -> RoutedTask | None:
        text = user_input.strip()
        if not text:
            return None

        if re.match(r"(?i)^/init(?:\b|\s)", text):
            project_name, source_files = self._extract_arguments(text)
            return RoutedTask("project_initialization", project_name, source_files)

        discussion_markers = (
            r"解释",
            r"介绍",
            r"设计思路",
            r"原理",
            r"区别",
            r"如何设计",
            r"how (?:to|does|should)",
            r"explain",
            r"discuss",
        )
        if re.search("|".join(discussion_markers), text, re.IGNORECASE):
            return None

        explicit_markers = (
            r"(?:请|帮我|现在)?(?:初始化|创建|新建|建立|搭建)(?:一个|这个)?(?:BO|贝叶斯优化)?项目",
            r"(?:请|帮我)?(?:init(?:ialize)?|create|set up|start)\s+(?:a\s+)?(?:new\s+)?(?:BO|Bayesian Optimization)?\s*project",
        )
        if not re.search("|".join(explicit_markers), text, re.IGNORECASE):
            return None
        project_name, source_files = self._extract_arguments(text)
        return RoutedTask("project_initialization", project_name, source_files)

    def _extract_arguments(self, text: str) -> tuple[str, tuple[str, ...]]:
        project_name = ""
        name_match = re.search(
            r"(?:project_name|项目名|项目名称)\s*[=:：]\s*[`'\"]([^`'\"\n]+)[`'\"]?",
            text,
            re.IGNORECASE,
        )
        if name_match:
            project_name = name_match.group(1).strip()

        source_files: list[str] = []
        source_match = re.search(
            r"(?:source_files|sources|源文件|数据文件)\s*[=:：]\s*(.+)$",
            text,
            re.IGNORECASE,
        )
        if source_match:
            for candidate in re.findall(r"[`'\"]([^`'\"]+\.(?:md|txt|xlsx))[`'\"]", source_match.group(1), re.IGNORECASE):
                source_files.append(candidate)
            if not source_files:
                source_files = re.findall(
                    r"[\w./\\\-（）()]+?\.(?:md|txt|xlsx)",
                    source_match.group(1),
                    re.IGNORECASE,
                )
        else:
            source_files = re.findall(
                r"[\w./\\\-（）()]+?\.(?:md|txt|xlsx)",
                text,
                re.IGNORECASE,
            )
        return project_name, tuple(dict.fromkeys(source_files))

    def handle(self, user_input: str) -> str | None:
        text = user_input.strip()
        if self.pending_project and re.search(
            r"(?:澄清|补充|确认|继续|resume|continue|clarif)",
            text,
            re.IGNORECASE,
        ):
            project_name = self.pending_project["project_name"]
            source_files = self.pending_project["source_files"]
            result = self.initialization_runner(
                project_name,
                list(source_files),
                user_clarifications=text,
            )
            if '"status": "needs_user_input"' not in result:
                self.pending_project = None
            return result

        route = self.resolve(text)
        if route is None:
            return None
        result = self.initialization_runner(
            route.project_name,
            list(route.source_files),
            user_context=text,
        )
        try:
            import json
            parsed = json.loads(result)
            if parsed.get("status") == "needs_user_input":
                self.pending_project = {
                    "project_name": parsed["project_name"],
                    "source_files": parsed["source_files"],
                }
        except (json.JSONDecodeError, KeyError, TypeError):
            pass
        return result
