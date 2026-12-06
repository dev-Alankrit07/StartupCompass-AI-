# StartupCompass AI — From Idea to Evidence

StartupCompass AI is a student-focused Flask application for turning an early startup idea into a structured set of assumptions, research tasks, and next steps.

> Assessments, market sizes, and financial projections are learning aids based on submitted information. They are not independently verified research, professional advice, or predictions of business success.

## Overview

First-time founders often have an idea but lack a practical way to write down the customer problem, identify assumptions, and decide what evidence to collect next. StartupCompass brings idea assessment, validation planning, competitor notes, market assumptions, financial scenarios, mentor conversations, and report exports into a single workspace.

The app is a prototype/portfolio project. No customer demand, business outcome, or public production deployment is claimed by this repository.

## Problem statement

Early-stage founders may invest time or money in a solution before establishing who has the problem, how they currently address it, and what evidence could reduce uncertainty. Planning tools can also be fragmented across documents and spreadsheets.

## Proposed solution

StartupCompass provides a guided workflow that keeps an idea and its related planning records together. Its local assessment logic highlights the completeness of submitted details and suggests questions or experiments; it does not validate the idea automatically.

## Target audience

- Students exploring a startup concept
- First-time founders organizing assumptions and next steps
- Educators or ideathon teams demonstrating evidence-oriented planning

## Implemented features

These features are present in the current source and covered by automated tests to varying degrees:

- **Accounts:** registration, login, POST logout, account name update, password change, and confirmed account deletion. Passwords use Werkzeug hashing; CSRF protection and ownership checks are implemented.
- **Idea assessment:** create a startup idea and receive a rule-based assessment with evidence gaps and recommendations. It does not predict success or use an LLM.
- **Customer Validation Studio:** create interview questions, surveys, and experiments from a saved idea; track validation activities and findings. Survey response collection is not implemented.
- **Evidence-to-Action Loop:** track explicit hypotheses by category, importance, status, and evidence notes; link editable experiments to assumptions; record participants, observations, feedback, planned/actual expenses, dates, and an owner-selected conclusion. Evidence updates the linked assumption only when a user records a conclusion. Rule-based next actions use the saved status and results; they do not certify demand.
- **Competitor Intelligence:** save competitors and source notes, compare selected entries, and view rule-based differentiation suggestions. This is founder-entered research, not live web research.
- **Market Research:** save personas, assumptions, and research notes; calculate TAM/SAM/SOM from entered assumptions using bottom-up or top-down formulas. The app does not fetch market statistics.
- **Business Model & Financial Planner:** save business-model fields, price assumptions, expenses, projections, and break-even estimates. Outputs are assumption-based estimates, not accounting advice.
- **AI Startup Mentor:** supports an OpenAI provider through the Responses API when configured; otherwise the interface can use explicitly labeled local rule-based guidance. The key and provider configuration are not included in this repository.
- **Reports & Export Center:** generate live reports from saved records, preview/download HTML and PDF, with ownership checks and no stored report snapshots.
- **Dashboard and responsive pages:** show a user's ideas and provide navigation to implemented modules.
- **Health endpoint:** `/healthz` returns a minimal database-backed status response.

Routes for changing or deleting a startup idea itself are not currently implemented. Account deletion is implemented and removes owned records through configured ORM relationships.

## Technology stack

- Python 3.11
- Flask, Flask-SQLAlchemy, SQLAlchemy
- Flask-Login and Flask-WTF CSRF protection
- SQLite for local development; PostgreSQL is required when `APP_ENV=production`
- Jinja templates, separate CSS and vanilla JavaScript files
- ReportLab for PDF exports
- OpenAI Python client for optional configured mentor responses
- Gunicorn for Linux production service execution
- psycopg 3 PostgreSQL driver

## System architecture

```text
Browser
  | HTTP forms / pages / report downloads
  v
Flask application (app.py)
  |-- authentication, CSRF, route authorization
  |-- assessment.py / validation_studio.py
  |-- evidence_loop.py (transparent guidance and progress metrics)
  |-- competitor_intelligence.py / market_research.py
  |-- financial_planner.py / mentor.py
  |-- report_builder.py -> report_pdf.py
  |
  +--> SQLAlchemy ORM --> SQLite (local development)
  |                   `-> PostgreSQL (production DATABASE_URL)
  |
  `--> Optional OpenAI Responses API (only when configured)
```

The browser receives rendered HTML and static CSS/JavaScript. Associated records are linked to a startup idea; private idea routes query through the authenticated owner's records. Mentor context is built from the selected authorized idea and its related records.

## Application workflow

