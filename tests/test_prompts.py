import json
from pathlib import Path

import pytest
from jinja2.exceptions import UndefinedError

from tools.prompt_loader import (
    PROFILE_PROMPT,
    PROFILE_TEMPLATE,
    QUESTION_DEFINE_PROMPT,
    QUESTION_DEFINE_TEMPLATE,
    SYSTEM_INSTRUCTIONS,
    read_prompt,
    render_prompt,
)


def test_system_instructions_are_loaded_from_prompts():
    text = read_prompt(SYSTEM_INSTRUCTIONS)

    assert "Bayesian Optimization and BoTorch" in text
    assert "{{" not in text


def test_question_define_prompt_embeds_every_variable():
    rendered = render_prompt(
        QUESTION_DEFINE_PROMPT,
        template="<FORMULATION>",
        materials="<MATERIALS>",
        context="<CONTEXT>",
    )

    assert "<FORMULATION>" in rendered
    assert "<MATERIALS>" in rendered
    assert "<CONTEXT>" in rendered
    assert "{{" not in rendered


def test_profile_prompt_keeps_schema_2_0_rules():
    rendered = render_prompt(
        PROFILE_PROMPT,
        template="<TEMPLATE>",
        question="<QUESTION>",
        context="[none]",
    )

    assert "never flatten them" in rendered
    assert "at least one `must`" in rendered
    assert "<TEMPLATE>" in rendered
    assert "{{" not in rendered


def test_missing_variable_fails_loudly():
    with pytest.raises(UndefinedError):
        render_prompt(QUESTION_DEFINE_PROMPT, template="x", materials="y")


def test_content_templates_are_plain_text():
    formulation = read_prompt(QUESTION_DEFINE_TEMPLATE)
    profile = json.loads(read_prompt(PROFILE_TEMPLATE))

    assert "Procedure Template" in formulation
    assert "{{" not in formulation
    assert {"surrogate", "acquisition"} <= set(profile)
    assert "_available_features" in profile
