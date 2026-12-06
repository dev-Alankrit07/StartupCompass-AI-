# StartupCompass AI — Portfolio & Ideathon Kit

This copy-ready kit reflects the current source tree. Replace bracketed institutional/personal details with verified information. Do not present fictional examples as research.

## A. College project report draft and outline

### Cover page — fill in locally

- **Project:** StartupCompass AI — From Idea to Evidence
- **Submitted by:** [Student name and roll number]
- **Programme / department:** [Programme and department]
- **Institution:** [Institution name]
- **Guide / supervisor:** [Name and designation]
- **Academic year / submission date:** [Required dates]

Use the institution's required cover-page format, font, spacing, citation style, and page numbering. Those requirements were not provided.

### Abstract

StartupCompass AI is a Flask-based web application intended to help students and first-time founders organize the early evaluation of a startup idea. A signed-in user can submit an idea, review a deterministic assessment of the information supplied, track assumptions, plan experiments linked to those assumptions, record actual findings, and review rule-based next actions. Related customer-validation activities, competitor records, market assumptions/personas, financial assumptions, and mentor conversations are also available. The application can assemble saved information into HTML and PDF reports. Market sizing and finance outputs are calculations based on user-entered inputs and are not independent research or guarantees. Evidence conclusions are selected by the user; the application does not independently grade evidence quality or prove demand. The application uses SQLAlchemy models, SQLite for local development, and a PostgreSQL configuration path for production deployment. Authentication, CSRF protection, record ownership checks, and automated tests are included. No public deployment or external customer validation is claimed in this report.

### 1. Introduction

Early startup work involves uncertainty about a customer, their problem, existing alternatives, market size, and a viable business model. This project explores a software workflow for recording these questions and planning small evidence-gathering activities before committing substantial resources.

### 2. Problem definition

Students often begin with a proposed product before documenting the specific customer and problem. Notes, assumptions, and rough financial estimates may become scattered. The system addresses organization and guided next steps; it does not establish that a market exists or replace interviews, source research, or professional advice.

### 3. Objectives

1. Collect and persist startup idea details for an authenticated owner.
2. Provide transparent rule-based feedback on submitted information.
3. Organize validation activities, competitor notes, market assumptions, and financial scenarios.
4. Offer optional startup guidance using a clearly identified provider or local fallback.
5. Generate readable report exports from saved data.
6. Test core routes, calculations, exports, and access-control boundaries.
7. Connect untested assumptions to low-cost experiments, recorded results, and transparent next actions.

### 4. Existing-system limitations

Common early planning workflows use separate documents and spreadsheets. Their contents may not share a consistent relationship to one idea, and calculations can be difficult to compare if assumptions are not recorded. This is a motivation for the prototype, not a claim that all existing tools have these limitations.

### 5. Proposed system

StartupCompass uses an authenticated Flask workspace. A startup idea is the root record for its associated planning data. Modules provide rule-based suggestions and calculators, while saved data can be exported. The application labels the assessment and projections as estimates and does not represent manually entered competitor notes as externally verified facts.

### 6. Requirements analysis

#### Functional requirements implemented

- Register, authenticate, log out, update account name, change password, and explicitly confirm account deletion.
- Create an idea and render its assessment results.
- Save validation kits and activities, competitor data and research notes, market research data/personas/assumptions, and business/financial plans and expenses.
- Create and edit idea assumptions, link editable experiments, record experiment evidence, and update the linked assumption only when the user submits a conclusion.
- Generate next-action guidance and progress counts from stored assumptions, experiment statuses, and evidence records.
- Generate local recommendations, financial calculations, and TAM/SAM/SOM calculations from supplied input.
- Create a mentor conversation and persist messages, with optional OpenAI Responses API integration when configured.
- Build assessment, validation, evidence-loop, competitor, market, financial, and complete-dossier reports for authorized ideas in HTML/PDF formats.

#### Not implemented or incomplete

- Editing/deleting an idea, collecting survey responses, automated web research, saved report snapshots, and password reset/email verification are not implemented.
- No public production URL or live production database is verified.

#### Non-functional requirements / design choices

- User records are separated by authenticated ownership queries.
- State-changing requests are CSRF-protected.
- User content is rendered through Jinja escaping and report inputs are size-limited.
- Production configuration requires a secret and PostgreSQL; local development uses SQLite.
- Responsive templates, per-page styles/scripts, keyboard focus styling, reduced-motion support, and a mobile navigation menu are present.
- The app has a JSON health endpoint and safe error-page handling.