1. Register and sign in.
2. Submit an idea with a problem, proposed solution, and target customer.
3. Review the local assessment and its missing evidence.
4. Add hypotheses to the Evidence-to-Action Loop, prioritize risks, and link a small experiment to each tested assumption.
5. Record actual outcomes only after a test is run; the selected supported/rejected/inconclusive conclusion updates that linked assumption.
6. Use customer validation, competitor, market, and financial modules to add related information. Suggestions and market/financial values remain labeled as user-entered or estimated.
7. Optionally ask the mentor for guidance. Provider-backed answers require provider configuration; local fallback is labeled as not AI-generated.
8. Preview or export a report from saved data, including the evidence-loop report or dossier.

## Database design

SQLAlchemy models currently defined in `app.py`:

| Model | Purpose |
|---|---|
| `User` | Account identity, password hash, session token, and owned ideas/conversations |
| `StartupIdea` | User-owned idea description, problem, target customer, solution, and assessment inputs |
| `ValidationPlan` | Saved generated interview, survey, and experiment content for an idea |
| `ValidationActivity` | Interview/experiment status, observations, and outcome linked to a validation plan |
| `IdeaAssumption` | User-owned hypothesis, risk importance, current status, and evidence notes |
| `ValidationExperiment` | Test linked to an assumption, with method, hypothesis, steps, budget, dates, and status |
| `ExperimentEvidence` | Actual recorded actions, participants, observations, feedback, expenses, source, and user-selected conclusion |
| `Competitor` | Competitor details and founder-entered attributes linked to an idea |
| `CompetitorResearch` | Research source URLs and notes linked to an idea |
| `MarketResearchAnalysis` | Market notes, entered sizing assumptions, and currency settings |
| `MarketPersona` | Persona fields and supporting evidence |
| `MarketAssumption` | Assumption, confidence, evidence, and next action |
| `FinancialPlan` | Business model, pricing assumptions, projection inputs, and currency |
| `FinancialExpense` | Expense amount, frequency, category, and notes |
| `MentorConversation` | User-owned conversation, optionally associated with an idea |
| `MentorMessage` | User and assistant messages within a conversation |

Idea-owned child tables are related through `idea_id` or another child record. The Evidence-to-Action models are new tables created by the existing `db.create_all()` initialization and do not replace or rewrite existing tables or records. The app also uses repeatable additive migrations for selected historical columns; this is not a general migration framework such as Alembic.

## Windows installation and local setup

From the project directory in Windows CMD:

```cmd
py -3.11 -m venv venv
venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
copy .env.example .env
```

If `venv` already exists, do not recreate it; activate it and install the current requirements:

```cmd
venv\Scripts\activate.bat
python -m pip install -r requirements.txt
```

Open `.env` and keep `APP_ENV=development`. Generate a local secret using:

```cmd
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the generated value in `FLASK_SECRET_KEY` in `.env`. Never commit `.env` or share its values. Leave `DATABASE_URL` empty to use `startupcompass.db` in the project directory.

The first account registration on a database with unowned legacy records requires an explicit `LEGACY_OWNER_EMAIL` configuration. See the account migration instructions in the project history before claiming existing records.

If the database contains legacy ideas or conversations without owners, set `LEGACY_OWNER_EMAIL` to the intended initial owner's email in `.env` and register using that same email. Other accounts cannot claim these records. Leave it blank when no legacy records need an owner.

## Run the application

```cmd
venv\Scripts\activate.bat
python app.py
```

Open `http://127.0.0.1:5000/`. Flask's built-in server is for local development only; do not use it as the public production server.

## Run tests

The test runner creates a temporary SQLite database and disposes of it after the run; it does not use the project's `startupcompass.db`.

```cmd
venv\Scripts\activate.bat
python run_tests.py
```

The suite uses Python `unittest` and the Flask test client. It covers assessment, validation, competitor logic, financial and market calculations, mentor behavior, report exports, authentication, CSRF, ownership, deployment configuration, and selected UI behaviors. It is not exhaustive end-to-end browser testing.

## Screenshots

No screenshots are committed yet. Capture genuine screenshots from the current application, remove personal data, and save approved images under `docs/screenshots/`. Then add relative Markdown image links here, for example:

```markdown
![StartupCompass dashboard](docs/screenshots/dashboard.png)
```

Do not use fabricated dashboard metrics or include real emails, passwords, API keys, private ideas, or report content belonging to another user.

See [the portfolio and ideathon kit](docs/PORTFOLIO_AND_IDEATHON_KIT.md) for a screenshot checklist, project report draft, pitch outline, demo script, resume copy, and interview preparation.

## Deployment status and instructions

