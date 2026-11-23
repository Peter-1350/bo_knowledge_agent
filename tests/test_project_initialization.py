import json
from pathlib import Path

import openpyxl

from tools.project_initialization import create_initialize_project_tool, _validate_profile
from tools.model_adapter import (
    DiagnosedModel,
    ModelResponseError,
    ModelFactory,
    OpenAICompatibleAdapter,
    ProviderCapabilities,
    diagnose_response,
)
from tools.task_router import TaskRouter


VALID_PROFILE = {
    "profile_meta": {"schema_version": "2.0", "name": "demo"},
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


def test_shipped_profile_template_matches_validator():
    template_path = Path(__file__).resolve().parents[1] / "template" / "profile_template.json"
    template = json.loads(template_path.read_text(encoding="utf-8"))

    assert template["profile_meta"]["schema_version"] == "2.0"
    assert {"surrogate", "acquisition"} <= set(template)
    assert "must" not in template and "nice_to_have" not in template
    assert _validate_profile(
        {key: value for key, value in template.items() if not key.startswith("_")}
    ) == []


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


def test_unusable_sources_fall_back_to_workspace_scan(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "notes.md").write_text("# Notes\nMinimize.", encoding="utf-8")
    tool = create_initialize_project_tool(FakeModel(), workspace)

    missing = json.loads(tool("missing", ["missing.md"]))
    outside = tmp_path / "outside.md"
    outside.write_text("outside", encoding="utf-8")
    traversal = json.loads(tool("traversal", [str(outside)]))

    assert missing["status"] == "completed"
    assert missing["source_files"] == ["notes.md"]
    assert missing["note"]
    assert traversal["status"] == "completed"
    assert traversal["source_files"] == ["notes.md"]


def test_fails_when_no_usable_source_exists(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "bad.csv").write_text("bad", encoding="utf-8")
    tool = create_initialize_project_tool(FakeModel(), workspace)

    result = json.loads(tool("empty", ["missing.md"]))

    assert result["status"] == "failed"
    assert result["failure_stage"] == "validate_inputs"
    assert not (workspace / "project" / "empty").exists()


def test_empty_must_is_reported_instead_of_completing(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    sources = _sources(workspace)
    model = FakeModel(
        profile={
            "profile_meta": {"schema_version": "2.0"},
            "surrogate": {"must": [], "nice_to_have": []},
            "acquisition": {"must": [], "nice_to_have": ["supports_q_batch"]},
        }
    )

    result = json.loads(create_initialize_project_tool(model, workspace)("emptymust", sources))

    assert result["status"] == "needs_user_input"
    assert set(result["unresolved"]) == {"surrogate.must", "acquisition.must"}
    assert not (workspace / "project" / "emptymust" / "candidate.json").exists()


def test_profile_metadata_is_finalized_and_template_section_dropped(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    sources = _sources(workspace)
    model = FakeModel(
        profile={
            **VALID_PROFILE,
            "profile_meta": {
                "schema_version": "1.0",
                "name": "demo",
                "generated_from": "YYYY-MM-DD",
                "generated_at": "YYYY-MM-DD",
            },
            "_available_features": {"surrogate": ["input_continuous"]},
        }
    )

    result = json.loads(create_initialize_project_tool(model, workspace)("finalized", sources))

    assert result["status"] == "completed"
    written = json.loads(
        (workspace / "project" / "finalized" / "profile.json").read_text(encoding="utf-8")
    )
    assert "_available_features" not in written
    assert written["profile_meta"]["schema_version"] == "2.0"
    assert written["profile_meta"]["generated_at"] != "YYYY-MM-DD"
    assert written["profile_meta"]["generated_from"] == "question_define.md"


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


def test_defaults_use_date_name_and_all_workspace_files(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _sources(workspace)
    (workspace / "ignored.txt").write_text("ignored", encoding="utf-8")
    (workspace / "project" / "old").mkdir(parents=True)
    (workspace / "project" / "old" / "skip.md").write_text("# skip", encoding="utf-8")
    tool = create_initialize_project_tool(FakeModel(), workspace)

    result = json.loads(tool())

    assert result["status"] == "completed"
    assert result["project_name"].startswith("project_")
    assert sorted(Path(item).name for item in result["source_files"]) == [
        "data.xlsx",
        "ignored.txt",
        "notes.md",
    ]

    empty_list = json.loads(tool("from_empty_list", []))
    assert empty_list["status"] == "completed"
    assert len(empty_list["source_files"]) == 3


def test_explicit_source_files_override_the_workspace_default(tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    _sources(workspace)
    tool = create_initialize_project_tool(FakeModel(), workspace)

    result = json.loads(tool("named", ["notes.md"]))

    assert result["status"] == "completed"
    assert [Path(item).name for item in result["source_files"]] == ["notes.md"]
    assert not (workspace / "project" / "named" / "data" / "data.xlsx").exists()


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


def test_task_router_explicit_and_discussion_routes():
    calls = []

    def runner(project_name="", source_files=None, **kwargs):
        calls.append((project_name, source_files, kwargs))
        return json.dumps({"status": "completed"})

    router = TaskRouter(runner, Path("/tmp/workspace"))

    assert router.resolve("请初始化一个BO项目，项目名：quantum") is not None
    assert router.resolve("解释一下项目初始化的设计思路") is None
    assert router.resolve("我想开始一个新的 BO 任务") is None
    assert router.resolve("How to initialize a project") is None
    assert router.resolve("/init project_name=demo sources=data.xlsx") is not None
    assert router.handle("请初始化项目，数据文件：notes.md") is not None
    assert calls


def test_model_profiles_and_provider_parameter_translation(monkeypatch):
    capabilities = ProviderCapabilities(
        reasoning_toggle="enable_thinking",
        reasoning_toggle_enabled_value=True,
        reasoning_toggle_disabled_value=False,
        max_output_tokens_parameter="max_tokens",
    )
    adapter = OpenAICompatibleAdapter(capabilities)
    reasoning = adapter.translate(
        type("Profile", (), {"reasoning_enabled": True, "max_output_tokens": None})()
    )
    execution = adapter.translate(
        type("Profile", (), {"reasoning_enabled": False, "max_output_tokens": 2048})()
    )

    assert reasoning == {"enable_thinking": True}
    assert execution == {"enable_thinking": False, "max_tokens": 2048}
    assert "reasoning_effort" not in execution


def test_model_factory_creates_independent_reasoning_and_execution_models(monkeypatch):
    monkeypatch.delenv("MODEL_REASONING_TOGGLE_PARAM", raising=False)
    monkeypatch.delenv("MODEL_REASONING_ENABLED_VALUE", raising=False)
    monkeypatch.delenv("MODEL_REASONING_DISABLED_VALUE", raising=False)
    factory = ModelFactory()
    reasoning = factory.create(
        "reasoning",
        model_id="spark-x2.6",
        api_base="https://example.invalid/v1",
        api_key="test-key",
    )
    execution = factory.create(
        "execution",
        model_id="spark-x2.6",
        api_base="https://example.invalid/v1",
        api_key="test-key",
    )

    assert reasoning.role == "reasoning"
    assert execution.role == "execution"
    assert reasoning.model.model_id == execution.model.model_id
    assert reasoning.model.client_kwargs["base_url"] == execution.model.client_kwargs["base_url"]


def test_response_diagnostics_and_truncation_detection():
    class Choice:
        finish_reason = "length"
        message = type("Message", (), {"reasoning_content": "hidden reasoning"})()

    class Raw:
        choices = [Choice()]
        usage = type(
            "Usage",
            (),
            {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
        )()

    response = type(
        "Response",
        (),
        {"content": "partial", "tool_calls": None, "raw": Raw()},
    )()
    diagnostics = diagnose_response(response)

    assert diagnostics.finish_reason == "length"
    assert diagnostics.reasoning_content_length == len("hidden reasoning")
    assert diagnostics.content_present

    class EmptyUnderlying:
        def generate(self, *args, **kwargs):
            return type("Response", (), {"content": "", "tool_calls": None, "raw": Raw()})()

    diagnosed = DiagnosedModel(EmptyUnderlying(), "execution")
    try:
        diagnosed.generate([{"role": "user", "content": "test"}])
    except ModelResponseError as exc:
        assert exc.stage == "model_output"
    else:
        raise AssertionError("Expected ModelResponseError")
