# BoTorch Knowledge Agent

This is a minimal command-line agent built with Hugging Face `smolagents`.
It reads the existing knowledge base under
`memory-wiki/botorch-tool`; it does not modify or index it.
The repository currently calls model and acquisition profiles `model.md`.

## Setup

Use the requested conda environment:

```powershell
conda activate bayesian_opt_39
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `MODEL_ID`, `API_BASE`, and `API_KEY` in `.env`. `BO_KNOWLEDGE_ROOT`
may be an absolute path or a path relative to the project directory.
The API configuration uses the OpenAI-compatible `OpenAIServerModel`
interface supported by the installed smolagents version.

## Run

```powershell
cd bo_knowledge_agent
python main.py
```

All code and the knowledge base live in this folder; path defaults are
resolved relative to `main.py`, so run it from here.

The agent can list the index, search relevant files, and read Markdown,
JSON, Python, and text files. File reads are restricted to
`BO_KNOWLEDGE_ROOT` and its descendants.

When project initialization is requested, the agent calls the single
`initialize_project` tool. The tool archives `.md`, `.txt`, and `.xlsx` inputs under
`workspace/project/<project_name>/data/`, generates the problem definition and
matching profile with the configured model, runs the existing candidate
matcher, and validates `candidate.json`. The workflow returns `completed`,
`needs_user_input`, or `failed`; it can resume an incomplete initialization
using `user_clarifications`.

Both `project_name` and `source_files` are optional. A missing name defaults to
`project_<date>`; missing, empty, or unusable `source_files` fall back to every
`.md`/`.txt`/`.xlsx` file under the workspace (excluding `workspace/project`).
The `list_workspace_files` tool reports the real file names to the agent so it
does not guess them.

## Prompt assets

Every prompt lives in `prompts/` and is loaded only through
`tools/prompt_loader.py`; no prompt text is inlined in code.

- `prompts/system_instructions.md` - system prompt of the knowledge Agent.
- `prompts/question_define.prompt.md` - task prompt for `question_define.md`
  (variables: `template`, `materials`, `context`).
- `prompts/profile.prompt.md` - task prompt for `profile.json`
  (variables: `template`, `question`, `context`).
- `prompts/formulation_template.md` - content template injected as `template`.
- `prompts/profile_template.json` - output schema and feature vocabulary.

Task prompts render through Jinja2 with `StrictUndefined`, so a missing variable
raises instead of rendering blank. Tool descriptions stay as `@tool` docstrings
in `tools/`, because smolagents injects them into the system prompt itself.
Prompt changes belong in `prompts/` and are covered by `tests/test_prompts.py`.

## Model and routing architecture

The application creates two independently configured model instances:

- The Reasoning Model serves the main conversational Agent.
- The Execution Model serves structured stages inside project initialization.

Both initially use `MODEL_ID`, `API_BASE`, and `API_KEY`, with a 300s request
timeout and no SDK-level retries. Reasoning is disabled by default
(`MODEL_REASONING_ENABLED=false`): on this endpoint thinking shares the output
budget with the answer and takes minutes, so it starved both tool calls and
generated documents. Output budgets default to `EXECUTION_MAX_OUTPUT_TOKENS`
and `REASONING_MAX_OUTPUT_TOKENS`, both `8192`.

The endpoint disables thinking through `extra_body`, declared as
`MODEL_REASONING_TOGGLE_PARAM=extra_body` with JSON values in
`MODEL_REASONING_ENABLED_VALUE` / `MODEL_REASONING_DISABLED_VALUE`. Provider
switches are only sent when declared; `reasoning_effort` is never sent because
this endpoint ignores it.

Explicit `/init` commands and recognizable requests to initialize a project are
routed directly to the Python workflow before the main Agent is invoked. Questions
about initialization, ambiguous "start a BO task" requests, and normal technical
questions continue to the main Reasoning Agent.
