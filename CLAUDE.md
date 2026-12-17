# Code conventions for FastAPI services built with Claude

This is a **common, shared skeleton** — not one team's internal doc. Every new FastAPI service
across the organization is expected to start from this template, and it is realistic for
**10,000+ developers across many independent teams and projects** to each fork/copy it over time.
That changes how this file must be written and maintained:

- Every rule must be **self-contained**. Never assume the reader has seen, or has access to, any
  other specific service, repo, or internal system — write for a developer who has never seen any
  project built from this skeleton before. An example referencing a real internal service name is
  a bug in this doc, not a feature.
- Keep it short and concrete — a rule Claude (or a human reviewer) can actually check a diff
  against, not a style essay. If a rule needs three paragraphs to explain, it's probably two rules
  or a bad rule.
- Treat changes to **this file** with extra care: it is the one place where a small edit affects
  every project started after it ships. Prefer additive changes; if a rule must change in a
  breaking way (renaming a convention, flipping a default), call that out explicitly in the commit
  message so downstream forks can find it later, and note it at the top of the relevant section
  rather than silently rewriting it.
- Opinionated defaults here (FastAPI, Pydantic v2, Alembic, pytest+httpx) exist so thousands of
  services look and work alike — a developer moving between two unrelated projects built from this
  skeleton should recognize the shape immediately. A project that must deviate should say why in
  its own README, not by quietly drifting from these conventions.

## Project layout

Modular from the start — a **package per concern**, not a flat file per concern, even while a
concern is still small. A one-function `auth.py` today is how you end up with a 400-line
`auth.py` in six months because there was never a natural place to split it. Start with the
package; let it hold one file until it genuinely needs more.

```
app/
  __init__.py
  main.py              # FastAPI() instance, router registration, middleware registration — nothing else
  lifecycle/
    __init__.py
    lifespan.py        # the one startup/shutdown function (see Application lifecycle below)
  scheduler/           # only if the service has scheduled jobs (see Scheduled jobs below)
    __init__.py
    job.py             # ScheduledJob protocol
    scheduler.py       # JobScheduler
  core/
    __init__.py
    config.py          # every env var read, in one place (see Configuration below)
  auth/
    __init__.py
    api_key.py         # the APIKeyHeader dependency (see Auth below)
  middleware/
    __init__.py
    <name>.py          # one ASGI/HTTP middleware per file (request logging, error normalization, …)
  schemas/
    __init__.py
    <domain>.py        # Pydantic request/response/domain models, grouped by domain not dumped in one file
  db/
    __init__.py
    session.py         # SQLAlchemy engine/session setup
    models.py          # SQLAlchemy table definitions (see Database below)
  <feature>/            # one package per real unit of logic (e.g. prompts/, gemini_client/) —
    __init__.py         # never a god file; split wording/config from assembly logic from I/O
alembic/
  env.py, versions/
alembic.ini
requirements.txt     # pinned ranges with a comment explaining any non-obvious pin
pyproject.toml       # just [tool.pytest.ini_options] unless the project needs more
Dockerfile
.env.example
tests/
  conftest.py    # set required env vars BEFORE anything imports app.main (see Testing)
  test_*.py
```

A route handler in `main.py` should be a thin wrapper that calls a method on a service class
(see Classes & OOP) imported from the relevant package — never grow `main.py` into a dump of logic, config, or middleware
definitions. Within any package, split further by file the moment a second distinct thing shows
up (e.g. `auth/api_key.py` plus a later `auth/jwt.py`, not both crammed into `auth/api_key.py`).

## Classes & OOP

Additive rule: every unit of logic in a feature package is a **class**, not a bag of module-level
functions. Write the class first, from scratch, even when it has one method — same reasoning as
"package first" above. `main.py` route handlers call a method on an instance of that class
(`return service.create(body)`), where the instance comes from a `Depends(...)` provider.

- **One responsibility per class, named for its role**: `*Service` (business logic), `*Repository`
  (all DB access for one table/aggregate, in `app/db/`), `*Client` (outbound HTTP, e.g.
  `GeminiClient`), `*Builder` (pure prompt/payload assembly), `*Settings` (config, see below).
  A class that needs "and" in its description is two classes.
