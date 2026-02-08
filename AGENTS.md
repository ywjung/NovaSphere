# Repository Guidelines

## Project Structure & Module Organization
This repository is currently a clean scaffold. Keep the root minimal and organize new code with a predictable layout:
- `src/`: application/source modules
- `tests/`: unit and integration tests mirroring `src/`
- `assets/`: static files (images, fixtures, sample data)
- `docs/`: design notes, architecture decisions, and runbooks

Example:
- `src/api/client.ts`
- `tests/api/client.test.ts`

## Build, Test, and Development Commands
No build tooling is committed yet. When introducing tooling, expose standard commands through a single entry point (prefer `Makefile` or package scripts) and document them here.

Recommended baseline commands:
- `make setup`: install dependencies and local prerequisites
- `make test`: run all tests
- `make lint`: run static checks and formatting validation
- `make dev`: start local development environment

If using Node.js, mirror these with `npm run dev`, `npm test`, and `npm run lint`.

## Coding Style & Naming Conventions
Use consistent style from day one:
- Indentation: 2 spaces for JS/TS/JSON/YAML, 4 spaces for Python
- Files: `kebab-case` for utilities, `PascalCase` for component/class files when framework-conventional
- Symbols: `camelCase` for variables/functions, `PascalCase` for types/classes, `UPPER_SNAKE_CASE` for constants

Adopt an auto-formatter and linter early (for example, Prettier + ESLint or Ruff + Black) and run them in CI.

## Testing Guidelines
Place tests under `tests/` and mirror source paths. Name tests by behavior:
- `tests/<module>/<feature>.test.<ext>`
- Example: `tests/auth/login.test.ts`

Include happy-path, edge-case, and failure-case coverage for each feature. Treat new features as incomplete without tests.

## Commit & Pull Request Guidelines
Use clear, scoped commits (Conventional Commits preferred):
- `feat: add login endpoint`
- `fix: handle null token refresh`
- `docs: add setup instructions`

PRs should include:
- concise summary of what changed and why
- linked issue/task (if available)
- test evidence (command + result)
- screenshots or sample payloads for UI/API behavior changes

## Security & Configuration Tips
Do not commit secrets. Keep local config in ignored files (for example `.env.local`) and provide a sanitized `.env.example` for required variables.