### 7. System architecture

```text
Web browser (HTML forms, CSS, vanilla JS)
             |
             v
Flask routes and authentication (app.py)
  | assessment.py       | validation_studio.py | evidence_loop.py
  | competitor_intelligence.py
  | market_research.py  | financial_planner.py
  | mentor.py           | report_builder.py / report_pdf.py
             |
             v
Flask-SQLAlchemy / SQLAlchemy ORM
      SQLite local | PostgreSQL production configuration
             |
             +--> Optional OpenAI Responses API for configured mentor calls
```

Render/Gunicorn configuration exists in the repository, but deployment has not been run. The provided Render blueprint uses a free web-service plan; free-tier filesystems are ephemeral, so a separate persistent PostgreSQL service is required. A free Render Postgres database currently has a limited lifetime; select and verify a durable database plan before storing real user data.

### 8. Use cases

| Actor | Use case | Main result |
|---|---|---|
| Visitor | Register or sign in | Authenticated workspace |
| Founder | Submit a startup idea | Saved idea and transparent assessment |
| Founder | Record customer validation activity | Saved questions/status/observations |
| Founder | Track an assumption and plan an experiment | Owner-linked hypothesis, test steps, budget, dates, and status |
| Founder | Record actual experiment evidence | Participants, observations, expenses, source, and owner-selected conclusion |
| Founder | Review next action | Transparent rule-based guidance derived from stored records |
| Founder | Add competitor or research note | Idea-associated manually entered information |
| Founder | Enter market assumptions | Saved assumptions and calculated TAM/SAM/SOM |
| Founder | Enter financial assumptions | Pricing, expense, projection, and break-even estimates |
| Founder | Ask mentor | Saved local guidance or provider response, depending on configuration |
| Founder | Export a report | Current saved data in HTML or PDF |
| Founder | Update account or delete account | Account changes; deletion removes associated owned records |

### 9. Database design

`User` is related to `StartupIdea` and `MentorConversation`. `StartupIdea` is the root for `ValidationPlan`, evidence-loop assumptions and experiments, competitors and research notes, market analysis/personas/assumptions, financial plan/expenses, and idea-related conversations. Each `ValidationExperiment` belongs to one `IdeaAssumption`; an `ExperimentEvidence` record is one-to-one with an experiment. `ValidationPlan` owns its `ValidationActivity` rows. `MentorConversation` owns `MentorMessage` rows. Foreign keys and ORM relationships express these links; authorization is checked at the owner/parent before a child operation.

The current models are defined in `app.py`: `User`, `StartupIdea`, `ValidationPlan`, `ValidationActivity`, `IdeaAssumption`, `ValidationExperiment`, `ExperimentEvidence`, `Competitor`, `CompetitorResearch`, `MarketResearchAnalysis`, `MarketPersona`, `MarketAssumption`, `FinancialPlan`, `FinancialExpense`, `MentorConversation`, and `MentorMessage`.

### 10. Module descriptions

- **Assessment:** `assessment.py` evaluates completeness/detail/evidence signals in the user's text and returns scores, missing details, risks, strengths, and recommendations. It is deterministic local rules, not an AI inference or probability of success.
- **Validation Studio:** `validation_studio.py` drafts interview prompts, survey questions, and low-cost experiment ideas using idea fields. Saved activities support status and findings. Draft prompts are suggestions, not findings.
- **Evidence-to-Action Loop:** `evidence_loop.py` holds configurable score bands, starter hypothesis drafts, concrete experiment suggestions, progress metrics, and deterministic next-action rules. `app.py` stores assumptions, experiments, and one editable evidence record per experiment. Users select the conclusion; recommendations cannot themselves mark an assumption supported. Sample sizes and self-reported outcomes remain the user's responsibility to interpret.
- **Competitor Intelligence:** users enter competitor descriptions, pricing, strengths, weaknesses, and source notes; `competitor_intelligence.py` compares saved entries and suggests differentiators. There is no automatic crawler or fact-checking.
- **Market Research:** users record market notes, personas, assumptions, and evidence. Market calculations in `market_research.py` use entered assumptions.
- **Financial Planner:** `financial_planner.py` uses `Decimal` arithmetic for pricing, contribution, monthly projections, and break-even estimates. Results depend on the saved inputs and assumptions.
- **AI Startup Mentor:** `mentor.py` can call OpenAI Responses API if configured. Without a configured key, local guidance is labeled `LOCAL GUIDANCE — NOT AI-GENERATED`. Provider availability/key behavior was not verified with a real provider account.
- **Reports:** `report_builder.py` builds consistent report data from saved models. `report_pdf.py` renders PDFs; HTML and PDF are generated on request and are not saved as snapshots.
- **Accounts/security:** Flask-Login, Werkzeug password hashing, Flask-WTF CSRF, per-owner queries, session invalidation for password change/logout, authentication limits, and account deletion relationships.