- **Dependencies come in through `__init__`**, never imported-and-called globally inside methods
  (`GeminiService(client: GeminiClient, builder: PromptBuilder)`). This is what lets tests swap a
  collaborator without monkeypatching. Wire concrete instances once, in a `Depends` provider
  (e.g. `app/<feature>/deps.py`), not inside the class.
- **Data is Pydantic models (`app/schemas/`) or SQLAlchemy models (`app/db/models.py`); behavior is
  services.** Don't put business logic on the schema classes, and don't pass raw `dict`s between
  layers — pass typed models.
- **Inherit only for a real, existing second implementation**; define the contract with
  `typing.Protocol` or `abc.ABC` only when two implementations exist today. No base class "for
  later" (see General style).
- **Exception (added): infrastructure that runs other packages' classes** (a scheduler, a queue
  consumer) types what it accepts with a `typing.Protocol` from the first implementation, in the
  infrastructure package, so it never imports a feature package. Protocol only: structural, no
  base class to inherit, no default methods. A feature class satisfies it by shape alone.
- **State lives on `self` and is set in `__init__`**; no mutable class attributes, no module-level
  singletons holding state. Stateless helpers inside a class are `@staticmethod`; truly generic
  pure helpers with no owning concept may stay as module functions in a `utils.py`.
- **Wording constants in `app/prompts/` stay plain string constants**, and `app/core/config.py`
  may keep its one-function-per-env-var shape (a `Settings` class wrapping them is fine, not
  required) — the class rule applies to logic, not to data and constants.
- Fully type-annotate public methods; keep classes small (a class past ~200 lines is split by
  responsibility, in its own file).

Example shape (self-contained, adapt names):

```python
# app/orders/service.py
class OrderService:
    def __init__(self, repo: OrderRepository, notifier: NotifierClient) -> None:
        self._repo = repo
        self._notifier = notifier

    def create(self, body: OrderCreate) -> OrderRead:
        order = self._repo.add(body)
        self._notifier.send(order.id)  # fail-soft: best-effort, see HTTP calls
        return OrderRead.model_validate(order)


# app/orders/deps.py
def get_order_service(session: Session = Depends(get_session)) -> OrderService:
    return OrderService(OrderRepository(session), NotifierClient())


# app/main.py
@router.post("/orders", response_model=OrderRead)
def create_order(body: OrderCreate, svc: OrderService = Depends(get_order_service)):
    return svc.create(body)
```

## Application lifecycle

All startup and shutdown work lives in one `lifespan` async context manager in
`app/lifecycle/lifespan.py`, passed as `FastAPI(lifespan=lifespan)`. Never `@app.on_event`
(deprecated) and never do work at module import time, except the fail-at-boot secret check in Auth.

- Before `yield`: create long-lived resources (one shared `httpx.AsyncClient`, DB engine, in-memory
  stores, observability, the scheduler) and wire them into the classes that use them.
- Resources request handlers need go on `app.state`; a `Depends` provider reads them from
  `request.app.state`. No module-level singletons.
- After `yield`, inside `finally`: stop in reverse order of start (scheduler, then clients, then
  observability), so shutdown runs even if a step in between fails.
- A per-request resource (DB session) is a `Depends` with `yield`, not lifespan state.

## Scheduled jobs

Periodic work runs in-process via `JobScheduler` (`app/scheduler/scheduler.py`, wrapping
APScheduler 3.x `AsyncIOScheduler`), started and stopped in the lifespan. Not `BackgroundTasks`
(it only runs after one response) and not a hand-written `while True` loop.

- Each job is a class in its feature package (e.g. `app/reports/job.py`, `ReportRefreshJob`) with
  `name`, `interval_seconds` and `async run()`, matching the `ScheduledJob` protocol in
  `app/scheduler/job.py`. Its collaborators come in through `__init__` like any other class.
- Register every job with `max_instances=1` and `coalesce=True`: a slow run is never overlapped by
  the next one, and missed runs collapse into one.
