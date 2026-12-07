# Contributing

## Task workflow

1. Read `AGENTS.md` and the relevant `PRD.md` sections.
2. Work on one unchecked task from `TASKS.md` at a time.
3. Keep changes within the role and file boundaries in `AGENTS.md`.
4. Use a Conventional Commit message: `<type>: <short imperative summary>` (for example, `feat: add patient search`).
5. Run `.\scripts\check.ps1` from the repository root after the relevant project components are installed.

## Pre-commit hooks

Install [pre-commit](https://pre-commit.com/) and run `pre-commit install` to enable the whitespace, YAML, Ruff, ESLint, and Prettier hooks. Install the matching project tool dependencies before committing files for each language. `scripts/check.ps1` runs the broader component checks once those components have their manifests and dependencies.

Do not commit environment files, secrets, patient data, uploads, or model binaries. Use synthetic or public-dataset samples for development and tests.