### 11. Algorithms and calculations

#### Bottom-up market sizing

`TAM = potential customers × annual spend per customer`  
`SAM = TAM × serviceable percentage / 100`  
`SOM = SAM × obtainable percentage / 100`

The inputs and outputs are estimates from the founder, not market research performed by the application.

#### Top-down market sizing

The user enters TAM; the system calculates SAM and SOM using the submitted percentages. The entered TAM's source/validity is not independently checked.

#### Pricing / contribution

The planner computes gross revenue as expected customers × purchases per customer × price, applies the discount, subtracts variable costs, and calculates contribution margin when revenue is positive.

#### Monthly projections

For each month, the planner derives lost customers from the churn assumption, adds new customers, calculates revenue and variable costs, subtracts fixed and initial costs, and rolls forward cumulative cash. It is a simplified scenario, not a forecast.

#### Break-even

Contribution per unit equals price minus variable unit cost. If contribution is positive, required monthly units are rounded up from fixed costs divided by contribution. A non-positive contribution is reported as unachievable under those assumptions.

### 12. User interface and workflow

The site uses a shared `base.html` shell, separate page templates, page-specific CSS/JS, responsive navigation, labelled forms, and success/error flashes. Main workflow: home → account → idea submission → results → Evidence-to-Action Loop (assumptions → experiment → recorded evidence → next action) → planning modules → Reports. Actual screen captures should be inserted after verifying the current local build.

### 13. Implementation details

Python 3.11 and Flask serve Jinja templates and static assets. Flask-SQLAlchemy persists relational data. The modules separate rule-based assessment, calculations, mentor behavior, and report generation from the route/controller file. In development, `.env` is read without overriding externally supplied environment variables. Production expects `APP_ENV=production`, a long `FLASK_SECRET_KEY`, PostgreSQL `DATABASE_URL`, and trusted host configuration. The database initialization uses `db.create_all()` and additive in-code migrations; Alembic is not currently used.

### 14. Testing methodology and results

Automated tests use Python `unittest` and Flask's test client. `run_tests.py` supplies a temporary SQLite database and removes its temporary directory after the run. Tests exercise deterministic calculations, important route flows, ownership boundaries, CSRF/authentication, HTML/PDF report exports, health/error behavior, and fail-closed production configuration.

**Observed result at preparation time:** 56 tests passed using `python run_tests.py`. Python compilation, JavaScript syntax checks, and Render YAML parsing passed. A `pip-audit` scan of declared requirements reported no known vulnerabilities at scan time. The existing local SQLite database passed `PRAGMA integrity_check` and contained no application records.

These results are point-in-time local checks. There was no live PostgreSQL connection, external OpenAI request, hosted deployment, accessibility audit, penetration test, or full cross-browser end-to-end suite.

### 15. Security considerations

The application hashes passwords, uses CSRF protection for state changes, checks authenticated ownership, limits request size, escapes rendered data, protects report routes, and uses secure cookie and trusted-host settings in production. The deployment config requires PostgreSQL because an ephemeral filesystem is unsafe for SQLite persistence. External LLM calls, when enabled, transmit selected idea context to the configured provider. The app's rate limiting is in-process and does not coordinate between multiple server instances. No formal independent security audit is claimed.

### 16. Deployment approach

Render configuration uses Gunicorn and a `/healthz` check; production must connect to a persistent PostgreSQL database. Render free web service filesystems are ephemeral; Render free PostgreSQL expires after 30 days according to current official docs. Neon documents a permanent Free tier with limits, but a free tier should not be treated as a backup/availability commitment. For important user data, use paid managed compute/database, backup retention, and a tested restore plan. Public deployment remains unverified.

### 17. Limitations

