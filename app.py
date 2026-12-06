
from datetime import date, datetime
from collections import defaultdict, deque
from decimal import Decimal, InvalidOperation
import json
import logging
import os
from pathlib import Path
import secrets
import sys
import time
import warnings
from urllib.parse import urlsplit
import re

from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import (
    LoginManager,
    UserMixin,
    current_user,
    login_user,
    logout_user,
)
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix

from mentor import (
    MentorServiceError,
    generate_ai_answer,
    load_settings,
    local_guidance,
    provider_status,
)
from assessment import assess_idea
from competitor_intelligence import analyze_differentiation
from market_research import (
    MarketInputError,
    calculate_bottom_up,
    calculate_top_down,
    generate_market_recommendations,
)
from financial_planner import (
    FinancialInputError,
    amount as financial_amount,
    calculate_break_even,
    calculate_pricing,
    money as financial_money,
    project_months,
)
from validation_studio import generate_validation_kit
from evidence_loop import (
    ASSUMPTION_CATEGORIES,
    ASSUMPTION_STATUSES,
    EVIDENCE_CONCLUSIONS,
    EXPERIMENT_METHODS,
    EXPERIMENT_STATUSES,
    IMPORTANCE_LEVELS,
    dashboard_metrics,
    recommend_next_actions,
    starter_assumptions,
    suggested_experiment,
)
from report_builder import REPORT_TYPES, ReportTooLargeError, build_report
from report_pdf import ReportExportError, render_pdf

BASE_DIR = Path(__file__).resolve().parent
load_settings(BASE_DIR / ".env")

environment_name = os.getenv("APP_ENV", "development").strip().casefold()
if environment_name not in {"development", "production"}:
    raise RuntimeError("APP_ENV must be either 'development' or 'production'.")
production_environment = environment_name == "production"
log_level_name = os.getenv("LOG_LEVEL", "INFO").strip().upper()
log_level = getattr(logging, log_level_name, logging.INFO)
logging.basicConfig(
    level=log_level,
    stream=sys.stdout,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
)

configured_secret = os.getenv("FLASK_SECRET_KEY", "").strip()
placeholder_secrets = {
    "generate-a-long-random-secret-before-running",
    "replace_me",
    "change-this-secret",
}
if (
    not configured_secret
    or configured_secret.casefold() in placeholder_secrets
    or len(configured_secret) < 32
):
    if production_environment:
        raise RuntimeError(
            "Set FLASK_SECRET_KEY to a unique random value of at least 32 characters."
        )
    configured_secret = secrets.token_hex(32)
    warnings.warn(
        "FLASK_SECRET_KEY is not configured; sessions will be invalidated when "
        "the application restarts. Set it in the ignored .env file.",
        RuntimeWarning,
    )
app.config["SECRET_KEY"] = configured_secret
configured_database_uri = (
    os.getenv("STARTUPCOMPASS_DATABASE_URI", "").strip()
    or os.getenv("DATABASE_URL", "").strip()
)
if not configured_database_uri:
    if production_environment:
        raise RuntimeError(
            "Set DATABASE_URL to a persistent PostgreSQL connection string in production."
        )
    configured_database_uri = (
        "sqlite:///" + str(BASE_DIR / "startupcompass.db").replace("\\", "/")
    )
if configured_database_uri.startswith("postgres://"):
    configured_database_uri = configured_database_uri.replace(
        "postgres://", "postgresql+psycopg://", 1
    )
elif configured_database_uri.startswith("postgresql://"):
    configured_database_uri = configured_database_uri.replace(
        "postgresql://", "postgresql+psycopg://", 1
    )
if production_environment and not configured_database_uri.startswith(
    ("postgresql://", "postgresql+")
):
    raise RuntimeError(
        "Production requires PostgreSQL. SQLite is not safe on an ephemeral web-service filesystem."
    )
app.config["SQLALCHEMY_DATABASE_URI"] = configured_database_uri
app.config["TESTING"] = os.getenv("STARTUPCOMPASS_TESTING") == "1"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_pre_ping": True,
    "pool_recycle": 300,
}
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = production_environment
app.config["PERMANENT_SESSION_LIFETIME"] = 60 * 60
app.config["PREFERRED_URL_SCHEME"] = "https" if production_environment else "http"

trusted_hosts = [
    host.strip()
    for host in os.getenv("TRUSTED_HOSTS", "").split(",")
    if host.strip()
]
render_hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
if render_hostname:
    trusted_hosts.append(render_hostname)
trusted_hosts = list(dict.fromkeys(trusted_hosts))
if production_environment and not trusted_hosts:
    raise RuntimeError(
        "Set TRUSTED_HOSTS to the public hostname(s), or run on Render with its hostname environment variable."
    )
if trusted_hosts:
    app.config["TRUSTED_HOSTS"] = trusted_hosts

if production_environment:
    # Render terminates HTTPS and forwards one trusted proxy hop.
    app.wsgi_app = ProxyFix(
        app.wsgi_app,
        x_for=1,
        x_proto=1,
        x_host=1,
    )

db = SQLAlchemy(app)
login_manager = LoginManager(app)
csrf = CSRFProtect(app)
login_manager.login_view = "login"
login_manager.session_protection = "strong"
login_manager.login_message = "Sign in to access your StartupCompass workspace."
login_manager.login_message_category = "error"


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(254), nullable=False, unique=True, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    session_token = db.Column(
        db.String(64), nullable=False, unique=True, default=lambda: secrets.token_urlsafe(32)
    )
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )
    ideas = db.relationship(
        "StartupIdea",
        back_populates="owner",
        cascade="all, delete-orphan",
    )
    mentor_conversations = db.relationship(
        "MentorConversation",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    def get_id(self):
        return self.session_token

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


@login_manager.user_loader
def load_user(session_token):
    return User.query.filter_by(session_token=session_token).first()


@login_manager.unauthorized_handler
def unauthorized():
    flash(login_manager.login_message, login_manager.login_message_category)
    return redirect(url_for("login", next=request.full_path if request.query_string else request.path))


@app.before_request
def require_authentication_for_private_routes():
    if request.endpoint in {"static", "home", "login", "register", "healthz"}:
        return None
    if request.endpoint is not None and not current_user.is_authenticated:
        return unauthorized()
    return None


@app.get("/healthz")
def healthz():
    try:
        db.session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        db.session.rollback()
        app.logger.warning("Health check failed because the database is unavailable.")
        return jsonify(status="unavailable"), 503
    return jsonify(status="ok"), 200


@app.after_request
def set_response_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(), geolocation=(), microphone=()",
    )
    if request.endpoint == "healthz":
        response.headers["Cache-Control"] = "no-store"
    elif request.endpoint != "static":
        response.headers["Cache-Control"] = "private, no-store"
    if production_environment and request.is_secure:
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )
    return response


@app.errorhandler(404)
def page_not_found(_error):
    return render_template("error.html", status_code=404), 404


@app.errorhandler(500)
def internal_server_error(_error):
    app.logger.exception("Unhandled application error.")
    db.session.rollback()
    return render_template("error.html", status_code=500), 500


class StartupIdea(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=False)
    target_customer = db.Column(db.String(250), nullable=False)
    problem = db.Column(db.Text, nullable=False)
    solution = db.Column(db.Text, nullable=False)
    competitors = db.Column(db.Text, default="")
    validation_evidence = db.Column(db.Text, nullable=False, default="")
    business_model = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    owner = db.relationship("User", back_populates="ideas")
    competitor_records = db.relationship(
        "Competitor",
        back_populates="idea",
        cascade="all, delete-orphan",
        order_by="Competitor.name",
    )
    research_notes = db.relationship(
        "CompetitorResearch",
        back_populates="idea",
        cascade="all, delete-orphan",
        order_by="CompetitorResearch.added_at.desc()",
    )
    market_analysis = db.relationship(
        "MarketResearchAnalysis",
        back_populates="idea",
        cascade="all, delete-orphan",
        uselist=False,
    )
    market_personas = db.relationship(
        "MarketPersona",
        back_populates="idea",
        cascade="all, delete-orphan",
        order_by="MarketPersona.name",
    )
    market_assumptions = db.relationship(
        "MarketAssumption",
        back_populates="idea",
        cascade="all, delete-orphan",
        order_by="MarketAssumption.created_at.desc()",
    )
    financial_plan = db.relationship(
        "FinancialPlan",
        back_populates="idea",
        cascade="all, delete-orphan",
        uselist=False,
    )
    financial_expenses = db.relationship(
        "FinancialExpense",
        back_populates="idea",
        cascade="all, delete-orphan",
        order_by="FinancialExpense.name",
    )
    validation_plan = db.relationship(
        "ValidationPlan",
        back_populates="idea",
        cascade="all, delete-orphan",
        uselist=False,
    )
    assumptions = db.relationship(
        "IdeaAssumption",
        back_populates="idea",
        cascade="all, delete-orphan",
        order_by="IdeaAssumption.updated_at.desc()",
    )
    experiments = db.relationship(
        "ValidationExperiment",
        back_populates="idea",
        cascade="all, delete-orphan",
        order_by="ValidationExperiment.created_at.desc()",
    )
    mentor_conversations = db.relationship(
        "MentorConversation",
        back_populates="idea",
        cascade="all, delete-orphan",
        order_by="MentorConversation.updated_at.desc()",
    )


