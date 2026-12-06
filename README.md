# StartupCompass AI — From Idea to Evidence

**Turn startup ideas into structured assumptions, research tasks, and actionable next steps.**

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Open%20Application-success)](https://startupcompass-ai-1.onrender.com)

StartupCompass AI is a Flask-based startup planning and validation platform designed to help students, aspiring entrepreneurs, and first-time founders evaluate early-stage startup ideas and organize their validation journey.

## 🌐 Live Demo

**Try StartupCompass AI:** https://startupcompass-ai-1.onrender.com/

- **Deployment:** Render
- **Backend:** Flask
- **Database:** PostgreSQL
- **Database Health Check:** Verified (`/healthz` returns `{"status":"ok"}`)
- **Repository:** https://github.com/dev-Alankrit07/StartupCompass-AI-

> Assessments, market sizes, and financial projections are learning aids based on submitted information. They are not independently verified research, professional advice, or predictions of business success.

---

## 📌 Overview

First-time founders often have an idea but lack a practical way to identify their target customers, understand competitors, organize assumptions, and decide what evidence to collect next.

StartupCompass AI brings idea assessment, customer validation, competitor research, market assumptions, financial planning, mentor conversations, and report exports into a single workspace.

The project is designed to encourage evidence-based startup planning rather than relying entirely on assumptions.

## 🎯 Problem Statement

Early-stage founders may invest time or money in a solution before establishing who has the problem, how customers currently address it, and what evidence could reduce uncertainty.

Existing planning tools are often fragmented across documents and spreadsheets, making it difficult to organize startup research and track validation progress.

## 💡 Proposed Solution

StartupCompass AI provides a guided workflow that keeps startup ideas and their related planning records together.

Its assessment logic highlights missing information, evidence gaps, and recommended next steps. Founders can organize assumptions, plan experiments, record findings, research competitors, estimate market size, and prepare financial scenarios.

## 👥 Target Audience

- Students exploring startup concepts
- First-time founders organizing assumptions and next steps
- Aspiring entrepreneurs validating business ideas
- Educators and ideathon teams demonstrating evidence-oriented planning

## ✨ Implemented Features

- **User Authentication:** Registration, login, logout, account updates, password changes, and account deletion.
- **Startup Idea Assessment:** Rule-based assessment of submitted startup ideas, evidence gaps, and recommendations.
- **Customer Validation Studio:** Create interview questions, surveys, and experiments from saved startup ideas.
- **Evidence-to-Action Loop:** Track hypotheses, prioritize risks, connect experiments to assumptions, and record actual findings.
- **Competitor Intelligence:** Save competitor details, research notes, and compare selected competitors.
- **Market Research:** Create customer personas, record market assumptions, and calculate TAM, SAM, and SOM using entered information.
- **Business Model and Financial Planner:** Organize business models, pricing assumptions, expenses, projections, and break-even estimates.
- **AI Startup Mentor:** Optional OpenAI-powered mentor conversations through the OpenAI Responses API. Local rule-based guidance is available as a fallback.
- **Reports and Export Center:** Generate, preview, and download reports in HTML and PDF formats.
- **Dashboard:** Centralized workspace for startup ideas and planning modules.
- **Health Endpoint:** `/healthz` checks database connectivity.

### Important Feature Notes

- Startup idea assessment uses deterministic, rule-based logic. It does not use an LLM or predict business success.
- Competitor research is entered by users; automated live web research is not implemented.
- Market estimates depend on user-provided assumptions.
- AI Mentor responses require valid OpenAI credentials and configuration. Gemini API integration is not currently implemented.
- Survey response collection is not implemented.
- Startup idea edit and delete routes are not currently implemented.

## 🛠️ Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.11 | Backend programming |
| Flask | Web application framework |
| Flask-SQLAlchemy | Database integration |
| SQLAlchemy | ORM |
| Flask-Login | User authentication |
| Flask-WTF | CSRF protection |
| PostgreSQL | Production database |
| SQLite | Local development database |
| HTML, CSS, JavaScript | Frontend |
| Jinja | Template rendering |
| ReportLab | PDF generation |
| OpenAI Python SDK | Optional AI Mentor integration |
| Gunicorn | Production WSGI server |
| psycopg 3 | PostgreSQL driver |
| Render | Application hosting |

## 🏗️ System Architecture

```text
Browser
   |
   | HTTP requests
   v
Flask Application (app.py)
   |
   |-- Authentication and authorization
   |-- Startup idea assessment
   |-- Customer validation
   |-- Evidence-to-Action Loop
   |-- Competitor intelligence
   |-- Market research
   |-- Financial planner
   |-- AI Startup Mentor
   |-- Reports and PDF exports
   |
   v
SQLAlchemy ORM
   |
   |-- SQLite (local development)
   |
   |-- PostgreSQL (production)
   |
   v
Optional OpenAI Responses API
```

The application uses rendered HTML pages with separate CSS and JavaScript files. User-owned records are protected through authentication and ownership checks.

## 🔄 Application Workflow

1. Register and sign in.
2. Submit a startup idea with its problem, proposed solution, and target customer.
3. Review the startup assessment and identify missing evidence.
4. Create hypotheses and prioritize important assumptions.
5. Design experiments to test selected assumptions.
6. Record actual observations, feedback, and outcomes.
7. Use customer validation, competitor research, market research, and financial planning modules.
8. Optionally use the AI Startup Mentor for guidance.
9. Generate and export startup reports.

## 🗄️ Database Design

The application uses SQLAlchemy models for:

| Model | Purpose |
|---|---|
| User | Account information and authentication |
| StartupIdea | Startup idea details and assessment inputs |
| ValidationPlan | Interview, survey, and experiment plans |
| ValidationActivity | Validation progress and observations |
| IdeaAssumption | Hypotheses, importance, and status |
| ValidationExperiment | Experiment details and budgets |
| ExperimentEvidence | Recorded findings and conclusions |
| Competitor | Competitor information |
| CompetitorResearch | Research sources and notes |
| MarketResearchAnalysis | Market assumptions and sizing |
| MarketPersona | Target customer personas |
| MarketAssumption | Market assumptions and supporting evidence |
| FinancialPlan | Business model and financial projections |
| FinancialExpense | Business expenses |
| MentorConversation | Mentor conversations |
| MentorMessage | Individual conversation messages |

## 🚀 Local Installation and Setup

### Requirements

- Python 3.11
- Git
- VS Code or another code editor

### 1. Clone the repository

```bash
git clone https://github.com/dev-Alankrit07/StartupCompass-AI-.git
cd StartupCompass-AI-
```

### 2. Create a virtual environment

```bash
py -3.11 -m venv venv
```

### 3. Activate the environment

Windows CMD:

```cmd
venv\Scripts\activate.bat
```

### 4. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 5. Configure environment variables

Copy the example environment file:

```cmd
copy .env.example .env
```

Generate a secure secret key:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Add the generated value to `FLASK_SECRET_KEY` in `.env`.

For local development, use:

```env
APP_ENV=development
```

Leave `DATABASE_URL` empty to use the local SQLite database.

Never commit `.env` or expose API keys and database credentials.

### 6. Run the application

```bash
python app.py
```

Open:

http://127.0.0.1:5000/

The Flask development server is intended for local development, not production hosting.

## 🧪 Run Tests

Activate the virtual environment and execute:

```bash
python run_tests.py
```

The test suite uses Python `unittest` and Flask's test client.

It covers assessment, validation, competitor logic, financial and market calculations, mentor behavior, reports, authentication, CSRF, ownership, deployment configuration, and selected UI behaviors.

Automated tests are not a substitute for complete end-to-end browser testing.

## ☁️ Production Deployment

StartupCompass AI is deployed on **Render**.

**Live Application:** https://startupcompass-ai-1.onrender.com/

### Production Configuration

The Render Web Service uses:

**Build Command**

```bash
pip install -r requirements.txt
```

**Start Command**

```bash
gunicorn --workers 1 --threads 4 --timeout 120 --bind 0.0.0.0:$PORT app:app
```

### Required Environment Variables

| Variable | Purpose |
|---|---|
| `APP_ENV` | Production environment |
| `FLASK_SECRET_KEY` | Secure Flask application secret |
| `DATABASE_URL` | PostgreSQL connection URL |
| `LOG_LEVEL` | Application logging level |
| `AI_PROVIDER` | AI provider configuration |
| `AI_MODEL` | Configured OpenAI model |
| `OPENAI_API_KEY` | Optional OpenAI API key for Mentor responses |

Use the PostgreSQL **Internal Database URL** when the web service and database are hosted within the same Render region.

Do not commit production secrets to GitHub.

### Deployment Verification

The application has successfully deployed on Render.

The database health endpoint:

https://startupcompass-ai-1.onrender.com/healthz

Verified response:

```json
{
  "status": "ok"
}
```

This confirms that the deployed application can communicate with its PostgreSQL database.

## 🔐 Security Considerations

- Passwords are stored using Werkzeug password hashing.
- CSRF protection is enabled for state-changing requests.
- Private routes require authentication.
- Ownership checks protect user-specific records.
- Production uses a secure Flask secret key and PostgreSQL.
- Sensitive environment variables are not included in the repository.
- Private pages and report exports use no-store cache headers.
- The project has not received a formal independent security audit or penetration test.

## ⚠️ Current Limitations

- Startup idea assessment uses rule-based logic, not machine learning.
- Competitor intelligence does not automatically crawl or verify competitor websites.
- Market estimates and financial forecasts depend on user-entered assumptions.
- Gemini API integration is not currently implemented.
- AI Mentor requires valid OpenAI credentials for provider-backed responses.
- Survey response collection is not implemented.
- Startup idea edit and delete workflows are not currently implemented.
- The application requires further real-user testing and security review.

## 🔮 Future Improvements

1. Integrate Gemini API as an additional AI provider.
2. Add automated, sourced competitor and market research.
3. Implement startup idea editing and deletion.
4. Add survey response collection and analytics.
5. Improve dashboard analytics and visualization.
6. Add email verification and password recovery.
7. Add browser-based end-to-end testing.
8. Improve accessibility and mobile responsiveness.
9. Implement a documented database backup and restore process.

## 📁 Project Structure

```text
StartupCompass-AI-/
│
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
│
├── docs/
│   └── PORTFOLIO_AND_IDEATHON_KIT.md
│
├── templates/
│
├── static/
│   ├── css/
│   ├── js/
│   └── favicon.svg
│
└── tests/
```

## 🤝 Feedback and Contributions

StartupCompass AI is an evolving project.

Feedback, suggestions, and ideas for improvement are welcome. Explore the live application and share your experience.

- **Live Demo:** https://startupcompass-ai-1.onrender.com/
- **GitHub:** https://github.com/dev-Alankrit07/StartupCompass-AI-

## 📄 License

No license has been selected in this repository. All rights reserved by default unless the project owner adds a license file.

---

**StartupCompass AI — From Idea to Evidence.**