- User-entered assumptions can be inaccurate, incomplete, or biased.
- Rule-based assessment is not a probability or an AI model.
- No market data service, competitor crawler, or independent fact verification exists.
- Surveys are generated but survey responses are not collected.
- No idea edit/archive/delete route, password recovery, email verification, or MFA.
- No persistent report-history snapshots.
- In-memory rate limiting and no formal production monitoring/backup rehearsal.
- No verified deployed URL, live provider, or external customer validation.

### 18. Future scope

Add formal Alembic schema migrations, tested backups/restores, shared rate limiting, email verification/password recovery/MFA, idea editing and archiving, survey response collection, evidence provenance, optionally sourced market/competitor integrations, and automated browser/accessibility tests. Any data integration should include source dates, citation links, and clear uncertainty labels.

### 19. Conclusion

StartupCompass demonstrates a structured application workflow for organizing startup assumptions and planning validation activities. Its main contribution is workflow consolidation and transparent, input-driven feedback—not proof of startup viability. The next engineering step before real users is to complete and test a persistent production deployment, backup/recovery operations, and user-facing privacy policies.

### 20. References

Use the citation style required by the institution. Suggested technical references:

1. Flask documentation, https://flask.palletsprojects.com/
2. Flask-SQLAlchemy documentation, https://flask-sqlalchemy.palletsprojects.com/
3. Flask-Login documentation, https://flask-login.readthedocs.io/
4. Flask-WTF CSRF documentation, https://flask-wtf.readthedocs.io/
5. SQLAlchemy documentation, https://docs.sqlalchemy.org/
6. Python `decimal` documentation, https://docs.python.org/3/library/decimal.html
7. ReportLab documentation, https://docs.reportlab.com/
8. Render Flask deployment documentation, https://render.com/docs/deploy-flask
9. Render free service limitations, https://render.com/docs/free
10. Neon pricing and limits, https://neon.com/pricing

Add references for any institution-provided methodology, market research source, or external dataset actually used in the final report. Do not cite a source as consulted unless it was.

## B. Five-minute ideathon pitch

**Total: 5:00.** Adjust timing to the event's rules.

### Slide 1 — From idea to evidence (0:00–0:30)

**On slide:** StartupCompass AI — From Idea to Evidence.  
**Speaker note:** “Many student founders can describe a product idea. The harder question is: who has the problem, and what evidence would make us confident enough to take the next step? StartupCompass is a workspace designed to organize that early learning.”

### Slide 2 — The early-founder challenge (0:30–1:05)

**On slide:** Idea → unknown customer/problem → scattered assumptions → premature build.  
**Speaker note:** “This is the problem we are addressing: early planning can be fragmented, and assumptions can be mistaken for evidence. I am not claiming every founder faces this in the same way; the product is designed for students who want a structured starting point.”

### Slide 3 — The solution (1:05–1:40)

**On slide:** One idea workspace; assessment, validation, competition, market, finances, guidance, reports.  
**Speaker note:** “StartupCompass connects these planning steps to one saved idea. It helps the founder make assumptions visible and turn unknowns into questions or small experiments.”

### Slide 4 — Product walkthrough (1:40–2:35)

**On slide:** Home → idea submission → assessment → validation/market/finance → report.  
**Speaker note:** “I’ll demonstrate a fictional campus project-matching idea. The assessment is deterministic rules based on what is entered. The market sizing and financial forecast use founder-entered assumptions. They are not external research or guarantees.”

### Slide 5 — What is different (2:35–3:15)

**On slide:** Transparent assumptions; connected saved data; user-owned workspace; exportable summary.  
**Speaker note:** “The focus is not a magic viability score. It is a practical sequence that separates what we know, what we assume, and what we should test. Reports consolidate saved information so a team can review it.”

### Slide 6 — Implementation and validation plan (3:15–4:10)

**On slide:** Flask + SQLAlchemy; modular calculations; ownership/CSRF; 56 automated tests; test with founders.  
**Speaker note:** “The prototype uses Flask, SQLAlchemy, and SQLite locally, with production PostgreSQL configuration. Authentication and ownership checks are tested. The test suite has 56 passing tests in the current workspace. That proves tested software behaviors only; it does not prove customer demand. The next validation step is usability sessions with students and observing whether the workflow helps them identify a concrete experiment.”

### Slide 7 — Roadmap and close (4:10–5:00)

