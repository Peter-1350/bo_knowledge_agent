"""Command-line entry point for the minimal BoTorch Knowledge Agent."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from smolagents import ToolCallingAgent

from tools.knowledge_tools import (
    configure_knowledge_root,
    list_knowledge_index,
    read_knowledge_file,
    search_knowledge,
)
from tools.project_initialization import create_initialize_project_tool
from tools.model_adapter import ModelFactory
from tools.task_router import TaskRouter


INSTRUCTIONS = """You are a research assistant focused on Bayesian Optimization and BoTorch.
Answer algorithm questions primarily from the configured knowledge base.
Do not assume you know every model or acquisition function in the knowledge base.
For a specific model or acquisition function, search first and read its model.md.
When comparing models, read each relevant model.md whenever possible.
For model/acquisition combinations, inspect the relevant compatibility information and matrices.
If the knowledge base does not provide information, say so explicitly and do not invent it.
Always cite the relative knowledge-base file paths used in your answer.
Use tools only when needed; do not load the entire knowledge base into the prompt."""


def build_models():
    load_dotenv()
    model_id = os.getenv("MODEL_ID")
    if not model_id:
        raise RuntimeError("MODEL_ID is required. Copy .env.example to .env and configure it.")
    model_factory = ModelFactory()
    reasoning_model = model_factory.create(
        "reasoning",
        model_id=model_id,
        api_base=os.getenv("API_BASE") or None,
        api_key=os.getenv("API_KEY") or None,
    )
    execution_model = model_factory.create(
        "execution",
        model_id=model_id,
        api_base=os.getenv("API_BASE") or None,
        api_key=os.getenv("API_KEY") or None,
    )
    return reasoning_model, execution_model


def build_agent(
    reasoning_model=None,
    execution_model=None,
) -> ToolCallingAgent:
    load_dotenv()
    root = os.getenv("BO_KNOWLEDGE_ROOT")
    if root:
        configured_root = Path(root).expanduser()
        if not configured_root.is_absolute():
            configured_root = Path(__file__).resolve().parent / configured_root
        configure_knowledge_root(configured_root)
    else:
        configure_knowledge_root(
            Path(__file__).resolve().parent
            / "memory-wiki"
            / "botorch-tool"
        )

    if reasoning_model is None or execution_model is None:
        reasoning_model, execution_model = build_models()
    return ToolCallingAgent(
        tools=[list_knowledge_index, search_knowledge, read_knowledge_file],
        model=reasoning_model,
        instructions=INSTRUCTIONS,
        max_steps=12,
    )


def build_application():
    reasoning_model, execution_model = build_models()
    agent = build_agent(reasoning_model, execution_model)
    workspace = Path(__file__).resolve().parent.parent / "workspace"
    initialization_tool = create_initialize_project_tool(execution_model, workspace)
    router = TaskRouter(initialization_tool, workspace)
    return agent, router


def main() -> int:
    try:
        agent, router = build_application()
    except Exception as exc:
        print(f"Unable to start agent: {exc}", file=sys.stderr)
        return 1

    print("BO Knowledge Agent")
    print("Type 'exit' or 'quit' to leave.")
    while True:
        try:
            question = input("\nYou: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if question.lower() in {"exit", "quit"}:
            break
        if not question:
            continue
        try:
            routed_answer = router.handle(question)
            answer = routed_answer if routed_answer is not None else agent.run(question)
            print(f"\nAgent: {answer}")
        except Exception as exc:
            print(f"\nAgent error: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