**Deployment status:** no Git repository/remote or verified public URL is configured in the inspected workspace. Do not treat `render.yaml` as proof of a successful deployment.

The included Render Blueprint targets a Linux Python web service and starts Gunicorn. Production requires:

- `APP_ENV=production`
- A unique `FLASK_SECRET_KEY` with at least 32 characters
- A persistent PostgreSQL `DATABASE_URL`
- A trusted public hostname, supplied through Render's `RENDER_EXTERNAL_HOSTNAME` or `TRUSTED_HOSTS`

The application deliberately rejects SQLite in production because a typical free Render web service has an ephemeral filesystem. Use a managed PostgreSQL service. Render's official docs currently document free web services as sleeping after 15 minutes idle and having ephemeral filesystems; its free Postgres currently expires after 30 days. Neon currently documents a permanent Free plan with usage/storage limits and no scheduled backups. Provider tiers change: confirm current terms before selecting plans. For user data that matters, use paid managed compute/storage with an explicit backup and restore plan.

To deploy, create a managed PostgreSQL database, connect this project to a GitHub repository, create/sync the Render Blueprint, and enter the database URL in Render's secret environment settings. Set optional `OPENAI_API_KEY` there only if enabling provider-backed mentor replies. Never put real secrets in `render.yaml`.

If local data must be transferred, make a verified SQLite backup first and use `migrate_sqlite_to_postgres.py` only with an empty destination database. The script has not been tested against a live hosted PostgreSQL instance in this workspace. Do not run it against a database containing production data.

## Security considerations

- Passwords are stored as Werkzeug password hashes, not plaintext.
- Flask-WTF CSRF protection applies to state-changing forms/requests.
- Private routes require authentication; idea ownership is checked before displaying or exporting data.
- Session cookies are HTTP-only and SameSite=Lax; production configuration enables Secure cookies and trusted-host validation.
- Production requires a long secret and PostgreSQL and applies proxy handling for Render.
- Private pages and report exports use no-store cache headers. Generated reports are returned from memory and are not saved as files.
- Request size limits, authentication rate limits, input validation, and output escaping are implemented in the app.
- Optional LLM requests send context for the selected authorized idea. External provider processing has its own privacy implications; avoid sending sensitive personal data.
- The in-process rate limiter is not shared across multiple workers/instances. Use a centralized rate-limit service before scaling.
- This project has not received a formal penetration test or independent security audit.

## Current limitations

- No verified public deployment, domain, uptime, backup restore, or live database connection.
- No idea edit/delete routes, survey response capture, automated web research, or frozen report history.
- Evidence-loop status labels are user-entered conclusions, not an independent appraisal of study quality. Sample size, selection bias, and self-reported feedback still require human interpretation.
- Market estimates and financial forecasts depend on user-entered assumptions.
- The assessment is local deterministic rules, not machine learning or AI.
- Competitor intelligence stores manually entered records and sources; it does not crawl or verify competitor websites.
- Optional OpenAI operation depends on valid credentials, provider availability, and provider policy; it has not been tested against a production key here.
- Rate-limit state is process-local. No email verification, password reset, or multi-factor authentication is implemented.
- Automated tests are not a substitute for accessibility, responsive-device, real-provider, and production deployment checks.

## Future improvements

1. Add Alembic migrations and a documented backup/restore rehearsal.
2. Add startup idea rename/edit/archive/delete workflows with confirmation.
3. Add survey response capture and evidence provenance.
4. Add sourced, dated competitor/market research integrations only with transparent citations and consent.
5. Add shared rate limiting, email verification, password recovery, and optional MFA.
6. Add browser-based end-to-end tests and accessibility checks.
7. Add report snapshots only if users need reproducible historical exports.
8. Add validated deployment, monitoring, and privacy/retention policies before inviting real users.

## Project structure

```text
Startup/
├── app.py
├── assessment.py
├── competitor_intelligence.py
├── financial_planner.py
├── market_research.py
├── mentor.py
├── report_builder.py
├── report_pdf.py
├── validation_studio.py
├── evidence_loop.py
├── migrate_sqlite_to_postgres.py
├── run_tests.py
├── requirements.txt
├── .env.example
├── .gitignore
├── .python-version
├── render.yaml
├── docs/
│   └── PORTFOLIO_AND_IDEATHON_KIT.md
├── templates/
├── static/
│   ├── css/
│   ├── js/
│   └── favicon.svg
└── tests/
```

Local `.env`, SQLite database/backup files, virtual environments, caches, and generated files should not be committed.

## License

No license has been selected in this repository. All rights reserved by default unless the project owner adds a license file. Do not assume this code is open source or reuse it under an unselected license.