**On slide:** Pilot with student teams → improve evidence capture → durable deployment → sourced integrations.  
**Speaker note:** “The next step is to test this workflow with student founders, measure completion and usefulness, and improve based on observed friction. I would add sourced research integrations only with citations and clear uncertainty. StartupCompass is a compass for the next question—not a promise of success. Thank you.”

## C. Three-to-four-minute live demonstration

**Sample idea is fictional. Every number and finding below is demonstration-only, not actual research.**

### Preparation (before timing)

- Run the app locally with the Windows commands in the README.
- Use a dedicated demo account with fictional data. Never show a real user's account.
- Turn off or avoid external mentor integration unless a private, valid test environment is ready.
- Pre-create unrelated demo records if needed; do not type credentials in a projector-visible screen.
- Keep a browser tab open at the dashboard and a local copy of this script.

### Demo script (about 3:30)

| Time | Page/action | Fictional input / point out | Suggested narration |
|---|---|---|---|
| 0:00–0:20 | Home page | Show product name and primary action | “This is StartupCompass AI. The goal is to help a student move from describing an idea to listing evidence they still need.” |
| 0:20–0:50 | Sign in, then dashboard | Use the prepared demo account; show empty or demo workspace | “Each workspace is authenticated. A user's idea records are checked against their account before they are shown.” |
| 0:50–1:30 | Analyze Idea | Name: `CampusCrew`; target: “student project teams at local colleges”; problem: “Students often spend hours finding teammates before project deadlines”; solution: “A matching workflow based on skills and schedules.” | “I’m using a fictional campus matching idea. The form asks for the customer, problem, and solution separately so the later feedback has something concrete to evaluate.” |
| 1:30–1:55 | Results | Point to score categories, gaps, recommendations | “This is a local rule-based assessment of the submitted details. It rewards useful specificity; it is not a probability of success and it does not know whether students want this product.” |
| 1:55–2:25 | Validation Studio | Show generated prompts/experiments; mark a fictional planned activity if necessary | “The studio suggests questions and small tests. These are proposed activities, not completed interviews. I would only record findings after actually running them.” |
| 2:25–2:55 | Market Research or Financial Planner | If filling calculator, enter fictional values and label aloud as assumptions; otherwise show saved demo example clearly labeled | “Here, TAM/SAM/SOM or the cash-flow scenario follows the inputs. These values are illustrative only. The app does not fetch a market report or certify a financial forecast.” |
| 2:55–3:20 | Reports & Export Center | Preview dossier, point to available-data sections, optionally download PDF | “The report is generated from current saved data. Missing sections are marked; the system does not invent information. PDF/HTML are exports, not frozen report history.” |
| 3:20–3:35 | Close | Return to dashboard | “The value is a more organized next decision: which assumption should I test next, and what would count as evidence?” |

### Backup plan

- **No public deployment:** run locally via `python app.py`; open `http://127.0.0.1:5000/`.
- **Internet unavailable:** all local assessment, validation suggestions, calculators, database operations, and report generation are local. Use local mentor fallback; external OpenAI replies need internet and a configured key.
- **App/database failure:** have clean, genuine screenshots captured from the current app and a brief screen recording if event rules allow. State clearly that screenshots are a fallback, not a live deployment.
- **Projector/account risk:** use only demo data, hide browser password managers, and sign out after the presentation.

## D. Portfolio and interview material

### Resume description

**StartupCompass AI — Flask Startup Planning Platform**  
Built a Flask/SQLAlchemy application that organizes startup idea assessment, validation planning, competitor and market assumptions, financial scenarios, optional mentor guidance, and HTML/PDF reports. Implemented password hashing, CSRF protection, owner-scoped access, PostgreSQL production configuration, and a temporary-database test runner; 56 automated tests passed in the local workspace.

Only use “built” for work you can personally explain and verify. Remove the test count if the suite changes or fails.

### Portfolio website description

StartupCompass AI is a student-focused planning workspace for turning a startup idea into a structured set of questions and experiments. The app combines deterministic assessment feedback with saved validation activities, manually researched competitors, entered market assumptions, financial scenarios, optional configured OpenAI mentoring, and on-demand HTML/PDF reports. It is deliberately transparent: rule-based scores are not AI, market figures are not independently researched, and financial projections are not guarantees. Built with Flask, SQLAlchemy, SQLite for local development, and a PostgreSQL deployment path.

### GitHub repository description

`A Flask workspace for student founders to organize startup assumptions, validation plans, market/financial scenarios, and exportable reports.`

### LinkedIn announcement draft

