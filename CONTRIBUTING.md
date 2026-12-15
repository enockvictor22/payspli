# Contributing to PaySplit

## Branches

One short-lived branch per use case, created from `main` (or stacked on a parent feature branch when it depends on unmerged work):

| Prefix | Use | Example |
|---|---|---|
| `feat/` | New functionality | `feat/auth-identity` |
| `fix/` | Bug fix | `fix/refresh-rotation` |
| `docs/` | Documentation only | `docs/spec-v1.1-alignment` |
| `test/` | Tests only | `test/execution-suite` |
| `chore/` | Tooling, CI, scaffolding | `chore/ci-and-docs` |
| `refactor/` | Behaviour-preserving restructuring | `refactor/ledger-service` |

Keep branches focused: a branch should be reviewable as one coherent story (a phase or feature slice), even if it contains several commits.

## Commits

Conventional Commits, imperative mood, subject ≤ 72 chars:

```
feat(auth): add rotating refresh-token sessions

Body explains *why* and any decision that isn't obvious from the diff.
Reference the spec section it implements (e.g. docs/PRD.md §7A).
```

Types: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`, `perf`, `style`. Scopes match the area (`auth`, `backend`, `frontend`, `ledger`, `execution`, `ops`, `records`, `infra`).

Rules of thumb:
- One logical change per commit; don't mix formatting/refactors with behaviour changes.
- Tests land with (or immediately after) the code they cover — `test(...)` commits are welcome for large suites.
- `main` must always be green: every commit on a branch should leave the app importable and its relevant tests passing.

## Workflow

1. Branch from `main`; implement in small, labelled commits (`feat` → routes → `test`).
2. Before pushing: `pytest` (backend) and `npm run build` (frontend) pass locally.
3. Schema changes update **all three** artefacts together: SQLAlchemy model, `database/schema.sql`, and a new Alembic migration (see `docs/Database-Design.md` §6 baseline procedure).
4. Open a PR; merge with `--no-ff` (merge commits preserve the branch story) after CI is green.
5. Delete the local branch after merge. Never commit secrets — `.env` is gitignored; only `.env.example` (placeholders) is tracked.

## Quality gates

- Backend: `pytest` green (money logic, auth, execution, ops suites).
- Frontend: production build succeeds; new screens include loading/empty/error/success states.
- Docs: behaviour changes update the owning spec in `docs/` in the same branch.