- A failed run is caught and logged by the scheduler, never allowed to stop it; inside `run()`,
  decide fail-hard vs fail-soft per item as in HTTP calls.
- Every instance with the scheduler on runs every job. Gate it with a `SCHEDULER_ENABLED` env var
  and enable it on exactly one instance; when that is not enough (failover, retries across
  restarts), move the job to a queue worker (Celery/arq) or an external cron calling a protected
  route.
- Report each run to OBS as a job of a worker named after the job, with a run id of
  `<job name>-<UTC timestamp>`, so a finished (frozen) job id is never reused.
- Tests call `job.run()` directly with outbound HTTP stubbed (`httpx.MockTransport`) and set
  `SCHEDULER_ENABLED=false` in `conftest.py`; never sleep waiting for the scheduler to fire.

## Auth

Every service is a private, same-host/trusted-network dependency (one app's backend calling
another over localhost or an internal network) — not a general-purpose auth system. Use a single
shared-secret header (`X-API-Key` via `fastapi.security.APIKeyHeader`), checked with
`secrets.compare_digest` (constant-time — a plain `!=` leaks timing information), defined in
`app/auth/api_key.py`.

- Read the expected key **at module import time**, not per-request, and **raise if unset** — a
  missing secret must fail the process at boot, never silently serve unauthenticated.
- `GET /health` is the one open, unauthenticated route — infra liveness probes shouldn't need a
  secret just to ask "is the process up."
- Every other route requires the header via a router-level `Depends(require_api_key)`, not a
  per-route decorator easy to forget on a new endpoint.
- If a second auth scheme is ever needed (e.g. a JWT path for a different caller), it gets its own
  file in `app/auth/` (`app/auth/jwt.py`) — never branches inside `api_key.py`.

## Middleware

`app/middleware/` holds cross-cutting ASGI/HTTP middleware — request/response logging, error
normalization into a consistent JSON error shape, request-ID propagation, etc. One file per
distinct middleware, registered explicitly in `main.py` (`app.add_middleware(...)`) rather than
auto-discovered — an explicit, visible list of what wraps every request. Don't add a middleware
for something a single route's own `Depends` can handle just as well (e.g. auth stays in
`app/auth/`, not middleware, since it's not cross-cutting to every route — `/health` skips it).

## Configuration

One `app/core/config.py`, one function per env var (not a module-level constant grabbed at import
time, unless `auth/api_key.py`'s "fail at boot" reasoning specifically applies). Every var gets:
- A sane, explicit default where one exists, or a loud `RuntimeError` where it doesn't.
- A line in `.env.example` with a one-sentence comment explaining *why* it exists or what happens
  if it's left at its default — not just the var name.
- A naming convention of `<SERVICE_NAME>_<THING>` for anything the *calling* service configures
  about reaching this one (base URL, API key, timeout) — e.g. a service named `billing` exposes
  itself to callers as `BILLING_SERVICE_BASE_URL`/`BILLING_SERVICE_API_KEY`/`BILLING_SERVICE_TIMEOUT_MS`
  — so a caller's own `.env.example` reads clearly next to its other sibling-service vars.

## Contracts with a sibling service in another language

When this service's request/response shape mirrors a type defined in another language (e.g. a
TypeScript zod schema in a Node monolith this service talks to), there is no shared-type system
across that boundary — hand-mirror the fields as Pydantic models, read from the actual source
schema, not from memory or a stale copy. Keep both sides independently defensive:
- This service's Pydantic models reject a malformed request at its own boundary.
- The **calling** side should still re-validate the response it gets back against its own schema,
  rather than trusting this service's output blindly — a contract drift should fail loudly at the
  caller, not propagate a malformed object downstream.
- Document in a comment exactly which upstream file/line the mirrored shape was copied from, so a
  future change to the source is traceable instead of silently drifting.

## Prompt-building services (LLM wording)

If this service's job is to build a prompt and call an LLM, split **wording** from **assembly**
from **transport**, in three separate packages (each following the "one file until it needs more"
rule from Project layout above):
- `app/prompts/` — plain string constants, the actual instruction text. Nothing else lives here.
  This is the one package a non-engineer or a prompt-focused reviewer should be able to read top
  to bottom and understand the model's full instructions.