I’ve been building **StartupCompass AI — From Idea to Evidence**, a Flask project that helps students organize early startup assumptions and plan what to validate next.

The prototype includes owner-scoped accounts, rule-based idea feedback, customer validation planning, manually entered competitor and market notes, assumption-driven financial calculations, optional mentor guidance, and HTML/PDF exports.

One design principle mattered throughout: a generated score is not proof of demand. The assessment is deterministic, calculator outputs depend on the inputs, and any research notes need real sources and evidence.

I’ve also added an isolated automated test runner and production configuration for PostgreSQL. The project is not yet a verified public deployment, and the next step is testing the workflow with student founders.

Feedback on the workflow and clarity of the assumptions is welcome.

### Technical decisions to explain

1. **Flask routes + Jinja:** suits a server-rendered prototype and keeps the workflow understandable without a frontend framework.
2. **SQLAlchemy relationships:** associates planning records with an idea and owner, enabling scoped access and deletion cascades.
3. **Separate rule/calculation modules:** keeps deterministic assessment and Decimal-based calculations distinct from HTTP handling.
4. **Decimal for financial amounts:** avoids binary floating-point rounding artifacts in currency estimates.
5. **Werkzeug password hashing, Flask-Login, Flask-WTF:** use established components for authentication/session identity and CSRF.
6. **Explicit ownership checks:** validate the idea's owner before child-record operations or report generation.
7. **Local mentor fallback:** provide clearly labeled deterministic guidance when an external provider is not configured; do not imply it is AI.
8. **Reports generated on request:** avoids duplicate report files and makes exports reflect current saved records; there are no historical snapshots.
9. **SQLite locally, PostgreSQL in production configuration:** convenient local setup without treating an ephemeral hosting filesystem as durable.
10. **Test DB isolation:** tests use a temporary SQLite database rather than the user's project database.
11. **Production fails closed:** require a strong secret, PostgreSQL, and trusted host settings rather than silently starting with development assumptions.
12. **No Alembic yet:** schema changes currently use `create_all()` and additive in-code migrations; this is a known limitation for a growing deployment.

### Technical interview questions and suggested answers

1. **What problem does this app solve?**  
   It organizes early idea evaluation and the associated validation, research assumptions, financial scenarios, and exports. It does not prove viability.

2. **How does a Flask request become a page?**  
   Flask matches the URL and HTTP method to a route function. The function validates/authenticates the request, reads or changes SQLAlchemy records, and usually returns a rendered Jinja template or redirect.

3. **Why use SQLAlchemy?**  
   It maps Python models and relationships to relational tables and lets routes query associated data through a consistent ORM layer.

4. **What is the root data model?**  
   `StartupIdea` is the root of idea-specific validation, competitor, market, and financial records. It also belongs to a `User`.

5. **How do you prevent one user reading another user's idea?**  
   Private routes require authentication and retrieve ideas with both the idea ID and `owner_id=current_user.id`. Child operations are scoped by the authorized parent.

6. **What does CSRF protection do?**  
   A CSRF token helps ensure a state-changing request originated from the application's rendered form/session rather than a cross-site page causing an unintended request. It complements, not replaces, authentication and authorization.

7. **How are passwords stored?**  
   The app stores Werkzeug-generated password hashes and verifies passwords with Werkzeug's checker; it does not store plaintext passwords.

8. **How is the assessment score computed?**  
   Local deterministic rules inspect details in fields such as problem, target customer, validation evidence, and business assumptions to produce completeness signals and suggestions. It is not trained machine learning and is not a success probability.

9. **Why use `Decimal` in the finance module?**  
   Decimal arithmetic is better suited to decimal currency calculations than binary floating point. Rounding is explicit. The model is still simplified and assumption-driven.

10. **How are TAM, SAM, and SOM calculated?**  
    Bottom-up TAM is customer count times annual spend; top-down accepts a user-entered TAM. SAM and SOM apply the user's serviceable and obtainable percentages. The application does not verify source data.

11. **Is competitor research automatic?**  
    No. Competitor records and source notes are manually entered. The app can compare saved entries but does not crawl websites or verify claims.

12. **When does the mentor use an LLM?**  
    When the OpenAI provider and a valid API key are configured, the service uses the OpenAI Responses API. Otherwise local rule-based guidance can be used and is labeled not AI-generated. A real provider connection was not verified in the project checks.