class ValidationPlan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    idea_id = db.Column(
        db.Integer,
        db.ForeignKey("startup_idea.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    interview_json = db.Column(db.Text, nullable=False)
    survey_json = db.Column(db.Text, nullable=False)
    experiment_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    idea = db.relationship("StartupIdea", back_populates="validation_plan")
    activities = db.relationship(
        "ValidationActivity",
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="ValidationActivity.created_at.desc()",
    )


class ValidationActivity(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    plan_id = db.Column(
        db.Integer,
        db.ForeignKey("validation_plan.id", ondelete="CASCADE"),
        nullable=False,
    )
    activity_type = db.Column(db.String(20), nullable=False)
    source_key = db.Column(db.String(80))
    title = db.Column(db.String(160), nullable=False)
    details = db.Column(db.Text, nullable=False, default="")
    status = db.Column(db.String(20), nullable=False, default="Not Started")
    observations = db.Column(db.Text, nullable=False, default="")
    outcome = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    plan = db.relationship("ValidationPlan", back_populates="activities")


class IdeaAssumption(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    idea_id = db.Column(
        db.Integer,
        db.ForeignKey("startup_idea.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    description = db.Column(db.String(500), nullable=False)
    category = db.Column(db.String(30), nullable=False, default="other")
    importance = db.Column(db.String(20), nullable=False, default="medium")
    status = db.Column(db.String(20), nullable=False, default="untested")
    evidence_summary = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )
    idea = db.relationship("StartupIdea", back_populates="assumptions")
    experiments = db.relationship(
        "ValidationExperiment",
        back_populates="assumption",
        cascade="all, delete-orphan",
        order_by="ValidationExperiment.created_at.desc()",
    )


class ValidationExperiment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    idea_id = db.Column(
        db.Integer,
        db.ForeignKey("startup_idea.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assumption_id = db.Column(
        db.Integer,
        db.ForeignKey("idea_assumption.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(160), nullable=False)
    hypothesis = db.Column(db.String(1000), nullable=False)
    target_group = db.Column(db.String(300), nullable=False)
    method = db.Column(db.String(30), nullable=False)
    steps = db.Column(db.Text, nullable=False)
    success_criteria = db.Column(db.Text, nullable=False)
    expected_budget = db.Column(db.Numeric(12, 2))
    start_date = db.Column(db.Date)
    target_completion_date = db.Column(db.Date)
    status = db.Column(db.String(20), nullable=False, default="planned")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )
    idea = db.relationship("StartupIdea", back_populates="experiments")
    assumption = db.relationship("IdeaAssumption", back_populates="experiments")
    evidence = db.relationship(
        "ExperimentEvidence",
        back_populates="experiment",
        cascade="all, delete-orphan",
        uselist=False,
    )


class ExperimentEvidence(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    experiment_id = db.Column(
        db.Integer,
        db.ForeignKey("validation_experiment.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    actions_taken = db.Column(db.Text, nullable=False)
    participant_count = db.Column(db.Integer, nullable=False, default=0)
    observations = db.Column(db.Text, nullable=False)
    customer_feedback = db.Column(db.Text, nullable=False, default="")
    actual_expenses = db.Column(db.Numeric(12, 2))
    conclusion = db.Column(db.String(20), nullable=False)
    source_url = db.Column(db.String(500), nullable=False, default="")
    recorded_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    experiment = db.relationship("ValidationExperiment", back_populates="evidence")


class Competitor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    idea_id = db.Column(
        db.Integer,
        db.ForeignKey("startup_idea.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(150), nullable=False)
    website_url = db.Column(db.String(500), nullable=False, default="")
    description = db.Column(db.Text, nullable=False)
    target_customers = db.Column(db.String(500), nullable=False, default="")
    main_problem = db.Column(db.Text, nullable=False, default="")
    features = db.Column(db.Text, nullable=False, default="")
    pricing = db.Column(db.String(500), nullable=False, default="")
    strengths = db.Column(db.Text, nullable=False, default="")
    weaknesses = db.Column(db.Text, nullable=False, default="")
    source_notes = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    idea = db.relationship("StartupIdea", back_populates="competitor_records")


class CompetitorResearch(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    idea_id = db.Column(
        db.Integer,
        db.ForeignKey("startup_idea.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_name = db.Column(db.String(150), nullable=False)
    source_url = db.Column(db.String(500), nullable=False, default="")
    notes = db.Column(db.Text, nullable=False)
    added_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_verified = db.Column(db.Date, nullable=True)

    idea = db.relationship("StartupIdea", back_populates="research_notes")


class MarketResearchAnalysis(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    idea_id = db.Column(
        db.Integer,
        db.ForeignKey("startup_idea.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    target_market = db.Column(db.Text, nullable=False, default="")
    customer_segments = db.Column(db.Text, nullable=False, default="")
    problem_frequency = db.Column(db.Text, nullable=False, default="")
    problem_severity = db.Column(db.Text, nullable=False, default="")
    existing_alternatives = db.Column(db.Text, nullable=False, default="")
    potential_differentiators = db.Column(db.Text, nullable=False, default="")
    barriers_to_entry = db.Column(db.Text, nullable=False, default="")
    risks_uncertainties = db.Column(db.Text, nullable=False, default="")
    next_research_steps = db.Column(db.Text, nullable=False, default="")
    sizing_method = db.Column(db.String(20), nullable=False, default="")
    currency = db.Column(db.String(10), nullable=False, default="USD")
    bottom_up_currency = db.Column(db.String(10), nullable=False, default="USD")
    top_down_currency = db.Column(db.String(10), nullable=False, default="USD")
    bottom_up_customers = db.Column(db.String(40), nullable=False, default="")
    bottom_up_annual_spend = db.Column(db.String(40), nullable=False, default="")
    bottom_up_serviceable_percentage = db.Column(db.String(40), nullable=False, default="")
    bottom_up_obtainable_percentage = db.Column(db.String(40), nullable=False, default="")
    top_down_market_size = db.Column(db.String(40), nullable=False, default="")
    top_down_serviceable_percentage = db.Column(db.String(40), nullable=False, default="")
    top_down_obtainable_percentage = db.Column(db.String(40), nullable=False, default="")
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    idea = db.relationship("StartupIdea", back_populates="market_analysis")


class MarketPersona(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    idea_id = db.Column(
        db.Integer,
        db.ForeignKey("startup_idea.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(150), nullable=False)
    segment = db.Column(db.String(250), nullable=False)
    demographics = db.Column(db.String(300), nullable=False, default="")
    location = db.Column(db.String(250), nullable=False, default="")
    needs_pain_points = db.Column(db.Text, nullable=False, default="")
    alternatives = db.Column(db.Text, nullable=False, default="")
    buying_motivations = db.Column(db.Text, nullable=False, default="")
    adoption_barriers = db.Column(db.Text, nullable=False, default="")
    supporting_evidence = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    idea = db.relationship("StartupIdea", back_populates="market_personas")


class MarketAssumption(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    idea_id = db.Column(
        db.Integer,
        db.ForeignKey("startup_idea.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    statement = db.Column(db.String(500), nullable=False)
    importance = db.Column(db.String(20), nullable=False)
    confidence = db.Column(db.String(20), nullable=False)
    evidence = db.Column(db.Text, nullable=False, default="")
    validation_status = db.Column(db.String(30), nullable=False)
    next_action = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )

    idea = db.relationship("StartupIdea", back_populates="market_assumptions")


class FinancialPlan(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    idea_id = db.Column(
        db.Integer,
        db.ForeignKey("startup_idea.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    value_proposition = db.Column(db.Text, nullable=False, default="")
    target_customer = db.Column(db.Text, nullable=False, default="")
    customer_problem = db.Column(db.Text, nullable=False, default="")
    revenue_model = db.Column(db.String(40), nullable=False, default="")
    sales_channels = db.Column(db.Text, nullable=False, default="")
    acquisition_approach = db.Column(db.Text, nullable=False, default="")
    key_activities = db.Column(db.Text, nullable=False, default="")
    key_resources = db.Column(db.Text, nullable=False, default="")
    key_partners = db.Column(db.Text, nullable=False, default="")
    main_cost_drivers = db.Column(db.Text, nullable=False, default="")
    currency = db.Column(db.String(10), nullable=False, default="USD")
    pricing_currency = db.Column(db.String(10), nullable=False, default="USD")
    projection_currency = db.Column(db.String(10), nullable=False, default="USD")
    product_name = db.Column(db.String(150), nullable=False, default="")
    pricing_model = db.Column(db.String(40), nullable=False, default="")
    proposed_price = db.Column(db.String(40), nullable=False, default="")
    billing_frequency = db.Column(db.String(20), nullable=False, default="")
    expected_customers = db.Column(db.String(40), nullable=False, default="")
    purchases_per_customer = db.Column(db.String(40), nullable=False, default="")
    discount_percent = db.Column(db.String(40), nullable=False, default="")
    pricing_variable_cost = db.Column(db.String(40), nullable=False, default="")
    starting_customers = db.Column(db.String(40), nullable=False, default="")
    new_customers_per_month = db.Column(db.String(40), nullable=False, default="")
    monthly_churn_percent = db.Column(db.String(40), nullable=False, default="")
    average_revenue_per_customer = db.Column(db.String(40), nullable=False, default="")
    variable_cost_per_customer = db.Column(db.String(40), nullable=False, default="")
    monthly_fixed_costs = db.Column(db.String(40), nullable=False, default="")
    initial_startup_costs = db.Column(db.String(40), nullable=False, default="")
    starting_cash = db.Column(db.String(40), nullable=False, default="")
    projection_months = db.Column(db.Integer, nullable=False, default=12)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    idea = db.relationship("StartupIdea", back_populates="financial_plan")


class FinancialExpense(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    idea_id = db.Column(
        db.Integer,
        db.ForeignKey("startup_idea.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(40), nullable=False)
    amount = db.Column(db.String(40), nullable=False)
    currency = db.Column(db.String(10), nullable=False, default="USD")
    frequency = db.Column(db.String(20), nullable=False)
    notes = db.Column(db.Text, nullable=False, default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )
    idea = db.relationship("StartupIdea", back_populates="financial_expenses")


class MentorConversation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    idea_id = db.Column(
        db.Integer,
        db.ForeignKey("startup_idea.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    title = db.Column(db.String(120), nullable=False, default="New conversation")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )
    idea = db.relationship("StartupIdea", back_populates="mentor_conversations")
    user = db.relationship("User", back_populates="mentor_conversations")
    messages = db.relationship(
        "MentorMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="MentorMessage.created_at",
    )


class MentorMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    conversation_id = db.Column(
        db.Integer,
        db.ForeignKey("mentor_conversation.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = db.Column(db.String(20), nullable=False)
    content = db.Column(db.Text, nullable=False)
    source = db.Column(db.String(20), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    conversation = db.relationship("MentorConversation", back_populates="messages")


def migrate_assessment_columns():
    """Add optional assessment inputs without replacing an existing SQLite database."""
    table_name = StartupIdea.__tablename__
    existing_columns = {
        column["name"] for column in inspect(db.engine).get_columns(table_name)
    }

    with db.engine.begin() as connection:
        for column_name in ("validation_evidence", "business_model"):
            if column_name not in existing_columns:
                connection.execute(
                    text(
                        f'ALTER TABLE "{table_name}" '
                        f'ADD COLUMN "{column_name}" TEXT NOT NULL DEFAULT \'\''
                    )
                )


def migrate_market_research_columns():
    """Add calculator currency columns without replacing an existing database."""
    table_name = MarketResearchAnalysis.__tablename__
    if not inspect(db.engine).has_table(table_name):
        return
    existing_columns = {
        column["name"] for column in inspect(db.engine).get_columns(table_name)
    }
    with db.engine.begin() as connection:
        for column_name in ("bottom_up_currency", "top_down_currency"):
            if column_name not in existing_columns:
                connection.execute(
                    text(
                        f'ALTER TABLE "{table_name}" '
                        f'ADD COLUMN "{column_name}" VARCHAR(10) NOT NULL DEFAULT \'USD\''
                    )
                )


def migrate_financial_planner_columns():
    """Add separate financial currencies without modifying saved plans."""
    table_name = FinancialPlan.__tablename__
    if not inspect(db.engine).has_table(table_name):
        return
    existing_columns = {
        column["name"] for column in inspect(db.engine).get_columns(table_name)
    }
    with db.engine.begin() as connection:
        for column_name in ("pricing_currency", "projection_currency"):
            if column_name not in existing_columns:
                connection.execute(
                    text(
                        f'ALTER TABLE "{table_name}" '
                        f'ADD COLUMN "{column_name}" VARCHAR(10) NOT NULL DEFAULT \'USD\''
                    )
                )

    expense_table = FinancialExpense.__tablename__
    if inspect(db.engine).has_table(expense_table):
        expense_columns = {
            column["name"] for column in inspect(db.engine).get_columns(expense_table)
        }
        if "currency" not in expense_columns:
            with db.engine.begin() as connection:
                connection.execute(
                    text(
                        f'ALTER TABLE "{expense_table}" '
                        "ADD COLUMN currency VARCHAR(10) NOT NULL DEFAULT 'USD'"
                    )
                )


def migrate_user_ownership_columns():
    """Add nullable owner columns without dropping or rewriting existing records."""
    ownership_columns = {
        "startup_idea": ("owner_id", "INTEGER REFERENCES user(id)"),
        "mentor_conversation": ("user_id", "INTEGER REFERENCES user(id)"),
    }
    with db.engine.begin() as connection:
        inspector = inspect(connection)
        for table_name, (column_name, column_type) in ownership_columns.items():
            if not inspector.has_table(table_name):
                continue
            existing_columns = {
                column["name"] for column in inspector.get_columns(table_name)
            }
            if column_name not in existing_columns:
                connection.execute(
                    text(
                        f'ALTER TABLE "{table_name}" ADD COLUMN '
                        f'"{column_name}" {column_type}'
                    )
                )
                inspector.clear_cache()
            connection.execute(
                text(
                    f'CREATE INDEX IF NOT EXISTS "ix_{table_name}_{column_name}" '
                    f'ON "{table_name}" ("{column_name}")'
                )
            )


def _legacy_unowned_count():
    idea_count = StartupIdea.query.filter(StartupIdea.owner_id.is_(None)).count()
    conversation_count = MentorConversation.query.filter(
        MentorConversation.user_id.is_(None)
    ).count()
    return idea_count + conversation_count


def _claim_legacy_records(user):
    """Assign pre-account records only to the explicitly configured legacy owner."""
    StartupIdea.query.filter(StartupIdea.owner_id.is_(None)).update(
        {StartupIdea.owner_id: user.id},
        synchronize_session=False,
    )
    MentorConversation.query.filter(MentorConversation.user_id.is_(None)).update(
        {MentorConversation.user_id: user.id},
        synchronize_session=False,
    )


def _normalize_email(value):
    return value.strip().casefold()


def _valid_email(value):
    return bool(
        len(value) <= 254
        and re.fullmatch(r"[^@\s]{1,64}@[^@\s.]+(?:\.[^@\s.]+)+", value)
    )


_auth_attempts = defaultdict(deque)
_auth_rate_checks = 0


def _allow_auth_attempt(bucket, maximum, window_seconds):
    global _auth_rate_checks
    now = time.monotonic()
    key = (bucket, request.remote_addr or "unknown")
    attempts = _auth_attempts[key]
    while attempts and now - attempts[0] >= window_seconds:
        attempts.popleft()
    if len(attempts) >= maximum:
        return False
    attempts.append(now)
    _auth_rate_checks += 1
    if _auth_rate_checks % 100 == 0:
        expired = [
            stored_key
            for stored_key, stored_attempts in _auth_attempts.items()
            if not stored_attempts or now - stored_attempts[-1] >= 3600
        ]
        for stored_key in expired:
            _auth_attempts.pop(stored_key, None)
    return True


def _clear_login_attempts():
    _auth_attempts.pop(("login", request.remote_addr or "unknown"), None)


def _safe_next_url(target):
    if not target:
        return None
    parsed = urlsplit(target)
    if (
        parsed.scheme
        or parsed.netloc
        or "\\" in target
        or any(ord(character) < 32 for character in target)
        or not parsed.path.startswith("/")
        or parsed.path.startswith("//")
    ):
        return None
    return target


def _owned_idea_or_404(idea_id):
    return StartupIdea.query.filter_by(
        id=idea_id,
        owner_id=current_user.id,
    ).first_or_404()


def _parse_form_date(form, field_name, label, errors):
    value = form.get(field_name, "").strip()
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        errors.append(f"Enter a valid {label}.")
        return None


def _parse_optional_budget(form, field_name, label, errors):
    value = form.get(field_name, "").strip()
    if not value:
        return None
    try:
        amount = Decimal(value)
    except InvalidOperation:
        errors.append(f"{label} must be a valid amount.")
        return None
    if not amount.is_finite() or amount < 0 or amount > Decimal("9999999999.99"):
        errors.append(f"{label} must be between 0 and 9,999,999,999.99.")
        return None
    return amount.quantize(Decimal("0.01"))


def _report_records(query, label, coverage_notes):
    records = query.limit(201).all()
    if len(records) > 200:
        coverage_notes.append(
            f"Only the first 200 saved {label} are included because of the report size limit."
        )
    return records[:200]


def _build_saved_report(idea_id, report_type):
    if report_type not in REPORT_TYPES:
        abort(404)
    idea = _owned_idea_or_404(idea_id)
    related = {"coverage_notes": []}
    included_types = (
        {"assessment", "validation", "evidence", "competitors", "market", "financial"}
        if report_type == "dossier"
        else {report_type}
    )

    if "validation" in included_types:
        plan = ValidationPlan.query.filter_by(idea_id=idea.id).first()
        if plan:
            related["validation_activities"] = _report_records(
                ValidationActivity.query.filter_by(plan_id=plan.id).order_by(
                    ValidationActivity.created_at.desc()
                ),
                "validation activities",
                related["coverage_notes"],
            )

    if "evidence" in included_types:
        related["idea_assumptions"] = _report_records(
            IdeaAssumption.query.filter_by(idea_id=idea.id).order_by(
                IdeaAssumption.updated_at.desc()
            ),
            "tracked assumptions",
            related["coverage_notes"],
        )
        related["experiments"] = _report_records(
            ValidationExperiment.query.filter_by(idea_id=idea.id).order_by(
                ValidationExperiment.created_at.desc()
            ),
            "validation experiments",
            related["coverage_notes"],
        )
        related["experiment_evidence"] = _report_records(
            ExperimentEvidence.query.join(ValidationExperiment).filter(
                ValidationExperiment.idea_id == idea.id
            ).order_by(ExperimentEvidence.recorded_at.desc()),
            "experiment evidence records",
            related["coverage_notes"],
        )

    if "competitors" in included_types:
        related["competitors"] = _report_records(
            Competitor.query.filter_by(idea_id=idea.id).order_by(Competitor.name),
            "competitors",
            related["coverage_notes"],
        )
        related["research_notes"] = _report_records(
            CompetitorResearch.query.filter_by(idea_id=idea.id).order_by(
                CompetitorResearch.added_at.desc()
            ),
            "competitor research notes",
            related["coverage_notes"],
        )

    if "market" in included_types:
        related["market_personas"] = _report_records(
            MarketPersona.query.filter_by(idea_id=idea.id).order_by(MarketPersona.name),
            "market personas",
            related["coverage_notes"],
        )
        related["market_assumptions"] = _report_records(
            MarketAssumption.query.filter_by(idea_id=idea.id).order_by(
                MarketAssumption.created_at.desc()
            ),
            "market assumptions",
            related["coverage_notes"],
        )

    if "financial" in included_types:
        related["financial_expenses"] = _report_records(
            FinancialExpense.query.filter_by(idea_id=idea.id).order_by(
                FinancialExpense.name
            ),
            "financial expenses",
            related["coverage_notes"],
        )

    return idea, build_report(
        idea,
        report_type,
        assess_idea(idea),
        related=related,
    )


def _load_saved_kit(plan):
    return {
        "interviews": json.loads(plan.interview_json),
        "survey": json.loads(plan.survey_json),
        "experiments": json.loads(plan.experiment_json),
    }


def _save_validation_kit(idea):
    kit = generate_validation_kit(idea)
    plan = ValidationPlan.query.filter_by(idea_id=idea.id).first()
    if plan is None:
        plan = ValidationPlan(
            idea_id=idea.id,
            interview_json=json.dumps(kit["interviews"], ensure_ascii=False),
            survey_json=json.dumps(kit["survey"], ensure_ascii=False),
            experiment_json=json.dumps(kit["experiments"], ensure_ascii=False),
        )
        db.session.add(plan)
        db.session.flush()
    else:
        plan.interview_json = json.dumps(kit["interviews"], ensure_ascii=False)
        plan.survey_json = json.dumps(kit["survey"], ensure_ascii=False)
        plan.experiment_json = json.dumps(kit["experiments"], ensure_ascii=False)

    for index, experiment in enumerate(kit["experiments"], start=1):
        source_key = f"experiment-{index}"
        activity = ValidationActivity.query.filter_by(
            plan_id=plan.id,
            source_key=source_key,
        ).first()
        details = "\n".join(
            [
                f"Objective: {experiment['objective']}",
                f"Instructions: {experiment['instructions']}",
                f"Suggested time: {experiment['time']}",
                f"Relative cost: {experiment['cost']}",
                f"Evidence to collect: {experiment['evidence']}",
                f"Suggested success criterion: {experiment['criterion']}",
            ]
        )
        if activity is None:
            db.session.add(
                ValidationActivity(
                    plan_id=plan.id,
                    activity_type="experiment",
                    source_key=source_key,
                    title=experiment["title"],
                    details=details,
                )
            )
        else:
            activity.title = experiment["title"]
            activity.details = details

    db.session.commit()
    return plan


def _valid_optional_url(value):
    value = value.strip()
    if not value:
        return True
    try:
        parsed = urlsplit(value)
        port = parsed.port
        return (
            parsed.scheme.casefold() in {"http", "https"}
            and bool(parsed.hostname)
            and (port is None or 1 <= port <= 65535)
            and parsed.username is None
            and parsed.password is None
            and len(value) <= 500
            and not any(ord(character) < 32 for character in value)
        )
    except ValueError:
        return False


def _get_or_create_market_analysis(idea):
    analysis = MarketResearchAnalysis.query.filter_by(idea_id=idea.id).first()
    if analysis is None:
        analysis = MarketResearchAnalysis(idea_id=idea.id)
        db.session.add(analysis)
        db.session.flush()
    return analysis


def _market_calculation(analysis, method):
    if analysis is None:
        return None
    if method == "bottom_up":
        values = (
            analysis.bottom_up_customers,
            analysis.bottom_up_annual_spend,
            analysis.bottom_up_serviceable_percentage,
            analysis.bottom_up_obtainable_percentage,
        )
        if not all(value != "" for value in values):
            return None
        return calculate_bottom_up(*values)
    values = (
        analysis.top_down_market_size,
        analysis.top_down_serviceable_percentage,
        analysis.top_down_obtainable_percentage,
    )
    if not all(value != "" for value in values):
        return None
    return calculate_top_down(*values)


def _market_page(
    idea,
    analysis_form=None,
    sizing_form=None,
    persona_form=None,
    assumption_form=None,
    editing_persona=None,
    editing_assumption=None,
):
    analysis = MarketResearchAnalysis.query.filter_by(idea_id=idea.id).first()
    sizing = {
        "bottom_up_currency": (
            analysis.bottom_up_currency if analysis else "USD"
        ),
        "top_down_currency": (
            analysis.top_down_currency if analysis else "USD"
        ),
        "bottom_up_customers": analysis.bottom_up_customers if analysis else "",
        "bottom_up_annual_spend": analysis.bottom_up_annual_spend if analysis else "",
        "bottom_up_serviceable_percentage": analysis.bottom_up_serviceable_percentage if analysis else "",
        "bottom_up_obtainable_percentage": analysis.bottom_up_obtainable_percentage if analysis else "",
        "top_down_market_size": analysis.top_down_market_size if analysis else "",
        "top_down_serviceable_percentage": analysis.top_down_serviceable_percentage if analysis else "",
        "top_down_obtainable_percentage": analysis.top_down_obtainable_percentage if analysis else "",
        "sizing_method": analysis.sizing_method if analysis else "",
    }
    if sizing_form:
        sizing.update(sizing_form)
    saved_calculations = {}
    for method in ("bottom_up", "top_down"):
        calculation = _market_calculation(analysis, method)
        if calculation is not None:
            calculation["currency"] = (
                sizing["bottom_up_currency"]
                if method == "bottom_up"
                else sizing["top_down_currency"]
            )
            saved_calculations[method] = calculation

    return render_template(
        "market_research.html",
        idea=idea,
        analysis=analysis,
        analysis_form=analysis_form or {},
        sizing=sizing,
        saved_calculations=saved_calculations,
        personas=idea.market_personas,
        assumptions=idea.market_assumptions,
        persona_form=persona_form or {},
        assumption_form=assumption_form or {},
        editing_persona=editing_persona,
        editing_assumption=editing_assumption,
        recommendations=generate_market_recommendations(idea),
    )


FINANCIAL_MODEL_FIELDS = (
    "value_proposition", "target_customer", "customer_problem", "revenue_model",
    "sales_channels", "acquisition_approach", "key_activities", "key_resources",
    "key_partners", "main_cost_drivers",
)
FINANCIAL_NUMERIC_FIELDS = (
    "proposed_price", "expected_customers", "purchases_per_customer",
    "discount_percent", "pricing_variable_cost", "starting_customers",
    "new_customers_per_month", "monthly_churn_percent",
    "average_revenue_per_customer", "variable_cost_per_customer",
    "monthly_fixed_costs", "initial_startup_costs", "starting_cash",
)


def _financial_page(idea, forms=None, editing_expense=None):
    plan = FinancialPlan.query.filter_by(idea_id=idea.id).first()
    values = {field: getattr(plan, field) if plan else "" for field in (
        *FINANCIAL_MODEL_FIELDS,
        "currency", "pricing_currency", "projection_currency",
        "product_name", "pricing_model", "proposed_price",
        "billing_frequency", "expected_customers", "purchases_per_customer",
        "discount_percent", "pricing_variable_cost", "starting_customers",
        "new_customers_per_month", "monthly_churn_percent",
        "average_revenue_per_customer", "variable_cost_per_customer",
        "monthly_fixed_costs", "initial_startup_costs", "starting_cash",
        "projection_months",
    )}
    if not plan:
        values.update({
            "currency": "USD",
            "pricing_currency": "USD",
            "projection_currency": "USD",
            "projection_months": 12,
        })
    if forms:
        values.update(forms)

    pricing = None
    break_even = None
    projection = []
    warnings = []
    if plan is None:
        warnings.append("No financial plan has been saved for this idea yet.")
    pricing_fields = (
        "product_name", "pricing_model", "proposed_price", "billing_frequency",
        "expected_customers", "purchases_per_customer", "discount_percent",
        "pricing_variable_cost",
    )
    if all(str(values.get(field, "")).strip() for field in pricing_fields):
        try:
            pricing = calculate_pricing(
                values["proposed_price"],
                values["expected_customers"],
                values["purchases_per_customer"],
                values["discount_percent"],
                values["pricing_variable_cost"],
            )
        except FinancialInputError as error:
            warnings.append(str(error))
    elif plan and not all(str(values.get(field, "")).strip() for field in pricing_fields):
        warnings.append("Pricing estimates are incomplete; fill the pricing assumptions to calculate revenue and contribution.")
    if pricing and pricing["contribution"] <= 0:
        warnings.append("Entered pricing assumptions produce zero or negative contribution after variable costs.")
    if pricing and financial_amount(values["expected_customers"], "Expected customers") == 0:
        warnings.append("Expected customer count is zero, so the pricing revenue estimate is zero.")

    projection_fields = (
        "starting_customers", "new_customers_per_month", "monthly_churn_percent",
        "average_revenue_per_customer", "variable_cost_per_customer",
        "monthly_fixed_costs", "initial_startup_costs", "starting_cash",
    )
    if all(str(values.get(field, "")).strip() for field in projection_fields):
        try:
            projection = project_months(
                values["starting_customers"],
                values["new_customers_per_month"],
                values["monthly_churn_percent"],
                values["average_revenue_per_customer"],
                values["variable_cost_per_customer"],
                values["monthly_fixed_costs"],
                values["initial_startup_costs"],
                values["starting_cash"],
                int(values["projection_months"]),
            )
        except (FinancialInputError, ValueError) as error:
            warnings.append(str(error))
    elif plan and not all(str(values.get(field, "")).strip() for field in projection_fields):
        warnings.append("Projection assumptions are incomplete; fill the monthly inputs to see cash-flow estimates.")
    if projection and projection[0]["net_result"] < 0:
        warnings.append("The first projected month has a negative net result under the current assumptions.")
    if projection and financial_amount(values["monthly_fixed_costs"], "Monthly fixed costs") == 0:
        warnings.append("Monthly fixed costs are zero; check whether recurring operating expenses are missing.")

    if values.get("proposed_price") and values.get("pricing_variable_cost") and values.get("monthly_fixed_costs"):
        try:
            price_for_month = financial_amount(values["proposed_price"], "Proposed price")
            variable_for_month = financial_amount(
                values["pricing_variable_cost"], "Variable cost per sale"
            )
            if values.get("billing_frequency") == "Annual":
                price_for_month /= 12
                variable_for_month /= 12
            break_even = calculate_break_even(
                str(price_for_month),
                str(variable_for_month),
                values["monthly_fixed_costs"],
            )
        except FinancialInputError as error:
            warnings.append(str(error))

    expenses = idea.financial_expenses
    expense_totals = {}
    for expense in expenses:
        expense_amount = financial_amount(expense.amount, "Expense amount")
        totals = expense_totals.setdefault(
            expense.currency,
            {
                "currency": expense.currency,
                "monthly": financial_money(0),
                "annual": financial_money(0),
                "one_time": financial_money(0),
            },
        )
        if expense.frequency == "Monthly":
            totals["monthly"] += expense_amount
            totals["annual"] += expense_amount * 12
        elif expense.frequency == "Annual":
            totals["monthly"] += expense_amount / 12
            totals["annual"] += expense_amount
        else:
            totals["one_time"] += expense_amount
    for totals in expense_totals.values():
        for key in ("monthly", "annual", "one_time"):
            totals[key] = financial_money(totals[key])

    return render_template(
        "financial_planner.html",
        idea=idea,
        plan=plan,
        values=values,
        expenses=expenses,
        editing_expense=editing_expense,
        pricing=pricing,
        break_even=break_even,
        projection=projection,
        warnings=warnings,
        expense_totals=list(expense_totals.values()),
    )


def _mentor_context(idea):
    if idea is None:
        return {}
    assessment = assess_idea(idea)
    context = {
        "idea": {
            "name": idea.name[:150],
            "description": idea.description[:1200],
            "target_customer": idea.target_customer[:250],
            "problem": idea.problem[:1200],
            "solution": idea.solution[:1200],
        },
        "assessment": {
            "score": assessment.get("score"),
            "summary": str(assessment.get("summary", ""))[:500],
            "strengths": [
                {
                    "title": str(item.get("title", ""))[:120],
                    "detail": str(item.get("detail", ""))[:250],
                }
                for item in assessment.get("strengths", [])[:3]
            ],
            "risks": [
                {
                    "title": str(item.get("title", ""))[:120],
                    "detail": str(item.get("detail", ""))[:250],
                }
                for item in assessment.get("risks", [])[:3]
            ],
        },
        "validation": [],
        "competitors": [],
        "market": {},
        "financial_plan": {},
    }
    validation_plan = ValidationPlan.query.filter_by(idea_id=idea.id).first()
    if validation_plan:
        context["validation"] = [
            {
                "type": activity.activity_type,
                "title": activity.title[:140],
                "status": activity.status,
                "observations": activity.observations[:300],
                "outcome": activity.outcome[:200],
            }
            for activity in validation_plan.activities[:5]
        ]
    context["competitors"] = [
        {
            "name": competitor.name[:120],
            "description": competitor.description[:250],
            "features": competitor.features[:250],
            "pricing": competitor.pricing[:120],
            "strengths": competitor.strengths[:200],
            "weaknesses": competitor.weaknesses[:200],
            "source_notes": competitor.source_notes[:180],
        }
        for competitor in idea.competitor_records[:5]
    ]
    market = MarketResearchAnalysis.query.filter_by(idea_id=idea.id).first()
    if market:
        context["market"] = {
            "target_market": market.target_market[:400],
            "customer_segments": market.customer_segments[:350],
            "problem_frequency": market.problem_frequency[:200],
            "problem_severity": market.problem_severity[:200],
            "risks_uncertainties": market.risks_uncertainties[:300],
            "sizing_method": market.sizing_method,
            "currency": market.currency,
            "user_entered_tam": market.top_down_market_size[:40],
            "assumptions": [
                {
                    "statement": item.statement[:180],
                    "importance": item.importance,
                    "confidence": item.confidence,
                    "status": item.validation_status,
                    "evidence": item.evidence[:200],
                }
                for item in idea.market_assumptions[:5]
            ],
        }
    financial = FinancialPlan.query.filter_by(idea_id=idea.id).first()
    if financial:
        context["financial_plan"] = {
            "revenue_model": financial.revenue_model,
            "pricing_model": financial.pricing_model,
            "currency": financial.pricing_currency,
            "proposed_price": financial.proposed_price,
            "billing_frequency": financial.billing_frequency,
            "expected_customers": financial.expected_customers,
            "discount_percent": financial.discount_percent,
            "variable_cost_per_sale": financial.pricing_variable_cost,
            "monthly_fixed_costs": financial.monthly_fixed_costs,
            "monthly_revenue_per_customer": financial.average_revenue_per_customer,
            "starting_cash": financial.starting_cash,
            "starting_customers": financial.starting_customers,
            "new_customers_per_month": financial.new_customers_per_month,
            "projection_months": financial.projection_months,
            "expenses": [
                {
                    "name": item.name[:100],
                    "category": item.category,
                    "amount": item.amount,
                    "currency": item.currency,
                    "frequency": item.frequency,
                }
                for item in idea.financial_expenses[:5]
            ],
        }
    while len(json.dumps(context, ensure_ascii=True)) > 9000:
        if context["competitors"]:
            context["competitors"].pop()
        elif context["validation"]:
            context["validation"].pop()
        elif context["market"].get("assumptions"):
            context["market"]["assumptions"].pop()
        else:
            for section in ("assessment", "financial_plan", "market"):
                context[section] = {}
                break
    return context


_mentor_request_times = defaultdict(deque)
MENTOR_MESSAGES_PER_MINUTE = 12


def _mentor_rate_limited():
    now = time.monotonic()
    requests_for_client = _mentor_request_times[request.remote_addr or "unknown"]
    while requests_for_client and now - requests_for_client[0] >= 60:
        requests_for_client.popleft()
    if len(requests_for_client) >= MENTOR_MESSAGES_PER_MINUTE:
        return True
    requests_for_client.append(now)
    return False


def _competitor_page(
    idea,
    competitor_form=None,
    research_form=None,
    editing=None,
    research_edit=None,
):
    selected_ids = request.args.getlist("compare", type=int)
    selected_ids = list(dict.fromkeys(selected_ids))[:6]
    selected_competitors = [
        competitor
        for competitor in idea.competitor_records
        if competitor.id in selected_ids
    ]
    comparison = (
        analyze_differentiation(idea, selected_competitors)
        if selected_competitors
        else None
    )
    return render_template(
        "competitors.html",
        idea=idea,
        competitors=idea.competitor_records,
        research_notes=idea.research_notes,
        editing=editing,
        competitor_form=competitor_form or {},
        research_form=research_form or {},
        research_edit=research_edit,
        selected_ids=[item.id for item in selected_competitors],
        comparison=selected_competitors,
        differentiation=comparison,
    )


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    if request.method == "POST":
        if not _allow_auth_attempt("register", 5, 3600):
            flash("Too many registration attempts. Please wait before trying again.", "error")
            return render_template("register.html", form_data=request.form), 429

        name = request.form.get("name", "").strip()
        email = _normalize_email(request.form.get("email", ""))
        password = request.form.get("password", "")
        confirmation = request.form.get("password_confirmation", "")
        errors = []
        if not name or len(name) > 120:
            errors.append("Enter your name (120 characters maximum).")
        if not _valid_email(email):
            errors.append("Enter a valid email address (254 characters maximum).")
        if len(password) < 12:
            errors.append("Use a password with at least 12 characters.")
        if len(password) > 256:
            errors.append("Password must be 256 characters or fewer.")
        if password != confirmation:
            errors.append("The password confirmation does not match.")
        if User.query.filter_by(email=email).first() is not None:
            errors.append("An account with that email already exists. Sign in instead.")

        legacy_count = _legacy_unowned_count()
        configured_owner_email = _normalize_email(
            os.getenv("LEGACY_OWNER_EMAIL", "")
        )
        if legacy_count and not configured_owner_email:
            errors.append(
                "Existing pre-account records need an initial owner. Set "
                "LEGACY_OWNER_EMAIL in .env to the email of the person who should "
                "own them, then register with that same email."
            )
        elif legacy_count and email != configured_owner_email:
            errors.append(
                "An initial owner must claim the existing workspace before other "
                "accounts can register. Use the configured legacy owner email."
            )
        if errors:
            for message in errors:
                flash(message, "error")
            return render_template(
                "register.html",
                form_data={"name": name, "email": email},
            ), 400

        user = User(name=name, email=email)
        user.set_password(password)
        db.session.add(user)
        try:
            db.session.flush()
        except IntegrityError:
            db.session.rollback()
            if User.query.filter_by(email=email).first() is not None:
                flash("An account with that email already exists. Sign in instead.", "error")
                return render_template(
                    "register.html",
                    form_data={"name": name, "email": email},
                ), 400
            raise
        if legacy_count:
            _claim_legacy_records(user)
        db.session.commit()
        session.clear()
        login_user(user, remember=False, fresh=True)
        session.permanent = True
        flash("Your account is ready. Welcome to StartupCompass AI.", "success")
        return redirect(_safe_next_url(request.form.get("next")) or url_for("dashboard"))

    return render_template("register.html", form_data={})


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))
    next_url = _safe_next_url(request.values.get("next"))
    if request.method == "POST":
        email = _normalize_email(request.form.get("email", ""))
        password = request.form.get("password", "")
        if not _allow_auth_attempt("login", 8, 900):
            flash("Too many sign-in attempts. Wait 15 minutes and try again.", "error")
            return render_template("login.html", next_url=next_url), 429
        user = User.query.filter_by(email=email).first() if _valid_email(email) else None
        if user is None or not user.check_password(password):
            flash("Email or password was not recognized.", "error")
            return render_template("login.html", next_url=next_url), 401
        _clear_login_attempts()
        session.clear()
        login_user(user, remember=False, fresh=True)
        session.permanent = True
        return redirect(next_url or url_for("dashboard"))
    return render_template("login.html", next_url=next_url)


@app.post("/logout")
def logout():
    logout_user()
    session.clear()
    flash("You have signed out.", "success")
    return redirect(url_for("home"))


@app.route("/account", methods=["GET", "POST"])
def account():
    if request.method == "GET":
        return render_template("account.html", user=current_user)

    action = request.form.get("action", "").strip()
    if action == "update_name":
        name = request.form.get("name", "").strip()
        if not name or len(name) > 120:
            flash("Enter your name (120 characters maximum).", "error")
            return render_template("account.html", user=current_user), 400
        current_user.name = name
        db.session.commit()
        flash("Your account name was updated.", "success")
        return redirect(url_for("account"))

    if action == "change_password":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirmation = request.form.get("password_confirmation", "")
        errors = []
        if not current_user.check_password(current_password):
            errors.append("Current password was not recognized.")
        if len(new_password) < 12:
            errors.append("Use a new password with at least 12 characters.")
        if len(new_password) > 256:
            errors.append("New password must be 256 characters or fewer.")
        if new_password != confirmation:
            errors.append("The new password confirmation does not match.")
        if errors:
            for message in errors:
                flash(message, "error")
            return render_template("account.html", user=current_user), 400
        current_user.set_password(new_password)
        current_user.session_token = secrets.token_urlsafe(32)
        db.session.commit()
        logout_user()
        session.clear()
        flash("Password changed. Sign in again with your new password.", "success")
        return redirect(url_for("login"))

    if action == "delete_account":
        password = request.form.get("password", "")
        confirmation = request.form.get("confirm_delete", "")
        if not current_user.check_password(password):
            flash("Password was not recognized; the account was not deleted.", "error")
            return render_template("account.html", user=current_user), 400
        if confirmation != "DELETE":
            flash('Type DELETE exactly to confirm permanent account removal.', "error")
            return render_template("account.html", user=current_user), 400
        user = current_user._get_current_object()
        db.session.delete(user)
        db.session.commit()
        logout_user()
        session.clear()
        flash(
            "Your account and its ideas, research, validation records, financial "
            "plans, competitors, and mentor conversations were deleted.",
            "success",
        )
        return redirect(url_for("home"))

    flash("Choose a valid account action.", "error")
    return redirect(url_for("account"))


@app.route("/")
def home():
    recent_ideas = []
    if current_user.is_authenticated:
        recent_ideas = StartupIdea.query.filter_by(
            owner_id=current_user.id
        ).order_by(StartupIdea.created_at.desc()).limit(3).all()
    return render_template("index.html", recent_ideas=recent_ideas)


@app.route("/analyze", methods=["GET", "POST"])
def analyze():
    if request.method == "POST":
        field_limits = {
            "name": 150,
            "description": 3000,
            "target_customer": 250,
            "problem": 3000,
            "solution": 3000,
            "competitors": 3000,
            "validation_evidence": 3000,
            "business_model": 2000,
        }
        field_minimums = {
            "description": 10,
            "problem": 10,
            "solution": 10,
        }
        fields = {
            key: request.form.get(key, "").strip()
            for key in field_limits
        }
        errors = []

        required = [
            "name",
            "description",
            "target_customer",
            "problem",
            "solution",
        ]

        if not all(fields[key] for key in required):
            errors.append("Please complete all required fields.")

        for field, maximum in field_limits.items():
            if len(fields[field]) > maximum:
                errors.append(
                    f"{field.replace('_', ' ').capitalize()} must be "
                    f"{maximum} characters or fewer."
                )

        for field, minimum in field_minimums.items():
            if fields[field] and len(fields[field]) < minimum:
                errors.append(
                    f"{field.replace('_', ' ').capitalize()} must be "
                    f"at least {minimum} characters."
                )

        if errors:
            for message in errors:
                flash(message, "error")
            return render_template("analyze.html", form_data=fields), 400

        idea = StartupIdea(**fields, owner_id=current_user.id)
        db.session.add(idea)
        db.session.commit()

        return redirect(url_for("results", idea_id=idea.id))

    return render_template("analyze.html", form_data={})


@app.errorhandler(413)
def request_too_large(_error):
    flash("The submission is too large. Shorten the fields and try again.", "error")
    if not current_user.is_authenticated:
        return redirect(url_for("login"))
    return render_template("analyze.html", form_data={}), 413


@app.route("/dashboard")
def dashboard():
    ideas = StartupIdea.query.filter_by(owner_id=current_user.id).order_by(
        StartupIdea.created_at.desc()
    ).all()
    evidence_summaries = {}
    for idea in ideas:
        assessment = assess_idea(idea)
        assumptions = idea.assumptions
        experiments = idea.experiments
        evidence = [
            experiment.evidence
            for experiment in experiments
            if experiment.evidence is not None
        ]
        evidence_summaries[idea.id] = {
            "metrics": dashboard_metrics(assumptions, experiments, evidence),
            "recommendation": recommend_next_actions(
                assessment["score"],
                assumptions,
                experiments,
                evidence,
            )[0],
        }
    return render_template(
        "dashboard.html",
        ideas=ideas,
        evidence_summaries=evidence_summaries,
    )


@app.route("/results/<int:idea_id>")
def results(idea_id):
    idea = _owned_idea_or_404(idea_id)
    assessment = assess_idea(idea)
    evidence = [
        experiment.evidence
        for experiment in idea.experiments
        if experiment.evidence is not None
    ]
    return render_template(
        "results.html",
        idea=idea,
        assessment=assessment,
        evidence_recommendations=recommend_next_actions(
            assessment["score"],
            idea.assumptions,
            idea.experiments,
            evidence,
        ),
        priority_assumptions=sorted(
            (
                assumption
                for assumption in idea.assumptions
                if assumption.status in {"untested", "testing", "inconclusive"}
            ),
            key=lambda assumption: (
                {"high": 0, "medium": 1, "low": 2}.get(
                    assumption.importance, 3
                ),
                assumption.updated_at,
            ),
        )[:3],
    )


@app.route("/reports")
def reports_center():
    ideas = StartupIdea.query.filter_by(owner_id=current_user.id).order_by(
        StartupIdea.created_at.desc()
    ).all()
    selected_idea = None
    selected_idea_value = request.args.get("idea_id", "").strip()
    if selected_idea_value:
        selected_idea_id = request.args.get("idea_id", type=int)
        if selected_idea_id is None:
            abort(404)
        selected_idea = _owned_idea_or_404(selected_idea_id)

    report_type = request.args.get("report_type", "dossier")
    if report_type not in REPORT_TYPES:
        abort(404)

    return render_template(
        "reports.html",
        ideas=ideas,
        selected_idea=selected_idea,
        selected_idea_value=selected_idea_value,
        report_type=report_type,
        report_types=REPORT_TYPES,
    )


@app.route("/reports/<int:idea_id>/<report_type>/preview")
def report_preview(idea_id, report_type):
    try:
        _idea, report = _build_saved_report(idea_id, report_type)
    except ReportTooLargeError:
        return render_template(
            "report_error.html",
            message="This report is too large to preview. Reduce the saved content and try again.",
            return_url=url_for(
                "reports_center",
                idea_id=idea_id,
                report_type=report_type,
            ),
        ), 413
    response = make_response(render_template("report_document.html", report=report))
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def _report_download_name(idea, report_type, extension):
    safe_name = secure_filename(
        f"idea-{idea.id}-{idea.name}-{report_type}-startupcompass"
    )[:100]
    return f"{safe_name or 'startupcompass-report'}.{extension}"


@app.route("/reports/<int:idea_id>/<report_type>/html")
def report_download_html(idea_id, report_type):
    try:
        idea, report = _build_saved_report(idea_id, report_type)
    except ReportTooLargeError:
        flash("This report is too large to export. Reduce the saved content and try again.", "error")
        return redirect(
            url_for(
                "reports_center",
                idea_id=idea_id,
                report_type=report_type,
            )
        )
    response = make_response(render_template("report_document.html", report=report))
    response.headers["Content-Disposition"] = (
        f'attachment; filename="{_report_download_name(idea, report_type, "html")}"'
    )
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.route("/reports/<int:idea_id>/<report_type>/pdf")
def report_download_pdf(idea_id, report_type):
    try:
        idea, report = _build_saved_report(idea_id, report_type)
        pdf_content = render_pdf(report)
    except ReportTooLargeError:
        flash("This report is too large to export. Reduce the saved content and try again.", "error")
        return redirect(
            url_for(
                "reports_center",
                idea_id=idea_id,
                report_type=report_type,
            )
        )
    except ReportExportError:
        app.logger.exception("Startup report PDF generation failed.")
        flash("The PDF could not be generated. Try the HTML export or retry later.", "error")
        return redirect(
            url_for(
                "reports_center",
                idea_id=idea_id,
                report_type=report_type,
            )
        )

    response = make_response(pdf_content)
    response.headers["Content-Type"] = "application/pdf"
    response.headers["Content-Disposition"] = (
        f'attachment; filename="{_report_download_name(idea, report_type, "pdf")}"'
    )
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.route("/competitors", defaults={"idea_id": None}, methods=["GET", "POST"])
@app.route("/competitors/<int:idea_id>", methods=["GET", "POST"])
def competitor_intelligence(idea_id):
    if idea_id is None:
        idea_id = request.args.get("idea_id", type=int)
        if idea_id is None:
            idea_id = db.session.query(StartupIdea.id).filter_by(
                owner_id=current_user.id
            ).order_by(
                StartupIdea.created_at.desc()
            ).scalar()
        if idea_id is None:
            return render_template(
                "competitors.html",
                idea=None,
                competitors=[],
                research_notes=[],
                editing=None,
                research_edit=None,
                competitor_form={},
                research_form={},
                selected_ids=[],
                comparison=[],
                differentiation=None,
            )
    idea = _owned_idea_or_404(idea_id)
    editing = None
    research_edit = None
    competitor_form = {}
    research_form = {}

    if request.method == "GET":
        edit_id = request.args.get("edit", type=int)
        if edit_id:
            editing = Competitor.query.filter_by(
                id=edit_id,
                idea_id=idea.id,
            ).first_or_404()
        research_id = request.args.get("edit_research", type=int)
        if research_id:
            research_edit = CompetitorResearch.query.filter_by(
                id=research_id,
                idea_id=idea.id,
            ).first_or_404()
        return _competitor_page(
            idea,
            editing=editing,
            research_edit=research_edit,
        )

    action = request.form.get("action", "").strip()
    if action == "save_competitor":
        form_id = request.form.get("competitor_id", type=int)
        if form_id:
            editing = Competitor.query.filter_by(
                id=form_id,
                idea_id=idea.id,
            ).first_or_404()
    elif action == "save_research":
        research_id = request.form.get("research_id", type=int)
        if research_id:
            research_edit = CompetitorResearch.query.filter_by(
                id=research_id,
                idea_id=idea.id,
            ).first_or_404()

    if action == "save_competitor":
        competitor_form = {
            field: request.form.get(field, "").strip()
            for field in (
                "name", "website_url", "description", "target_customers",
                "main_problem", "features", "pricing", "strengths",
                "weaknesses", "source_notes",
            )
        }
        limits = {
            "name": 150, "website_url": 500, "description": 3000,
            "target_customers": 500, "main_problem": 2000, "features": 2000,
            "pricing": 500, "strengths": 2000, "weaknesses": 2000,
            "source_notes": 2000,
        }
        errors = []
        if not competitor_form["name"] or not competitor_form["description"]:
            errors.append("Competitor name and product description are required.")
        for field, maximum in limits.items():
            if len(competitor_form[field]) > maximum:
                errors.append(
                    f"{field.replace('_', ' ').capitalize()} must be "
                    f"{maximum} characters or fewer."
                )
        if not _valid_optional_url(competitor_form["website_url"]):
            errors.append("Enter a valid website URL beginning with http:// or https://.")

        normalized_name = competitor_form["name"].casefold()
        for existing in idea.competitor_records:
            if existing.id != (editing.id if editing else None) and existing.name.casefold() == normalized_name:
                errors.append("A competitor with that name is already saved for this idea.")
                break

        if errors:
            for message in errors:
                flash(message, "error")
            return _competitor_page(
                idea,
                competitor_form=competitor_form,
                editing=editing,
                research_edit=research_edit,
            ), 400

        competitor = editing or Competitor(idea_id=idea.id)
        for field, value in competitor_form.items():
            setattr(competitor, field, value)
        db.session.add(competitor)
        db.session.commit()
        flash(
            "Competitor information updated." if editing else "Competitor saved.",
            "success",
        )
        return redirect(url_for("competitor_intelligence", idea_id=idea.id))

    if action == "delete_competitor":
        competitor_id = request.form.get("competitor_id", type=int)
        competitor = Competitor.query.filter_by(
            id=competitor_id,
            idea_id=idea.id,
        ).first_or_404()
        db.session.delete(competitor)
        db.session.commit()
        flash("Competitor removed from this idea.", "success")
        return redirect(url_for("competitor_intelligence", idea_id=idea.id))

    if action == "save_research":
        research_form = {
            field: request.form.get(field, "").strip()
            for field in ("source_name", "source_url", "notes", "last_verified")
        }
        errors = []
        if not research_form["source_name"] or not research_form["notes"]:
            errors.append("Source name and research notes are required.")
        for field, maximum in {"source_name": 150, "source_url": 500, "notes": 4000}.items():
            if len(research_form[field]) > maximum:
                errors.append(
                    f"{field.replace('_', ' ').capitalize()} must be "
                    f"{maximum} characters or fewer."
                )
        if not _valid_optional_url(research_form["source_url"]):
            errors.append("Enter a valid source URL beginning with http:// or https://.")

        verified_date = None
        if research_form["last_verified"]:
            try:
                verified_date = datetime.strptime(
                    research_form["last_verified"], "%Y-%m-%d"
                ).date()
            except ValueError:
                errors.append("Enter a valid last-verified date.")

        if errors:
            for message in errors:
                flash(message, "error")
            return _competitor_page(
                idea,
                research_form=research_form,
                research_edit=research_edit,
            ), 400

        if research_edit:
            research = research_edit
            research.source_name = research_form["source_name"]
            research.source_url = research_form["source_url"]
            research.notes = research_form["notes"]
            research.last_verified = verified_date
            message = "Research note updated."
        else:
            research = CompetitorResearch(
                idea_id=idea.id,
                source_name=research_form["source_name"],
                source_url=research_form["source_url"],
                notes=research_form["notes"],
                last_verified=verified_date,
            )
            db.session.add(research)
            message = "Research note saved."
        db.session.commit()
        flash(message, "success")
        return redirect(url_for("competitor_intelligence", idea_id=idea.id))

    if action == "delete_research":
        research_id = request.form.get("research_id", type=int)
        research = CompetitorResearch.query.filter_by(
            id=research_id,
            idea_id=idea.id,
        ).first_or_404()
        db.session.delete(research)
        db.session.commit()
        flash("Research note removed.", "success")
        return redirect(url_for("competitor_intelligence", idea_id=idea.id))

    flash("That competitor workspace action is not recognized.", "error")
    return redirect(url_for("competitor_intelligence", idea_id=idea.id))


@app.route("/market-research", defaults={"idea_id": None}, methods=["GET", "POST"])
@app.route("/market-research/<int:idea_id>", methods=["GET", "POST"])
def market_research(idea_id):
    if idea_id is None:
        raw_idea_id = request.args.get("idea_id")
        if raw_idea_id is not None:
            try:
                idea_id = int(raw_idea_id)
            except ValueError:
                abort(404)
            if idea_id <= 0:
                abort(404)
        if idea_id is None:
            idea_id = db.session.query(StartupIdea.id).filter_by(
                owner_id=current_user.id
            ).order_by(
                StartupIdea.created_at.desc()
            ).scalar()
        if idea_id is None:
            return render_template(
                "market_research.html",
                idea=None,
                analysis=None,
                analysis_form={},
                sizing={},
                saved_calculations={},
                personas=[],
                assumptions=[],
                persona_form={},
                assumption_form={},
                editing_persona=None,
                editing_assumption=None,
                recommendations=[],
            )
    idea = _owned_idea_or_404(idea_id)
    editing_persona = None
    editing_assumption = None

    if request.method == "GET":
        persona_id = request.args.get("edit_persona", type=int)
        if persona_id:
            editing_persona = MarketPersona.query.filter_by(
                id=persona_id, idea_id=idea.id
            ).first_or_404()
        assumption_id = request.args.get("edit_assumption", type=int)
        if assumption_id:
            editing_assumption = MarketAssumption.query.filter_by(
                id=assumption_id, idea_id=idea.id
            ).first_or_404()
        return _market_page(
            idea,
            editing_persona=editing_persona,
            editing_assumption=editing_assumption,
        )

    action = request.form.get("action", "").strip()
    analysis_fields = (
        "target_market",
        "customer_segments",
        "problem_frequency",
        "problem_severity",
        "existing_alternatives",
        "potential_differentiators",
        "barriers_to_entry",
        "risks_uncertainties",
        "next_research_steps",
    )

    if action == "save_analysis":
        analysis_form = {
            field: request.form.get(field, "").strip()
            for field in analysis_fields
        }
        limits = {
            "target_market": 3000,
            "customer_segments": 3000,
            "problem_frequency": 2000,
            "problem_severity": 2000,
            "existing_alternatives": 3000,
            "potential_differentiators": 3000,
            "barriers_to_entry": 3000,
            "risks_uncertainties": 3000,
            "next_research_steps": 3000,
        }
        errors = []
        if not analysis_form["target_market"]:
            errors.append("Describe the target market before saving the analysis.")
        for field, maximum in limits.items():
            if len(analysis_form[field]) > maximum:
                errors.append(
                    f"{field.replace('_', ' ').capitalize()} must be "
                    f"{maximum} characters or fewer."
                )
        if errors:
            for message in errors:
                flash(message, "error")
            return _market_page(idea, analysis_form=analysis_form), 400
        analysis = _get_or_create_market_analysis(idea)
        for field, value in analysis_form.items():
            setattr(analysis, field, value)
        db.session.commit()
        flash("Market opportunity analysis saved.", "success")
        return redirect(url_for("market_research", idea_id=idea.id))

    if action in {"calculate_bottom_up", "calculate_top_down"}:
        sizing_form = {
            field: request.form.get(field, "").strip()
            for field in (
                "bottom_up_currency",
                "top_down_currency",
                "bottom_up_customers",
                "bottom_up_annual_spend",
                "bottom_up_serviceable_percentage",
                "bottom_up_obtainable_percentage",
                "top_down_market_size",
                "top_down_serviceable_percentage",
                "top_down_obtainable_percentage",
            )
            if field in request.form
        }
        method = "bottom_up" if action == "calculate_bottom_up" else "top_down"
        currency_field = (
            "bottom_up_currency" if method == "bottom_up" else "top_down_currency"
        )
        errors = []
        allowed_currencies = {"USD", "INR", "GBP", "EUR", "CAD", "AUD"}
        if sizing_form[currency_field] not in allowed_currencies:
            errors.append("Choose a listed currency.")
        try:
            if method == "bottom_up":
                calculate_bottom_up(
                    sizing_form["bottom_up_customers"],
                    sizing_form["bottom_up_annual_spend"],
                    sizing_form["bottom_up_serviceable_percentage"],
                    sizing_form["bottom_up_obtainable_percentage"],
                )
            else:
                calculate_top_down(
                    sizing_form["top_down_market_size"],
                    sizing_form["top_down_serviceable_percentage"],
                    sizing_form["top_down_obtainable_percentage"],
                )
        except MarketInputError as error:
            errors.append(str(error))
        if errors:
            for message in errors:
                flash(message, "error")
            return _market_page(idea, sizing_form=sizing_form), 400

        analysis = _get_or_create_market_analysis(idea)
        analysis.currency = sizing_form[currency_field]
        analysis.sizing_method = method
        setattr(analysis, currency_field, sizing_form[currency_field])
        fields_to_save = (
            (
                "bottom_up_customers",
                "bottom_up_annual_spend",
                "bottom_up_serviceable_percentage",
                "bottom_up_obtainable_percentage",
            )
            if method == "bottom_up"
            else (
                "top_down_market_size",
                "top_down_serviceable_percentage",
                "top_down_obtainable_percentage",
            )
        )
        for field in fields_to_save:
            setattr(analysis, field, sizing_form[field])
        db.session.commit()
        flash(
            f"{method.replace('_', ' ').capitalize()} estimate saved. "
            "All results are based on your assumptions.",
            "success",
        )
        return redirect(url_for("market_research", idea_id=idea.id))

    if action in {"save_persona", "delete_persona"}:
        if action == "delete_persona":
            persona_id = request.form.get("persona_id", type=int)
            persona = MarketPersona.query.filter_by(
                id=persona_id, idea_id=idea.id
            ).first_or_404()
            db.session.delete(persona)
            db.session.commit()
            flash("Customer profile deleted.", "success")
            return redirect(url_for("market_research", idea_id=idea.id))

        persona_id = request.form.get("persona_id", type=int)
        if persona_id:
            editing_persona = MarketPersona.query.filter_by(
                id=persona_id, idea_id=idea.id
            ).first_or_404()
        fields = (
            "name",
            "segment",
            "demographics",
            "location",
            "needs_pain_points",
            "alternatives",
            "buying_motivations",
            "adoption_barriers",
            "supporting_evidence",
        )
        persona_form = {
            field: request.form.get(field, "").strip() for field in fields
        }
        limits = {
            "name": 150,
            "segment": 250,
            "demographics": 300,
            "location": 250,
            "needs_pain_points": 3000,
            "alternatives": 2000,
            "buying_motivations": 2000,
            "adoption_barriers": 2000,
            "supporting_evidence": 3000,
        }
        errors = []
        if not persona_form["name"] or not persona_form["segment"]:
            errors.append("Persona name and customer segment are required.")
        for field, maximum in limits.items():
            if len(persona_form[field]) > maximum:
                errors.append(
                    f"{field.replace('_', ' ').capitalize()} must be "
                    f"{maximum} characters or fewer."
                )
        duplicate = MarketPersona.query.filter(
            MarketPersona.idea_id == idea.id,
            db.func.lower(MarketPersona.name) == persona_form["name"].casefold(),
        ).first()
        if duplicate and (
            editing_persona is None or duplicate.id != editing_persona.id
        ):
            errors.append("A profile with this name already exists for this idea.")
        if errors:
            for message in errors:
                flash(message, "error")
            return _market_page(
                idea,
                persona_form=persona_form,
                editing_persona=editing_persona,
            ), 400
        persona = editing_persona or MarketPersona(idea_id=idea.id)
        for field, value in persona_form.items():
            setattr(persona, field, value)
        if editing_persona is None:
            db.session.add(persona)
        db.session.commit()
        flash("Customer profile saved.", "success")
        return redirect(url_for("market_research", idea_id=idea.id))

    if action in {"save_assumption", "delete_assumption"}:
        if action == "delete_assumption":
            assumption_id = request.form.get("assumption_id", type=int)
            assumption = MarketAssumption.query.filter_by(
                id=assumption_id, idea_id=idea.id
            ).first_or_404()
            db.session.delete(assumption)
            db.session.commit()
            flash("Assumption removed.", "success")
            return redirect(url_for("market_research", idea_id=idea.id))

        assumption_id = request.form.get("assumption_id", type=int)
        if assumption_id:
            editing_assumption = MarketAssumption.query.filter_by(
                id=assumption_id, idea_id=idea.id
            ).first_or_404()
        fields = (
            "statement",
            "importance",
            "confidence",
            "evidence",
            "validation_status",
            "next_action",
        )
        assumption_form = {
            field: request.form.get(field, "").strip() for field in fields
        }
        errors = []
        limits = {"statement": 500, "evidence": 3000, "next_action": 2000}
        if not assumption_form["statement"]:
            errors.append("Enter the assumption statement.")
        for field, maximum in limits.items():
            if len(assumption_form[field]) > maximum:
                errors.append(
                    f"{field.replace('_', ' ').capitalize()} must be "
                    f"{maximum} characters or fewer."
                )
        if assumption_form["importance"] not in {"High", "Medium", "Low"}:
            errors.append("Choose a valid importance level.")
        if assumption_form["confidence"] not in {"High", "Medium", "Low"}:
            errors.append("Choose a valid confidence level.")
        if assumption_form["validation_status"] not in {
            "Untested",
            "In Progress",
            "Supported",
            "Challenged",
        }:
            errors.append("Choose a valid validation status.")
        duplicate = MarketAssumption.query.filter(
            MarketAssumption.idea_id == idea.id,
            db.func.lower(MarketAssumption.statement)
            == assumption_form["statement"].casefold(),
        ).first()
        if duplicate and (
            editing_assumption is None or duplicate.id != editing_assumption.id
        ):
            errors.append("This assumption is already tracked for this idea.")
        if errors:
            for message in errors:
                flash(message, "error")
            return _market_page(
                idea,
                assumption_form=assumption_form,
                editing_assumption=editing_assumption,
            ), 400
        assumption = editing_assumption or MarketAssumption(idea_id=idea.id)
        for field, value in assumption_form.items():
            setattr(assumption, field, value)
        if editing_assumption is None:
            db.session.add(assumption)
        db.session.commit()
        flash("Business assumption saved.", "success")
        return redirect(url_for("market_research", idea_id=idea.id))

    flash("That market research action is not recognized.", "error")
    return redirect(url_for("market_research", idea_id=idea.id))


@app.route("/financial-planner", defaults={"idea_id": None}, methods=["GET", "POST"])
@app.route("/financial-planner/<int:idea_id>", methods=["GET", "POST"])
def financial_planner(idea_id):
    if idea_id is None:
        raw_idea_id = request.args.get("idea_id")
        if raw_idea_id:
            try:
                idea_id = int(raw_idea_id)
            except ValueError:
                abort(404)
            if idea_id <= 0:
                abort(404)
        if idea_id is None:
            idea_id = db.session.query(StartupIdea.id).filter_by(
                owner_id=current_user.id
            ).order_by(
                StartupIdea.created_at.desc()
            ).scalar()
        if idea_id is None:
            return render_template(
                "financial_planner.html",
                idea=None,
                plan=None,
                values={},
                expenses=[],
                editing_expense=None,
                pricing=None,
                break_even=None,
                projection=[],
                warnings=[],
                expense_totals=[],
            )
    idea = _owned_idea_or_404(idea_id)

    if request.method == "GET":
        expense_id = request.args.get("edit_expense", type=int)
        editing_expense = (
            FinancialExpense.query.filter_by(id=expense_id, idea_id=idea.id).first_or_404()
            if expense_id
            else None
        )
        return _financial_page(idea, editing_expense=editing_expense)

    action = request.form.get("action", "").strip()
    plan = FinancialPlan.query.filter_by(idea_id=idea.id).first()

    if action in {"save_business_model", "save_pricing", "save_projection"}:
        if action == "save_business_model":
            fields = FINANCIAL_MODEL_FIELDS
            values = {field: request.form.get(field, "").strip() for field in fields}
            values["revenue_model"] = request.form.get("revenue_model", "").strip()
            limits = {
                "value_proposition": 3000, "target_customer": 2000,
                "customer_problem": 2000, "sales_channels": 2000,
                "acquisition_approach": 2000, "key_activities": 2000,
                "key_resources": 2000, "key_partners": 2000,
                "main_cost_drivers": 2000,
            }
            errors = []
            if not values["value_proposition"] or not values["target_customer"]:
                errors.append("Value proposition and target customer are required.")
            if values["revenue_model"] not in {
                "One-time sales", "Subscription", "Commission", "Freemium",
                "Service-based revenue", "Advertising", "Other",
            }:
                errors.append("Choose a valid revenue model.")
            for field, limit in limits.items():
                if len(values[field]) > limit:
                    errors.append(f"{field.replace('_', ' ').capitalize()} must be {limit} characters or fewer.")
            if errors:
                for message in errors:
                    flash(message, "error")
                return _financial_page(idea, forms=values), 400
            plan = plan or FinancialPlan(idea_id=idea.id)
            for field, value in values.items():
                setattr(plan, field, value)
        elif action == "save_pricing":
            fields = (
                "pricing_currency", "product_name", "pricing_model", "proposed_price",
                "billing_frequency", "expected_customers", "purchases_per_customer",
                "discount_percent", "pricing_variable_cost",
            )
            values = {field: request.form.get(field, "").strip() for field in fields}
            errors = []
            if not values["product_name"] or len(values["product_name"]) > 150:
                errors.append("Product or service name is required (150 characters maximum).")
            if values["pricing_model"] not in {
                "One-time sales", "Subscription", "Commission", "Freemium",
                "Service-based revenue", "Advertising", "Other",
            }:
                errors.append("Choose a valid pricing model.")
            if values["billing_frequency"] not in {"One-time", "Monthly", "Annual"}:
                errors.append("Choose a valid billing frequency.")
            if values["pricing_currency"] not in {"USD", "INR", "GBP", "EUR", "CAD", "AUD"}:
                errors.append("Choose a supported currency.")
            for field, label in (
                ("proposed_price", "Proposed price"),
                ("expected_customers", "Expected customers"),
                ("purchases_per_customer", "Expected purchases per customer"),
                ("pricing_variable_cost", "Variable cost per sale"),
            ):
                try:
                    financial_amount(values[field], label)
                except FinancialInputError as error:
                    errors.append(str(error))
            try:
                discount = financial_amount(values["discount_percent"], "Discount")
                if discount > 100:
                    errors.append("Discount must be between 0 and 100.")
            except FinancialInputError as error:
                errors.append(str(error))
            if not values["billing_frequency"]:
                errors.append("Billing frequency is required.")
            if errors:
                for message in dict.fromkeys(errors):
                    flash(message, "error")
                return _financial_page(idea, forms=values), 400
            try:
                calculate_pricing(
                    values["proposed_price"], values["expected_customers"],
                    values["purchases_per_customer"], values["discount_percent"],
                    values["pricing_variable_cost"],
                )
            except FinancialInputError as error:
                flash(str(error), "error")
                return _financial_page(idea, forms=values), 400
            plan = plan or FinancialPlan(idea_id=idea.id)
            for field, value in values.items():
                setattr(plan, field, value)
            plan.currency = values["pricing_currency"]
            plan.pricing_currency = values["pricing_currency"]
        else:
            fields = (
                "projection_currency", "starting_customers", "new_customers_per_month",
                "monthly_churn_percent", "average_revenue_per_customer",
                "variable_cost_per_customer", "monthly_fixed_costs",
                "initial_startup_costs", "starting_cash", "projection_months",
            )
            values = {field: request.form.get(field, "").strip() for field in fields}
            errors = []
            if values["projection_currency"] not in {"USD", "INR", "GBP", "EUR", "CAD", "AUD"}:
                errors.append("Choose a supported currency.")
            for field, label in (
                ("starting_customers", "Starting customers"),
                ("new_customers_per_month", "New customers per month"),
                ("average_revenue_per_customer", "Average monthly revenue per customer"),
                ("variable_cost_per_customer", "Variable cost per customer"),
                ("monthly_fixed_costs", "Monthly fixed costs"),
                ("initial_startup_costs", "Initial startup costs"),
                ("starting_cash", "Starting cash"),
            ):
                try:
                    financial_amount(values[field], label)
                except FinancialInputError as error:
                    errors.append(str(error))
            try:
                churn = financial_amount(values["monthly_churn_percent"], "Monthly churn rate")
                if churn > 100:
                    errors.append("Monthly churn rate must be between 0 and 100.")
            except FinancialInputError as error:
                errors.append(str(error))
            try:
                months = int(values["projection_months"])
                if not 1 <= months <= 12:
                    errors.append("Projection duration must be between 1 and 12 months.")
            except (TypeError, ValueError):
                errors.append("Choose a projection duration from 1 to 12 months.")
            if errors:
                for message in dict.fromkeys(errors):
                    flash(message, "error")
                return _financial_page(idea, forms=values), 400
            try:
                project_months(
                    values["starting_customers"], values["new_customers_per_month"],
                    values["monthly_churn_percent"], values["average_revenue_per_customer"],
                    values["variable_cost_per_customer"], values["monthly_fixed_costs"],
                    values["initial_startup_costs"], values["starting_cash"], months,
                )
            except FinancialInputError as error:
                flash(str(error), "error")
                return _financial_page(idea, forms=values), 400
            plan = plan or FinancialPlan(idea_id=idea.id)
            for field, value in values.items():
                setattr(plan, field, int(value) if field == "projection_months" else value)
            plan.currency = values["projection_currency"]
            plan.projection_currency = values["projection_currency"]
        db.session.add(plan)
        db.session.commit()
        flash("Financial assumptions saved. Results remain estimates based on your inputs.", "success")
        return redirect(url_for("financial_planner", idea_id=idea.id))

    if action in {"save_expense", "delete_expense"}:
        if action == "delete_expense":
            expense_id = request.form.get("expense_id", type=int)
            expense = FinancialExpense.query.filter_by(
                id=expense_id, idea_id=idea.id
            ).first_or_404()
            db.session.delete(expense)
            db.session.commit()
            flash("Expense removed.", "success")
            return redirect(url_for("financial_planner", idea_id=idea.id))

        expense_id = request.form.get("expense_id", type=int)
        editing = (
            FinancialExpense.query.filter_by(id=expense_id, idea_id=idea.id).first_or_404()
            if expense_id
            else None
        )
        values = {
            field: request.form.get(field, "").strip()
            for field in ("name", "category", "amount", "currency", "frequency", "notes")
        }
        errors = []
        if not values["name"] or len(values["name"]) > 150:
            errors.append("Expense name is required (150 characters maximum).")
        if values["category"] not in {
            "Development", "Hosting and software", "Marketing", "Salaries or contractors",
            "Equipment", "Rent and utilities", "Payment processing",
            "Legal and administration", "Other",
        }:
            errors.append("Choose a valid expense category.")
        if values["frequency"] not in {"One-time", "Monthly", "Annual"}:
            errors.append("Choose a valid expense frequency.")
        if values["currency"] not in {"USD", "INR", "GBP", "EUR", "CAD", "AUD"}:
            errors.append("Choose a supported expense currency.")
        if len(values["notes"]) > 2000:
            errors.append("Expense notes must be 2000 characters or fewer.")
        try:
            financial_amount(values["amount"], "Expense amount")
        except FinancialInputError as error:
            errors.append(str(error))
        if errors:
            for message in errors:
                flash(message, "error")
            return _financial_page(idea, forms={
                "expense_" + key: value for key, value in values.items()
            }, editing_expense=editing), 400
        expense = editing or FinancialExpense(idea_id=idea.id)
        for field, value in values.items():
            setattr(expense, field, value)
        db.session.add(expense)
        db.session.commit()
        flash("Expense updated." if editing else "Expense saved.", "success")
        return redirect(url_for("financial_planner", idea_id=idea.id))

    flash("That financial planner action is not recognized.", "error")
    return redirect(url_for("financial_planner", idea_id=idea.id))


@app.route("/mentor", defaults={"idea_id": None}, methods=["GET", "POST"])
@app.route("/mentor/idea/<int:idea_id>", methods=["GET", "POST"])
def ai_mentor(idea_id):
    if request.method == "POST":
        raw_idea_id = request.form.get("idea_id", "").strip()
        if raw_idea_id:
            try:
                idea_id = int(raw_idea_id)
            except ValueError:
                abort(404)
            if idea_id <= 0:
                abort(404)
        else:
            idea_id = None
        idea = _owned_idea_or_404(idea_id) if idea_id is not None else None
        conversation = MentorConversation(
            user_id=current_user.id,
            idea_id=idea.id if idea else None,
            title="New conversation",
        )
        db.session.add(conversation)
        db.session.commit()
        return redirect(url_for(
            "ai_mentor",
            idea_id=idea.id if idea else None,
            conversation_id=conversation.id,
        ))

    if idea_id is None:
        raw_idea_id = request.args.get("idea_id")
        if raw_idea_id:
            try:
                idea_id = int(raw_idea_id)
            except ValueError:
                abort(404)
            if idea_id <= 0:
                abort(404)
    idea = _owned_idea_or_404(idea_id) if idea_id is not None else None
    conversation_id = request.args.get("conversation_id", type=int)
    conversation = None
    if conversation_id is not None:
        query = MentorConversation.query.filter_by(
            id=conversation_id,
            user_id=current_user.id,
        )
        query = query.filter_by(idea_id=idea.id if idea else None)
        conversation = query.first_or_404()

    if idea:
        conversations = MentorConversation.query.filter_by(
            idea_id=idea.id,
            user_id=current_user.id,
        ).order_by(
            MentorConversation.updated_at.desc()
        ).limit(25).all()
    else:
        conversations = MentorConversation.query.filter(
            MentorConversation.idea_id.is_(None),
            MentorConversation.user_id == current_user.id,
        ).order_by(MentorConversation.updated_at.desc()).limit(25).all()
    return render_template(
        "mentor.html",
        idea=idea,
        ideas=StartupIdea.query.filter_by(owner_id=current_user.id).order_by(
            StartupIdea.created_at.desc()
        ).all(),
        conversation=conversation,
        conversations=conversations,
        messages=conversation.messages if conversation else [],
        provider=provider_status(),
    )


@app.post("/mentor/conversation/<int:conversation_id>/message")
def ai_mentor_message(conversation_id):
    if not request.is_json:
        return jsonify({"error": "Send the message as JSON."}), 400
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "The message request is not valid JSON."}), 400
    question = payload.get("message")
    if not isinstance(question, str):
        return jsonify({"error": "Enter a message before sending."}), 400
    question = question.strip()
    if not question:
        return jsonify({"error": "Enter a message before sending."}), 400
    if len(question) > 2000:
        return jsonify({"error": "Keep each message to 2,000 characters or fewer."}), 400
    if _mentor_rate_limited():
        return jsonify({"error": "Message limit reached. Wait a minute before sending more."}), 429

    conversation = MentorConversation.query.filter_by(
        id=conversation_id,
        user_id=current_user.id,
    ).first_or_404()
    if conversation.idea is not None and conversation.idea.owner_id != current_user.id:
        abort(404)
    recent_messages = (
        MentorMessage.query.filter_by(conversation_id=conversation.id)
        .order_by(MentorMessage.created_at.desc(), MentorMessage.id.desc())
        .limit(10)
        .all()
    )
    recent_messages.reverse()
    history = [
        {"role": message.role, "content": message.content[:3000]}
        for message in recent_messages
        if message.role in {"user", "assistant"}
    ]
    idea = conversation.idea
    context = _mentor_context(idea)

    status = provider_status()
    if status["configured"]:
        try:
            answer = generate_ai_answer(question, context, history)
            source = "ai"
            source_label = f"AI-generated with {status['model']}"
        except MentorServiceError as error:
            return jsonify({"error": error.message, "code": error.code}), 503
    else:
        answer = local_guidance(question, context)
        source = "local"
        source_label = "Local guidance — not AI-generated"

    user_message = MentorMessage(
        conversation_id=conversation.id,
        role="user",
        content=question,
        source="user",
    )
    assistant_message = MentorMessage(
        conversation_id=conversation.id,
        role="assistant",
        content=answer,
        source=source,
    )
    if conversation.title == "New conversation":
        conversation.title = question[:117] + ("..." if len(question) > 117 else "")
    conversation.updated_at = datetime.utcnow()
    db.session.add_all([user_message, assistant_message])
    db.session.commit()
    return jsonify({
        "user_message": {
            "id": user_message.id,
            "role": "user",
            "content": user_message.content,
        },
        "assistant_message": {
            "id": assistant_message.id,
            "role": "assistant",
            "content": assistant_message.content,
            "source": source,
            "source_label": source_label,
        },
    })


@app.post("/mentor/conversation/<int:conversation_id>/delete")
def delete_mentor_conversation(conversation_id):
    conversation = MentorConversation.query.filter_by(
        id=conversation_id,
        user_id=current_user.id,
    ).first_or_404()
    idea_id = conversation.idea_id
    db.session.delete(conversation)
    db.session.commit()
    flash("Conversation deleted.", "success")
    return redirect(url_for("ai_mentor", idea_id=idea_id))


@app.route("/validation", defaults={"idea_id": None}, methods=["GET", "POST"])
@app.route("/validation/<int:idea_id>", methods=["GET", "POST"])
def validation_studio(idea_id):
    ideas = StartupIdea.query.filter_by(owner_id=current_user.id).order_by(
        StartupIdea.created_at.desc()
    ).all()
    if not ideas:
        return render_template(
            "validation.html",
            ideas=ideas,
            idea=None,
            kit=None,
            plan=None,
            activities=[],
        )

    requested_id = (
        request.form.get("idea_id", type=int)
        if request.method == "POST"
        else idea_id or request.args.get("idea_id", type=int)
    )
    if requested_id is None:
        requested_id = ideas[0].id
    idea = _owned_idea_or_404(requested_id)

    if request.method == "POST":
        action = request.form.get("action", "")
        if action == "save_plan":
            _save_validation_kit(idea)
            flash("Validation plan saved. Experiment activities are ready to track.", "success")
        elif action == "add_activity":
            activity_type = request.form.get("activity_type", "").strip()
            title = request.form.get("title", "").strip()
            details = request.form.get("details", "").strip()
            limits = {"title": 160, "details": 4000}
            errors = []
            if activity_type not in {"interview", "survey"}:
                errors.append("Choose either an interview note or survey finding.")
            if not title:
                errors.append("Enter a title for this validation activity.")
            if len(title) > limits["title"]:
                errors.append(f"Title must be {limits['title']} characters or fewer.")
            if len(details) > limits["details"]:
                errors.append(f"Notes must be {limits['details']} characters or fewer.")
            if errors:
                for message in errors:
                    flash(message, "error")
            else:
                plan = ValidationPlan.query.filter_by(idea_id=idea.id).first()
                if plan is None:
                    plan = _save_validation_kit(idea)
                db.session.add(
                    ValidationActivity(
                        plan_id=plan.id,
                        activity_type=activity_type,
                        title=title,
                        details=details,
                    )
                )
                db.session.commit()
                flash("Validation activity saved.", "success")
        elif action == "update_activity":
            activity_id = request.form.get("activity_id", type=int)
            activity = ValidationActivity.query.join(ValidationPlan).filter(
                ValidationActivity.id == activity_id,
                ValidationPlan.idea_id == idea.id,
            ).first_or_404()

            status = request.form.get("status", "").strip()
            observations = request.form.get("observations", "").strip()
            outcome = request.form.get("outcome", "").strip()
            allowed_statuses = {"Not Started", "In Progress", "Completed"}
            errors = []
            if status not in allowed_statuses:
                errors.append("Choose a valid activity status.")
            if len(observations) > 4000:
                errors.append("Observations must be 4000 characters or fewer.")
            if len(outcome) > 2000:
                errors.append("Outcome must be 2000 characters or fewer.")
            if errors:
                for message in errors:
                    flash(message, "error")
            else:
                activity.status = status
                activity.observations = observations
                activity.outcome = outcome
                db.session.commit()
                flash("Activity progress saved.", "success")
        else:
            flash("That validation action is not recognized.", "error")

        return redirect(url_for("validation_studio", idea_id=idea.id))

    plan = ValidationPlan.query.filter_by(idea_id=idea.id).first()
    kit = _load_saved_kit(plan) if plan else generate_validation_kit(idea)
    activities = plan.activities if plan else []
    return render_template(
        "validation.html",
        ideas=ideas,
        idea=idea,
        kit=kit,
        plan=plan,
        activities=activities,
    )


def _render_evidence_page(idea, status=200):
    assumptions = idea.assumptions
    experiments = idea.experiments
    evidence = [
        experiment.evidence
        for experiment in experiments
        if experiment.evidence is not None
    ]
    assessment = assess_idea(idea)
    recommendations = recommend_next_actions(
        assessment["score"],
        assumptions,
        experiments,
        evidence,
    )
    metrics = dashboard_metrics(assumptions, experiments, evidence)
    return render_template(
        "evidence.html",
        idea=idea,
        assumptions=assumptions,
        experiments=experiments,
        evidence=evidence,
        metrics=metrics,
        recommendations=recommendations,
        suggested_assumptions=starter_assumptions(idea),
        suggested_experiment=suggested_experiment(idea),
        today=date.today().isoformat(),
        assumption_categories=ASSUMPTION_CATEGORIES,
        importance_levels=IMPORTANCE_LEVELS,
        assumption_statuses=ASSUMPTION_STATUSES,
        experiment_methods=EXPERIMENT_METHODS,
        experiment_statuses=EXPERIMENT_STATUSES,
        evidence_conclusions=EVIDENCE_CONCLUSIONS,
        form_data=request.form if request.method == "POST" else {},
    ), status


@app.route("/evidence", defaults={"idea_id": None}, methods=["GET", "POST"])
@app.route("/evidence/<int:idea_id>", methods=["GET", "POST"])
def evidence_loop(idea_id):
    if idea_id is None:
        first_idea = StartupIdea.query.filter_by(
            owner_id=current_user.id
        ).order_by(StartupIdea.created_at.desc()).first()
        if first_idea is None:
            return redirect(url_for("analyze"))
        return redirect(url_for("evidence_loop", idea_id=first_idea.id))
    idea = _owned_idea_or_404(idea_id)
    if request.method == "GET":
        return _render_evidence_page(idea)

    action = request.form.get("action", "").strip()
    errors = []

    if action == "seed_assumptions":
        existing = {
            assumption.description.casefold()
            for assumption in idea.assumptions
        }
        added = 0
        for suggestion in starter_assumptions(idea):
            if suggestion["description"].casefold() in existing:
                continue
            db.session.add(
                IdeaAssumption(
                    idea_id=idea.id,
                    description=suggestion["description"],
                    category=suggestion["category"],
                    importance=suggestion["importance"],
                )
            )
            existing.add(suggestion["description"].casefold())
            added += 1
        db.session.commit()
        flash(
            f"Added {added} new assumption{'s' if added != 1 else ''}. "
            "These are hypotheses, not evidence.",
            "success",
        )
        return redirect(url_for("evidence_loop", idea_id=idea.id))

    if action == "create_assumption":
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        importance = request.form.get("importance", "").strip()
        if not description or len(description) > 500:
            errors.append("Enter an assumption (500 characters maximum).")
        if category not in ASSUMPTION_CATEGORIES:
            errors.append("Choose a valid assumption category.")
        if importance not in IMPORTANCE_LEVELS:
            errors.append("Choose a valid risk level.")
        if not errors:
            db.session.add(
                IdeaAssumption(
                    idea_id=idea.id,
                    description=description,
                    category=category,
                    importance=importance,
                )
            )
            db.session.commit()
            flash("Assumption added as untested. No evidence has been inferred.", "success")
            return redirect(url_for("evidence_loop", idea_id=idea.id))

    elif action == "update_assumption":
        assumption_id = request.form.get("assumption_id", type=int)
        assumption = IdeaAssumption.query.filter_by(
            id=assumption_id,
            idea_id=idea.id,
        ).first_or_404()
        description = request.form.get("description", "").strip()
        category = request.form.get("category", "").strip()
        importance = request.form.get("importance", "").strip()
        status = request.form.get("status", "").strip()
        evidence_summary = request.form.get("evidence_summary", "").strip()
        if not description or len(description) > 500:
            errors.append("Enter an assumption (500 characters maximum).")
        if category not in ASSUMPTION_CATEGORIES:
            errors.append("Choose a valid assumption category.")
        if importance not in IMPORTANCE_LEVELS:
            errors.append("Choose a valid risk level.")
        if status not in ASSUMPTION_STATUSES:
            errors.append("Choose a valid assumption status.")
        if len(evidence_summary) > 4000:
            errors.append("Evidence notes must be 4000 characters or fewer.")
        if status in {"supported", "rejected"} and not evidence_summary:
            errors.append(
                "Add the evidence supporting this status before marking the assumption supported or rejected."
            )
        if not errors:
            assumption.description = description
            assumption.category = category
            assumption.importance = importance
            assumption.status = status
            assumption.evidence_summary = evidence_summary
            db.session.commit()
            flash("Assumption updated.", "success")
            return redirect(url_for("evidence_loop", idea_id=idea.id))

    elif action in {"create_experiment", "update_experiment"}:
        experiment_id = request.form.get("experiment_id", type=int)
        experiment = None
        if action == "update_experiment":
            experiment = ValidationExperiment.query.filter_by(
                id=experiment_id,
                idea_id=idea.id,
            ).first_or_404()

        title = request.form.get("title", "").strip()
        hypothesis = request.form.get("hypothesis", "").strip()
        target_group = request.form.get("target_group", "").strip()
        method = request.form.get("method", "").strip()
        steps = request.form.get("steps", "").strip()
        success_criteria = request.form.get("success_criteria", "").strip()
        status_value = request.form.get("status", "planned").strip()
        assumption_id = request.form.get("assumption_id", type=int)
        assumption = IdeaAssumption.query.filter_by(
            id=assumption_id,
            idea_id=idea.id,
        ).first()
        expected_budget = _parse_optional_budget(
            request.form, "expected_budget", "Expected budget", errors
        )
        start_date = _parse_form_date(request.form, "start_date", "start date", errors)
        target_completion_date = _parse_form_date(
            request.form,
            "target_completion_date",
            "target completion date",
            errors,
        )
        if not assumption:
            errors.append("Choose an assumption belonging to this idea.")
        if not title or len(title) > 160:
            errors.append("Enter an experiment title (160 characters maximum).")
        if not hypothesis or len(hypothesis) > 1000:
            errors.append("Enter a hypothesis (1000 characters maximum).")
        if not target_group or len(target_group) > 300:
            errors.append("Enter a target group (300 characters maximum).")
        if method not in EXPERIMENT_METHODS:
            errors.append("Choose a valid experiment method.")
        if not steps or len(steps) > 4000:
            errors.append("Enter experiment steps (4000 characters maximum).")
        if not success_criteria or len(success_criteria) > 2000:
            errors.append("Enter success criteria (2000 characters maximum).")
        if status_value not in EXPERIMENT_STATUSES:
            errors.append("Choose a valid experiment status.")
        if (
            start_date
            and target_completion_date
            and target_completion_date < start_date
        ):
            errors.append("Target completion date cannot be before the start date.")
        if not errors:
            if experiment is None:
                experiment = ValidationExperiment(idea_id=idea.id)
                db.session.add(experiment)
            experiment.assumption_id = assumption.id
            experiment.title = title
            experiment.hypothesis = hypothesis
            experiment.target_group = target_group
            experiment.method = method
            experiment.steps = steps
            experiment.success_criteria = success_criteria
            experiment.expected_budget = expected_budget
            experiment.start_date = start_date
            experiment.target_completion_date = target_completion_date
            experiment.status = status_value
            if assumption.status == "untested":
                assumption.status = "testing"
            db.session.commit()
            flash("Experiment saved and linked to its assumption.", "success")
            return redirect(url_for("evidence_loop", idea_id=idea.id))

    elif action == "save_evidence":
        experiment_id = request.form.get("experiment_id", type=int)
        experiment = ValidationExperiment.query.filter_by(
            id=experiment_id,
            idea_id=idea.id,
        ).first_or_404()
        actions_taken = request.form.get("actions_taken", "").strip()
        observations = request.form.get("observations", "").strip()
        customer_feedback = request.form.get("customer_feedback", "").strip()
        conclusion = request.form.get("conclusion", "").strip()
        source_url = request.form.get("source_url", "").strip()
        participant_value = request.form.get("participant_count", "").strip()
        participants = None
        if participant_value.isdecimal():
            participants = int(participant_value)
        actual_expenses = _parse_optional_budget(
            request.form, "actual_expenses", "Actual expenses", errors
        )
        recorded_date = _parse_form_date(
            request.form, "recorded_date", "recorded date", errors
        )
        if not actions_taken or len(actions_taken) > 4000:
            errors.append("Describe what you did (4000 characters maximum).")
        if participants is None or participants > 1_000_000:
            errors.append("Enter a participant count from 0 to 1,000,000.")
        if not observations or len(observations) > 4000:
            errors.append("Enter observations (4000 characters maximum).")
        if len(customer_feedback) > 3000:
            errors.append("Customer feedback must be 3000 characters or fewer.")
        if conclusion not in EVIDENCE_CONCLUSIONS:
            errors.append("Choose a valid conclusion.")
        if recorded_date is None:
            errors.append("Enter the date the evidence was recorded.")
        if len(source_url) > 500 or not _valid_optional_url(source_url):
            errors.append("Enter a valid optional http(s) source URL (500 characters maximum).")
        if not errors:
            record = experiment.evidence
            if record is None:
                record = ExperimentEvidence(experiment_id=experiment.id)
                db.session.add(record)
            record.actions_taken = actions_taken
            record.participant_count = participants
            record.observations = observations
            record.customer_feedback = customer_feedback
            record.actual_expenses = actual_expenses
            record.conclusion = conclusion
            record.source_url = source_url
            if recorded_date is not None:
                record.recorded_at = datetime.combine(
                    recorded_date,
                    datetime.min.time(),
                )
            experiment.status = "completed"
            assumption = experiment.assumption
            assumption.status = conclusion
            assumption.evidence_summary = (
                customer_feedback or observations or actions_taken
            )[:4000]
            db.session.commit()
            flash(
                "Evidence saved. The linked assumption status reflects the conclusion you selected; review the sample size and limitations.",
                "success",
            )
            return redirect(url_for("evidence_loop", idea_id=idea.id))

    else:
        errors.append("Choose a valid evidence-loop action.")

    for message in errors:
        flash(message, "error")
    return _render_evidence_page(idea, status=400)


with app.app_context():
    db.create_all()
    migrate_assessment_columns()
    migrate_market_research_columns()
    migrate_financial_planner_columns()
    migrate_user_ownership_columns()
    legacy_owner_email = _normalize_email(os.getenv("LEGACY_OWNER_EMAIL", ""))
    legacy_owner = (
        User.query.filter_by(email=legacy_owner_email).first()
        if _valid_email(legacy_owner_email)
        else None
    )
    if legacy_owner is not None and _legacy_unowned_count():
        _claim_legacy_records(legacy_owner)
        db.session.commit()


if __name__ == "__main__":
    debug = not production_environment and os.getenv("FLASK_DEBUG", "").casefold() in {
        "1", "true", "yes"
    }
    app.run(debug=debug)
