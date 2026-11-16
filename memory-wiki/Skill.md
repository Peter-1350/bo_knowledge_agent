---
name: memory-wiki
description: Read, answer from, and maintain the Memory_Wiki knowledge base using its index files, schema, and BoTorch card conventions.
---

# Overview
Use this skill when working with `Memory_Wiki`: retrieving information, answering questions from the wiki, or maintaining its structure and content.

# When to Use
- Read or summarize wiki content.
- Select BoTorch surrogate models or acquisition functions from the wiki.
- Update indexes, schemas, or model cards.
- Reduce redundancy and keep wiki content consistent.

# Operating Rules
- Always read the nearest `index.md` before entering a folder.
- Prefer index files over ad hoc deep file browsing.
- Keep derived content traceable to source files or anchors.
- Avoid duplicating the same rule in multiple places.
- Update the relevant `index.md` whenever adding or modifying files.

# Project Rules //
- Treat each user-provided task as a new project instance under `project/<specific task>/`.
- Use the user-provided source file paths as the initialization input for the project.
- If no source path is provided in the first turn, ask for the required file paths before proceeding.
- If multiple source paths are provided, normalize them into one task-level input set before generating artifacts.
- Copy every source file into `project/<specific task>/data/`; do not keep path-only references as the primary source of truth.
- Keep all task-specific artifacts self-contained inside the task folder.
- Use the project-level `Agents.md` to govern task-specific conventions and follow-up maintenance.

# Workflow
1. Read the provided source materials and identify the target task.
2. Initialize `project/<specific task>/` from the task materials.
3. Structure the problem description into `question_define.md` using the relevant template.
4. Derive `profile.json` from `question_define.md`.
5. Run the matching script to generate `candidate.json` in the same task folder.
6. Perform any required checks for index consistency, path correctness, and template compliance.
7. Update the project-level `Agents.md` with any new conventions or rules derived from the task.

# Checklist