13. **How does the app constrain private context sent to the mentor?**  
    The conversation is user-owned; an associated idea is checked for ownership. Context is assembled from that selected idea and related data rather than all of the user's unrelated ideas.

14. **How are reports generated?**  
    The report builder gathers current saved data from the authorized idea, constructs a shared report structure, then renders HTML or PDF. Reports are not persisted as snapshots.

15. **How do tests avoid deleting real data?**  
    `run_tests.py` sets a temporary SQLite URL before test discovery, runs `unittest`, then removes the temporary directory after disposing of the engine.

16. **Why use PostgreSQL in production?**  
    A hosted web service may replace its local filesystem during redeploy/restart. A managed database separates durable relational data from ephemeral compute storage.

17. **Is the app deployed?**  
    No public URL was verified. A Render blueprint and production settings exist, but a deployment and live PostgreSQL connection remain to be performed and tested.

18. **How are schema changes managed?**  
    Current initialization calls `db.create_all()` and has repeatable additive SQL migrations for selected fields. Alembic is not included; formal versioned migrations are a planned improvement.

19. **What does `/healthz` report?**  
    It runs a minimal database query and returns a minimal status JSON. It reports unavailable without returning internal database details if the query fails.

20. **What would you improve next?**  
    Add Alembic, rehearse database backup/restore, test with student founders, add survey response capture, add idea edit/archive routes, centralize rate limiting, and add browser end-to-end/accessibility tests.

## E. Genuine screenshot checklist

Capture only pages present in the current templates:

- [ ] Home page — `templates/index.html`
- [ ] Register — `templates/register.html`
- [ ] Sign in — `templates/login.html`
- [ ] Account settings — `templates/account.html`
- [ ] Dashboard — `templates/dashboard.html`
- [ ] Idea submission — `templates/analyze.html`
- [ ] Assessment results — `templates/results.html`
- [ ] Validation Studio — `templates/validation.html`
- [ ] Competitor Intelligence — `templates/competitors.html`
- [ ] Market Research — `templates/market_research.html`
- [ ] Financial Planner — `templates/financial_planner.html`
- [ ] AI Mentor — `templates/mentor.html` (show the actual provider mode; do not imply AI mode if it is fallback)
- [ ] Reports center — `templates/reports.html`
- [ ] HTML report preview — `templates/report_document.html`

### Capture on Windows

1. Run the current local app and open `http://127.0.0.1:5000/`.
2. Use a dedicated demo account and fictional records; do not reuse personal customer information.
3. Set the browser zoom to 100%, close developer tools and unrelated tabs, and use a consistent desktop viewport.
4. Capture with **Win+Shift+S** or Chrome's screenshot capability. Verify the file before publishing.
5. Blur or crop emails, profile details, browser password prompts, IDs, local file paths, and any real private data. Prefer creating clean demo data over editing screenshots.
6. Save approved images in `docs/screenshots/` and use relative README paths. Add meaningful alt text and captions.
7. If capturing report pages, verify the screenshot uses only fictional data and accurately shows the current app.

No screenshots are present in the inspected project tree. Do not claim images are current until captured from the actual running version.

## F. Final readiness checklist

### Completed/observed in the workspace

- [x] Current templates, routes, models, and tests inspected.
- [x] Local `python run_tests.py` previously passed 56 tests against a temporary DB.
- [x] Existing SQLite integrity check passed; the database had zero application records at check time.
- [x] Production configuration and Render Blueprint exist; YAML parses.
- [x] No public deployment or configured Git remote was found.
- [x] README and this portfolio/presentation kit document limitations explicitly.

### Before presenting or publishing

- [ ] Run `venv\Scripts\activate.bat` then `python run_tests.py` on the final workspace.
- [ ] Start the documented local app and complete one fresh demo-account workflow.
- [ ] Verify report PDF download on the actual machine/browser.
- [ ] Capture current screenshots with fictional data and no private details.
- [ ] Confirm `.env`, `venv`, database files/backups, and generated files are excluded from the Git staging area.
- [ ] Create or use the intended GitHub repository without force-pushing or duplicating history.
- [ ] If deploying, configure durable PostgreSQL and secure environment variables, then test persistence after redeploy/restart.
- [ ] Obtain institution-specific report and citation formatting requirements.
- [ ] Ask actual student users for feedback before making usability or demand claims.
- [ ] Avoid claiming customer validation, ROI, performance, uptime, security certification, or market traction without measurements/evidence.
