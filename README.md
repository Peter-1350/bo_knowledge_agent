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
`initialize_project` tool. The tool archives `.md` and `.xlsx` inputs under
`workspace/project/<project_name>/data/`, generates the problem definition and
matching profile with the configured model, runs the existing candidate
matcher, and validates `candidate.json`. The workflow returns `completed`,
`needs_user_input`, or `failed`; it can resume an incomplete initialization
using `user_clarifications`.