- `app/prompt_builder/` — pure functions that assemble those constants plus request-specific data
  into the final prompt string. No I/O, no network calls, trivially unit-testable.
- `app/<provider>_client/` (e.g. `app/gemini_client/`) — the actual HTTP call to the LLM provider,
  response parsing, and any defensive clamping of the output (e.g. a provider's structured-output
  feature enforcing shape but not string-length caps).
A wording change should be a diff inside `app/prompts/` alone. If the project later needs multiple
prompt versions live at once, version by filename inside that package (`prompts/grounded_v2.py`)
once that need is real — don't build a version-switching abstraction speculatively before anything
needs to switch.

## HTTP calls to other services

Decide **fail-hard vs. fail-soft** deliberately per call, and say so in a comment:
- **Fail-hard** (raise/propagate) when the result is not optional — the caller's own job can't
  complete meaningfully without it. Don't swallow the error into a default value.
- **Fail-soft** (catch, log, return `None`/a fallback) only for a genuinely best-effort, secondary
  feature where degrading gracefully is the correct behavior, not a shortcut to avoid handling an
  error path.
Never mix the two in the same function without a comment explaining which call is which and why.

## Database

If this service shares a physical database with another service that already owns tables there
via a different migration tool (e.g. Prisma on a Node side), **never** let this service's Alembic
chain manage a table it doesn't own — two migration tools both believing they control one table's
DDL is a guaranteed eventual conflict. Default to:
- This service's own tables only, under their own Alembic chain, ideally in their own dedicated
  Postgres schema (not the other system's default schema) so ownership is visible just from the
  namespace.
- If this service genuinely must read or write a table owned elsewhere, do it via a plain
  SQLAlchemy Core `Table()` reflecting that exact DDL (case-sensitive identifiers included — check
  whether the owning ORM uses `@map`/snake_case or writes exact-case identifiers before assuming
  either), and never generate an Alembic migration against it.
- Don't apply a migration against a shared/production database as a side effect of scaffolding a
  new service — write and review the migration file first; running it against anything real is a
  separate, deliberate step.

## Testing

`tests/conftest.py` sets every required env var (`os.environ.setdefault(...)`, never overwrite a
real value a developer set) **before** any test module imports `app.main` — auth.py-style
import-time validation means import order matters; conftest.py is collected first by pytest, which
is what makes this safe. Use `httpx`'s test client against the real FastAPI app, not a hand-rolled
mock of it. Stub the outbound LLM/provider call at the HTTP layer (so the test exercises real
request/response parsing) rather than mocking your own wrapper function.

Default to the minimum test suite that actually proves the service works end to end — don't add a
parity test against another implementation, a full unit-test matrix, or multi-version regression
tests speculatively. Add those when a real need appears (e.g. porting logic from another language
and needing to prove behavioral equivalence before cutover).

## Observability

Additive rule. Every service reports to the OBS platform through `svn-obskit` (pinned in
`requirements.txt`; import name `svn_obskit`). Integration lives in `app/observability/`, split like
any feature package; `main.py` only registers it (lifespan plus `ObservabilityMiddleware`).

- **Fail-open**: a missing SDK, unset `OBSKIT_*` vars or an unreachable platform must never stop the
  service or fail a request. Config vars go through `app/core/config.py` and `.env.example`.
- **Stable identity**: `OBSKIT_INSTANCE_ID` is a fixed `<service>-<role>[-<n>]`, never a pid,
  hostname or random value; `OBSKIT_ENVIRONMENT` is set explicitly.
- **One channel per fact**: state goes to OBS scopes (job, workflow step), text to `logging`, numbers
  to metrics. Never put ids in metric labels, and never put secrets or PII in metadata or logs.
- Before instrumenting, use the `obs-integration` skill (`.claude/skills/obs-integration/`): classify
  what the code does (service, worker, job, workflow) and report each through its matching SDK call,
  instead of adding telemetry everywhere. `obs-service-profile` publishes the service's description.
  Both are copied from the `svn-obskit` 0.4.0 package; refresh them whenever the pin is bumped.

## Request & flow tracking

Additive rule. One request or business flow keeps one identity across every service it touches,
carried by the `svn-obskit` headers only: `x-correlation-id`, W3C `traceparent`, and
`x-obskit-workflow-id` / `x-obskit-workflow-name` / `x-obskit-workflow-run-id` / `x-obskit-step-id`.

- **Incoming**: `ObservabilityMiddleware` (see Observability) restores the caller's context from
  those headers, starts a new trace when there are none, and echoes `x-correlation-id` on the
  response. Never add a custom `X-Request-ID`/`X-Trace-Id` header or a hand-written
  request-ID middleware: a second id scheme splits one flow into two on the platform.
- **Outgoing to a sibling service** (another service built from this skeleton, or anything else
  reporting to the same OBS platform): use `svn_obskit.integrations.httpx.async_client()` (or
  `client()`) so the headers are added automatically. Never copy them by hand.
- **Outgoing to a third party** (LLM provider, public feed, payment gateway): a plain
  `httpx.AsyncClient`, with a one-line comment saying so. Internal trace and correlation ids must
  not leak outside the system.
- **Queues and background hand-offs**: contextvars do not cross threads, processes or queues. The
  producer puts `inject_headers(current_context())` into the message; the consumer restores it with
  `extract_context(...)` + `use_context(...)` before doing the work.
- **Workflow vs job**: an ordered multi-step process where "which step failed?" matters is a
  workflow (`WorkflowTracker`: `tracker.workflow` / `wf.step`, or `start_workflow` / `attach` across
  services, propagating the run id). A single unit of work is a `worker.job(...)`. Don't wrap a
  single call in a workflow.
- Logs need no manual ids: after `initialize()` every log line carries `trace_id`,
  `correlation_id`, `workflow_run_id`, `job_id` from the active context. Don't format ids into
  the message text.
- Test it: a request sent with `x-correlation-id` gets the same value back on the response.

## Docker

`python:3.11-slim` base. `COPY requirements.txt .` and `pip install` **before** `COPY app ./app` —
preserves Docker's layer cache so a code-only change doesn't reinstall dependencies. Never bake a
secret into the image via `ENV` in the Dockerfile; pass it at `docker run -e ...` time instead, and
say so in a comment next to any `ENV` block that sets non-secret defaults.

## API versioning

Don't add a `/v1/` prefix or any version-negotiation scheme until there's a second version that
actually needs to coexist with the first. A single current contract, documented in `app/schemas/`
and this service's own README, is simpler to reason about and faster to iterate on.

## Linting & formatting

At this scale, consistent formatting matters more than any individual developer's preference —
it's what lets a reviewer from a different team read a diff without friction. Use one formatter
and one linter, pinned in `requirements.txt`/`pyproject.toml`, configured in `pyproject.toml`, and
run in CI on every PR: don't leave the choice per-project. Default to `ruff` (format + lint in one
tool) unless the project has a specific reason not to — and if it doesn't, say why in its README.

## Git commits

Every commit's author/committer is the repo owner's own personal git identity (whatever
`user.name`/`user.email` is already configured locally) — never Claude, never an AI identity, and
never a `Co-authored-by: Claude`/similar trailer. Don't change git config to add or switch to a
bot/AI identity for any commit in this project. Claude may stage changes and write the commit
message, but the human's own account is the sole author of record.

## General style

- Comments are the exception, not the default. Write one only to explain a business rule or a
  non-obvious *why* (a domain constraint, a past incident, a deliberate trade-off) that good
  naming can't carry. Never restate what the code says, never narrate steps, no section banners,
  no commented-out code, no docstring on a method whose name and type hints already say it.
  Keep each to one or two lines; if it needs more, the explanation belongs in the README.
  Required exceptions: the fail-hard/fail-soft note on outbound calls and the upstream source
  reference on mirrored contracts (see those sections).
- No speculative abstraction for a need that doesn't exist yet (a plugin system, a config format,
  a generic base class) — three similar lines beat a premature abstraction.
- Keep `main.py` route handlers one or two lines: parse/validate input, call the real function,
  return its result. Business logic lives in the named feature files, not inline in a route.
