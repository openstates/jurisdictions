---
id: feature-delivery-task
type: instruction
owner: maintainers
status: active
last_updated: 2026-03-07
tags: [workflow, execution]
---

# Feature Delivery Instruction

Use this instruction when implementing non-trivial repository changes.

> **Note:** For work on the Census GUS pipeline rework (issue #131,
> branch `131-gus-pipeline-rework`), this instruction is superseded by
> `ai_tools/tasks/census-pipeline-rework.instruction.md`. Use that task
> instruction and the phased plan at
> `ai_tools/planning/census-pipeline-rework-plan.md` instead.

## Workflow
1. Confirm or create the linked issue.
2. Write a design doc in `ai_tools/planning/`.
3. Write an implementation plan in `ai_tools/planning/`.
4. Implement in small, testable tasks.
5. Run targeted tests and lint checks.
6. Document outcomes and follow-ups.

## Required Checks
- Use model contracts from `civic_schemas` (`schemas/src/civic_schemas/`) and the strict pipeline subclasses in `src/models/` as stable interfaces.
- Validate output shape and path conventions for YAML artifacts.
- Ensure test file paths mirror source module paths.
