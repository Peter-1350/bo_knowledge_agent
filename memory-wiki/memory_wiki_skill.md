---
name: memory-wiki-maintainer
description: Instructions for retrieving, navigating, understanding, and maintaining the Memory_Wiki Bayesian Optimization memory wiki.
---

# Memory Wiki Maintainer Skill

## 1. Purpose

This skill defines how to interact with the memory wiki (Memory_Wiki).

It covers two responsibilities:

1. Memory Wiki Retrieval: Navigate and retrieve relevant information from the memory wiki.
2. Memory Wiki Maintenance: Add, modify, organize, and validate memory-wiki content while preserving consistency.

This skill applies only to the reusable memory wiki.

It does not define project initialization, project-specific file management, or Bayesian Optimization execution workflows.

## When to Use

Use this skill when:

- Answering questions about Bayesian Optimization or BoTorch that require retrieving information from the memory wiki.
- Navigating, summarizing, or explaining wiki content to the user.
- The user requests memory wiki maintenance: adding, modifying, organizing, validating, or deleting content.
- An authorized maintenance workflow requires wiki updates.

Do not use this skill for project initialization, project-specific file management, or Bayesian Optimization execution workflows; those belong to the Agent's application tools and their workflow skills.

## 2. Memory Wiki Structure

Memory_Wiki contains reusable knowledge about Bayesian Optimization and BoTorch.

Typical content includes:

- Surrogate Model Profiles.
- Acquisition Function Profiles.
- Component Metadata.
- Compatibility Rules.
- Algorithm Examples.
- Related technical documentation.

The memory wiki may contain nested directories. Each directory may provide its own `index.md` for navigation.

## 3. Retrieval Procedure

### 3.1 Start from the Index

Before entering a memory-wiki directory, read its nearest `index.md`.

Do not browse directories indiscriminately.

Use the index to identify:

- Relevant subdirectories.
- Relevant files.
- The purpose of each resource.
- Further navigation instructions.

### 3.2 Navigate Recursively

When relevant information is located in a subdirectory:

1. Read that subdirectory's `index.md`.
2. Identify the relevant files.
3. Read only the files needed to answer the current question.

Follow the index hierarchy until the required information is found.

### 3.3 Retrieve Relevant Content

Depending on the question, retrieve:

- `profile.md` for algorithm explanations and usage.
- `model.json` or other metadata files for machine-readable component properties.
- Compatibility documentation for model-acquisition compatibility.
- Python examples for implementation details.

Prefer original memory-wiki content over assumptions based on general LLM knowledge.

### 3.4 Answering Rules

- Distinguish documented facts from your own reasoning.
- Do not invent missing component properties.
- Do not infer compatibility without supporting rules or evidence.
- When comparing components, inspect the relevant profiles and metadata.
- Mention the source file paths for important claims.
- If the memory wiki does not contain sufficient information, explicitly state the limitation.

## 4. Memory Wiki Maintenance Procedure

Use this procedure only when the user requests memory-wiki maintenance or when an authorized maintenance workflow requires it.

### 4.1 Before Modifying Content

1. Read the nearest `index.md`.
2. Inspect the existing files and conventions.
3. Identify whether the requested content already exists.
4. Avoid creating duplicate or redundant information.
5. Preserve existing naming and formatting conventions.

### 4.2 Adding Knowledge

When adding a new knowledge item:

1. Use the existing naming conventions.
2. Follow the corresponding profile or metadata structure.
3. Keep the content traceable to its source.
4. Save the file in the appropriate directory.
5. Update the nearest relevant `index.md`.
6. Record meaningful changes in the relevant `log.md`.

Do not create new templates or schemas as part of ordinary content additions unless explicitly requested.

### 4.3 Modifying Knowledge

When modifying an existing item:

1. Read the complete relevant file.
2. Understand its relationships with other knowledge items.
3. Modify only the necessary content.
4. Check whether related indexes or references require updates.
5. Record the modification and its reason in the relevant `log.md`.

Do not silently overwrite existing knowledge.

### 4.4 Deleting Knowledge

Before deleting a file:

1. Check its references in the nearest `index.md`.
2. Check whether other knowledge items refer to it.
3. Remove or update broken references.
4. Update the relevant index and change log.

Avoid deleting original source material unless explicitly authorized.

## 5. Index Maintenance Rules

Every maintained `index.md` should:

- Describe the purpose of its directory.
- List relevant files and subdirectories.
- Explain the role of important resources.
- Provide correct relative paths.
- Avoid duplicating the full contents of indexed documents.

Whenever a file is added, renamed, moved, or deleted, inspect the corresponding index.

Update parent indexes when directory structure or navigation relationships change.

## 6. Change Log Rules

`log.md` records meaningful changes to the memory wiki.

A log entry should contain:

- Date.
- Files affected.
- Description of the change.
- Reason or source, when available.

Do not record ordinary read operations or routine queries.

Use the root-level log for significant global changes. Use subdirectory logs only when independent maintenance history is useful.

Avoid duplicating the same change across multiple logs.

## 7. Validation

After modifying the memory wiki:

1. Check relative paths in affected indexes.
2. Check references to renamed or deleted files.
3. Check metadata and profile consistency.
4. Run the available index-integrity checking tool when appropriate.
5. Report any unresolved issues.

Do not claim that validation succeeded unless the corresponding checks were actually executed.

## 8. Scope Boundaries

This skill does not:

- Initialize user projects.
- Move user-provided project materials.
- Generate project-specific `question_define.md`.
- Generate project-specific `profile.json`.
- Execute model-matching scripts.
- Manage optimization Trials or observations.
- Run Bayesian Optimization.

These operations belong to the Agent's application tools and their corresponding workflow skills.

---