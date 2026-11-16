import json
from pathlib import Path

import openpyxl

from tools.project_initialization import create_initialize_project_tool


VALID_PROFILE = {
    "profile_meta": {"schema_version": "1.0", "name": "demo", "role": "combined"},
    "surrogate": {"must": ["input_continuous"], "nice_to_have": []},
    "acquisition": {"must": ["supports_constraints"], "nice_to_have": []},
}


class FakeModel:
    def __init__(self, profile=VALID_PROFILE):
        self.profile = profile

    def generate(self, messages):
        prompt = messages[0]["content"]
        if "profile template" in prompt:
            return type("Response", (), {"content": json.dumps(self.profile)})()
        return type("Response", (), {"content": "# Problem Definition\n\nGenerated from sources."})()


def _sources(workspace: Path):
    markdown = workspace / "notes.md"
    markdown.write_text("# Notes\nMinimize the measured response.", encoding="utf-8")
    workbook = openpyxl.Workbook()
    workbook.active.title = "Data"
    workbook.active.append(["temperature", "response"])
    workbook.active.append([300, 1.2])
    workbook.save(workspace / "data.xlsx")
    return ["notes.md", "data.xlsx"]


def test_successful_initialization_and_candidate_validation(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    sources = _sources(workspace)
    tool = create_initialize_project_tool(FakeModel(), workspace)

    result = json.loads(tool("demo", sources))

    assert result["status"] == "completed"
    project = workspace / "project" / "demo"
    assert (project / "question_define.md").is_file()
    assert json.loads((project / "candidate.json").read_text(encoding="utf-8"))["surrogate"]
    assert (workspace / "notes.md").read_text(encoding="utf-8").startswith("# Notes")


def test_rejects_unsupported_missing_and_outside_sources(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "bad.txt").write_text("bad", encoding="utf-8")
    tool = create_initialize_project_tool(FakeModel(), workspace)

    unsupported = json.loads(tool("unsupported", ["bad.txt"]))
    missing = json.loads(tool("missing", ["missing.md"]))
    outside = tmp_path / "outside.md"
    outside.write_text("outside", encoding="utf-8")
    traversal = json.loads(tool("traversal", [str(outside)]))

    assert unsupported["status"] == "failed"
    assert missing["status"] == "failed"
    assert traversal["status"] == "failed"
    assert not (workspace / "project" / "unsupported").exists()


def test_existing_unrelated_project_is_not_overwritten(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _sources(workspace)
    project = workspace / "project" / "demo"
    project.mkdir(parents=True)
    marker = project / "keep.txt"
    marker.write_text("keep", encoding="utf-8")

    result = json.loads(
        create_initialize_project_tool(FakeModel(), workspace)("demo", ["notes.md"])
    )

    assert result["status"] == "failed"
    assert marker.read_text(encoding="utf-8") == "keep"


def test_missing_profile_information_can_resume(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    sources = _sources(workspace)
    model = FakeModel(profile={"profile_meta": {}})
    tool = create_initialize_project_tool(model, workspace)

    first = json.loads(tool("resume", sources))
    assert first["status"] == "needs_user_input"
    assert not (workspace / "project" / "resume" / "candidate.json").exists()

    model.profile = VALID_PROFILE
    second = json.loads(tool("resume", sources, user_clarifications="The objective is confirmed."))
    assert second["status"] == "completed"


def test_matching_failure_is_reported(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    sources = _sources(workspace)

    def failing_matcher(*args):
        raise RuntimeError("matcher failed")

    result = json.loads(
        create_initialize_project_tool(FakeModel(), workspace, matcher=failing_matcher)(
            "failure", sources
        )
    )

    assert result["status"] == "failed"
    assert result["failure_stage"] == "unexpected"
    assert "matcher failed" in result["error"]
