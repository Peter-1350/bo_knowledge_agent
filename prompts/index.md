# prompts index

## Current folder
- **Name**: `prompts`
- **Path**: `prompts/`
- **Description**: Single home for every prompt asset: system instructions, task prompts, output templates and output schemas. Loaded only through `tools/prompt_loader.py`.
- **Last Updated**: `2026-11-26`

## Prompt assets
- system_instructions.md(./system_instructions.md) - System prompt for the knowledge-base Agent. Loaded verbatim by `main.py`.
- question_define.prompt.md(./question_define.prompt.md) - Task prompt for generating `question_define.md`. Jinja2 variables: `template`, `materials`, `context`.
- profile.prompt.md(./profile.prompt.md) - Task prompt for generating `profile.json`. Jinja2 variables: `template`, `question`, `context`.
- formulation_template.md(./formulation_template.md) - Content template (output shape) for `question_define.md`; injected as the `template` variable.
- profile_template.json(./profile_template.json) - Output schema and feature vocabulary, schema 2.0: separate `surrogate` and `acquisition` objects that each hold `must` and `nice_to_have` arrays.

## Rules
- Tool descriptions stay as docstrings in `tools/`; they are injected into the system prompt by smolagents.
- Prompts render with Jinja2 `StrictUndefined`, so a missing variable fails loudly instead of rendering blank.
- Change prompts here, never inline in code, and cover the change with a render test in `tests/test_prompts.py`.
