"""Build consistent report content from saved StartupCompass records."""

import json
from datetime import datetime

from financial_planner import (
    FinancialInputError,
    amount as financial_amount,
    calculate_break_even,
    calculate_pricing,
    money as financial_money,
    project_months,
)
from market_research import (
    MarketInputError,
    calculate_bottom_up,
    calculate_top_down,
)


REPORT_TYPES = {
    "assessment": "Startup Idea Assessment Report",
    "validation": "Customer Validation Report",
    "evidence": "Evidence-to-Action Report",
    "competitors": "Competitor Intelligence Report",
    "market": "Market Research Report",
    "financial": "Business Model & Financial Report",
    "dossier": "Complete Startup Dossier",
}
MAX_REPORT_CHARACTERS = 1_000_000
MAX_FIELD_CHARACTERS = 12_000


class ReportTooLargeError(ValueError):
    """Raised when saved content exceeds the report output limit."""


def _text(value, empty="Not provided"):
    value = " ".join(str(value or "").split())
    if not value:
        return empty
    if len(value) > MAX_FIELD_CHARACTERS:
        return value[:MAX_FIELD_CHARACTERS] + " [text truncated]"
    return value


def _section(title, paragraphs=None, fields=None, lists=None, tables=None):
    return {
        "title": title,
        "paragraphs": paragraphs or [],
        "fields": fields or [],
        "lists": lists or [],
        "tables": tables or [],
    }


def _field(label, value):
    return {"label": label, "value": _text(value)}


def _currency_input(currency, value):
    return f"{currency} {value}" if str(value or "").strip() else "Not provided"


def _list(title, values):
    return {
        "title": title,
        "items": [_text(value) for value in values if _text(value, "")],
    }


def _table(title, headers, rows):
    return {
        "title": title,
        "headers": headers,
        "rows": [[_text(value) for value in row] for row in rows],
    }


def _assessment_sections(idea, assessment):
    categories = assessment["categories"]
    return [
        _section(
            "Startup idea overview",
            fields=[
                _field("Startup idea", idea.name),
                _field("Description", idea.description),
                _field("Problem", idea.problem),
                _field("Proposed solution", idea.solution),
                _field("Target customers", idea.target_customer),
                _field("Submitted alternatives", idea.competitors),
                _field("Reported validation evidence", idea.validation_evidence),
                _field("Business model hypothesis", idea.business_model),
            ],
        ),
        _section(
            "Assessment summary",
            paragraphs=[assessment["summary"], assessment["method_note"]],
            fields=[
                _field("Documentation and evidence readiness", f'{assessment["score"]} / 100'),
                _field("Assessment category", assessment["label"]),
            ],
            tables=[
                _table(
                    "Category breakdown",
                    ["Assessment area", "Score", "Explanation"],
                    [
                        [category["title"], f'{category["score"]} / 100', category["explanation"]]
                        for category in categories
                    ],
                )
            ],
            lists=[
                _list(
                    f'{category["title"]}: information still needed',
                    category["missing"],
                )
                for category in categories
                if category["missing"]
            ],
        ),
        _section(
            "Strengths, risks, and recommendations",
            lists=[
                _list(
                    "Starting strengths",
                    [f'{item["title"]}: {item["detail"]}' for item in assessment["strengths"]],
                ),
                _list(
                    "Risks and open questions",
                    [f'{item["title"]}: {item["detail"]}' for item in assessment["risks"]],
                ),
                _list(
                    "Recommended next steps",
                    [
                        f'{recommendation["title"]}: {recommendation["detail"]}'
                        for category in categories
                        for recommendation in category["recommendations"]
                    ],
                ),
            ],
        ),
    ]


def _safe_json(value, expected_type):
    try:
        parsed = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return expected_type()
    return parsed if isinstance(parsed, expected_type) else expected_type()


def _validation_sections(idea, activities):
    plan = idea.validation_plan
    if plan is None:
        return [
            _section(
                "Customer validation",
                paragraphs=["No saved customer validation plan is available for this idea yet."],
            )
        ]

    interviews = _safe_json(plan.interview_json, dict)
    survey = _safe_json(plan.survey_json, list)
    interview_questions = interviews.get("questions", [])
    if not isinstance(interview_questions, list):
        interview_questions = []
    questions = [
        item for item in interview_questions
        if isinstance(item, str)
    ]
    follow_ups = interviews.get("follow_ups", [])
    if not isinstance(follow_ups, list):
        follow_ups = []
    survey_items = [
        item for item in survey
        if isinstance(item, dict) and isinstance(item.get("question"), str)
    ]
    survey_rows = []
    for item in survey_items:
        choices = item.get("choices", [])
        if not isinstance(choices, list):
            choices = []
        survey_rows.append([
            item["question"],
            item.get("type", "Not specified"),
            ", ".join(str(choice) for choice in choices if choice),
        ])

    activity_rows = [
        [
            activity.activity_type.title(),
            activity.title,
            activity.status,
            activity.observations,
            activity.outcome,
        ]
        for activity in activities
    ]
    collected = []
    outstanding = []
    for activity in activities:
        evidence = [
            value
            for value in (activity.observations, activity.outcome)
            if str(value or "").strip()
        ]
        if evidence:
            collected.append(f'{activity.title}: {"; ".join(evidence)}')
        if activity.status != "Completed" or not evidence:
            outstanding.append(f"{activity.title} ({activity.status})")

    return [
        _section(
            "Interview guide",
            lists=[
                _list("Saved interview questions", questions),
                _list("Saved follow-up prompts", follow_ups),
            ],
            paragraphs=(
                []
                if questions
                else ["No interview questions were saved."]
            ),
        ),
        _section(
            "Survey questions and recorded results",
            tables=(
                [_table("Saved survey questions", ["Question", "Type", "Choices"], survey_rows)]
                if survey_rows
                else []
            ),
            paragraphs=[
                "Survey responses are not stored by the current application; no survey results are available in this report."
                if survey_rows
                else "No saved survey questions or survey results are available."
            ],
        ),
        _section(
            "Validation activities and findings",
            tables=(
                [
                    _table(
                        "Saved activity progress",
                        ["Type", "Activity", "Status", "Observations", "Outcome"],
                        activity_rows,
                    )
                ]
                if activity_rows
                else []
            ),
            paragraphs=(
                [
                    "No separate open-question field is stored. Review the saved activity observations, outcomes, and incomplete statuses below for follow-up."
                ]
                if activity_rows
                else [
                    "No validation activity progress or findings have been saved.",
                    "No separate open-question field is stored by the current application.",
                ]
            ),
            lists=[
                _list("Evidence collected", collected),
                _list("Outstanding activities", outstanding),
                _list(
                    "Saved experiment and activity plans",
                    [
                        f"{activity.title}: {activity.details}"
                        for activity in activities
                        if str(activity.details or "").strip()
                    ],
                ),
            ],
        ),
    ]


def _evidence_sections(assumptions, experiments, evidence):
    assumption_rows = [
        [
            item.description,
            item.category,
            item.importance,
            item.status,
            item.evidence_summary,
        ]
        for item in assumptions
    ]
    experiment_rows = [
        [
            item.title,
            item.assumption.description if item.assumption else "Missing assumption",
            item.method,
            item.status,
            item.expected_budget,
            item.start_date,
            item.target_completion_date,
        ]
        for item in experiments
    ]
    evidence_rows = [
        [
            item.experiment.title if item.experiment else "Missing experiment",
            item.actions_taken,
            item.participant_count,
            item.observations,
            item.customer_feedback,
            item.actual_expenses,
            item.conclusion,
            item.recorded_at,
            item.source_url,
        ]
        for item in evidence
    ]
    return [
        _section(
            "Assumptions, experiments, and recorded evidence",
            paragraphs=[
                "Assumption statuses are owner-entered or reflect the conclusion the owner selected when recording evidence. A small or biased sample is not conclusive proof of market demand.",
                *(
                    ["No assumptions are tracked yet."]
                    if not assumptions
                    else []
                ),
            ],
            tables=[
                _table(
                    "Tracked assumptions",
                    ["Assumption", "Category", "Importance", "Status", "Evidence notes"],
                    assumption_rows,
                ),
                _table(
                    "Validation experiments",
                    [
                        "Experiment",
                        "Linked assumption",
                        "Method",
                        "Status",
                        "Planned budget",
                        "Start",
                        "Target completion",
                    ],
                    experiment_rows,
                ),
                _table(
                    "Evidence log",
                    [
                        "Experiment",
                        "Actions taken",
                        "Participants",
                        "Observations",
                        "Customer feedback",
                        "Actual expenses",
                        "Owner-selected conclusion",
                        "Recorded",
                        "Source",
                    ],
                    evidence_rows,
                ),
            ],
        )
    ]


def _competitor_sections(idea, competitors, research_notes):
    comparison_rows = [
        [
            competitor.name,
            competitor.target_customers,
            competitor.pricing,
            competitor.strengths,
            competitor.weaknesses,
        ]
        for competitor in competitors
    ]
    market_analysis = idea.market_analysis
    differentiators = (
        market_analysis.potential_differentiators
        if market_analysis
        else ""
    )
    notes_rows = [
        [
            note.source_name,
            note.source_url,
            note.notes,
            note.last_verified.isoformat() if note.last_verified else "Not recorded",
        ]
        for note in research_notes
    ]
    return [
        _section(
            "Saved competitors and comparison",
            paragraphs=(
                []
                if competitors
                else ["No structured competitor records have been saved."]
            ),
            fields=[
                _field("Alternatives named in the original idea", idea.competitors),
                _field("Saved potential differentiators", differentiators),
            ],
            tables=(
                [
                    _table(
                        "Competitor comparison",
                        ["Competitor", "Target customers", "Pricing notes", "Strengths", "Weaknesses"],
                        comparison_rows,
                    )
                ]
                if comparison_rows
                else []
            ),
            lists=[
                _list(
                    f'{competitor.name}: description, features, and source notes',
                    [
                        competitor.description,
                        f"Main problem: {_text(competitor.main_problem)}",
                        f"Features: {_text(competitor.features)}",
                        f"Website: {_text(competitor.website_url)}",
                        f"Source notes: {_text(competitor.source_notes)}",
                    ],
                )
                for competitor in competitors
            ],
        ),
        _section(
            "Research notes and sources",
            tables=(
                [_table("Saved research notes", ["Source", "URL", "Notes", "Last verified"], notes_rows)]
                if notes_rows
                else []
            ),
            paragraphs=(
                []
                if notes_rows
                else ["No competitor research notes or source URLs have been saved."]
            ),
        ),
    ]


def _market_sections(idea, personas, assumptions):
    analysis = idea.market_analysis
    sections = [
        _section(
            "Market research notes",
            fields=(
                [
                    _field(label.replace("_", " ").capitalize(), getattr(analysis, field))
                    for field, label in (
                        ("target_market", "Target market"),
                        ("customer_segments", "Customer segments"),
                        ("problem_frequency", "Problem frequency"),
                        ("problem_severity", "Problem severity"),
                        ("existing_alternatives", "Existing alternatives"),
                        ("potential_differentiators", "Potential differentiators"),
                        ("barriers_to_entry", "Barriers to entry"),
                        ("risks_uncertainties", "Risks and uncertainties"),
                        ("next_research_steps", "Next research steps"),
                    )
                    if getattr(analysis, field)
                ]
                if analysis
                else []
            ),
            paragraphs=(
                ["No saved market research analysis is available."]
                if not analysis
                else (
                    ["A market research record exists, but no narrative research fields have been saved."]
                    if not any(
                        getattr(analysis, field)
                        for field in (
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
                    )
                    else []
                )
            ),
        ),
        _section(
            "Customer personas",
            tables=(
                [
                    _table(
                        "Saved personas",
                        ["Persona", "Segment", "Needs and pain points", "Supporting evidence"],
                        [
                            [
                                persona.name,
                                persona.segment,
                                persona.needs_pain_points,
                                persona.supporting_evidence,
                            ]
                            for persona in personas
                        ],
                    )
                ]
                if personas
                else []
            ),
            paragraphs=(
                []
                if personas
                else ["No saved customer personas are available."]
            ),
            lists=[
                _list(
                    f"{persona.name}: additional saved details",
                    [
                        f"Demographics: {persona.demographics}",
                        f"Location: {persona.location}",
                        f"Alternatives: {persona.alternatives}",
                        f"Buying motivations: {persona.buying_motivations}",
                        f"Adoption barriers: {persona.adoption_barriers}",
                    ],
                )
                for persona in personas
            ],
        ),
        _section(
            "Market assumptions",
            tables=(
                [
                    _table(
                        "Saved assumptions",
                        ["Assumption", "Importance", "Confidence", "Status", "Evidence", "Next action"],
                        [
                            [
                                item.statement,
                                item.importance,
                                item.confidence,
                                item.validation_status,
                                item.evidence,
                                item.next_action,
                            ]
                            for item in assumptions
                        ],
                    )
                ]
                if assumptions
                else []
            ),
            paragraphs=(
                []
                if assumptions
                else ["No market assumptions have been saved."]
            ),
        ),
        _market_sizing_section(analysis),
    ]
    return sections


def _market_sizing_section(analysis):
    rows = []
    warnings = []
    if analysis:
        bottom_values = (
            analysis.bottom_up_customers,
            analysis.bottom_up_annual_spend,
            analysis.bottom_up_serviceable_percentage,
            analysis.bottom_up_obtainable_percentage,
        )
        if any(value for value in bottom_values):
            try:
                result = calculate_bottom_up(*bottom_values)
                rows.append(
                    [
                        "Bottom-up",
                        analysis.bottom_up_currency,
                        str(result["tam"]),
                        str(result["sam"]),
                        str(result["som"]),
                    ]
                )
            except MarketInputError:
                warnings.append("Saved bottom-up inputs are incomplete or invalid; no estimate was calculated.")

        top_values = (
            analysis.top_down_market_size,
            analysis.top_down_serviceable_percentage,
            analysis.top_down_obtainable_percentage,
        )
        if any(value for value in top_values):
            try:
                result = calculate_top_down(*top_values)
                rows.append(
                    [
                        "Top-down",
                        analysis.top_down_currency,
                        str(result["tam"]),
                        str(result["sam"]),
                        str(result["som"]),
                    ]
                )
            except MarketInputError:
                warnings.append("Saved top-down inputs are incomplete or invalid; no estimate was calculated.")
    return _section(
        "TAM, SAM, and SOM estimates",
        tables=(
            [
                _table(
                    "Calculated estimates from saved assumptions",
                    ["Method", "Currency", "TAM", "SAM", "SOM"],
                    rows,
                )
            ]
            if rows
            else []
        ),
        paragraphs=warnings
        + (
            ["No TAM, SAM, or SOM calculation inputs have been saved."]
            if not rows and not warnings
            else []
        )
        + [
            "These calculated estimates use saved user assumptions only; they are not independently verified market facts."
        ],
    )


def _financial_sections(idea, expenses):
    plan = idea.financial_plan
    if plan is None:
        return [
            _section(
                "Business model and financial assumptions",
                paragraphs=["No saved business model or financial plan is available."],
                tables=(
                    [
                        _table(
                            "Saved expenses",
                            ["Name", "Category", "Amount", "Frequency", "Notes"],
                            [
                                [
                                    expense.name,
                                    expense.category,
                                    f"{expense.currency} {expense.amount}",
                                    expense.frequency,
                                    expense.notes,
                                ]
                                for expense in expenses
                            ],
                        )
                    ]
                    if expenses
                    else []
                ),
            )
        ]

    model_fields = [
        ("Value proposition", plan.value_proposition),
        ("Target customer", plan.target_customer),
        ("Customer problem", plan.customer_problem),
        ("Revenue model", plan.revenue_model),
        ("Sales channels", plan.sales_channels),
        ("Customer acquisition approach", plan.acquisition_approach),
        ("Key activities", plan.key_activities),
        ("Key resources", plan.key_resources),
        ("Key partners", plan.key_partners),
        ("Main cost drivers", plan.main_cost_drivers),
    ]
    business_section = _section(
        "Business model and pricing assumptions",
        fields=[_field(label, value) for label, value in model_fields],
        tables=[
            _table(
                "Pricing inputs",
                ["Input", "Saved assumption"],
                [
                    ["Product or service", plan.product_name],
                    ["Pricing model", plan.pricing_model],
                    ["Proposed price", _currency_input(plan.pricing_currency, plan.proposed_price)],
                    ["Billing frequency", plan.billing_frequency],
                    ["Expected customers", plan.expected_customers],
                    ["Purchases per customer", plan.purchases_per_customer],
                    ["Discount (%)", plan.discount_percent],
                    ["Variable cost per sale", _currency_input(plan.pricing_currency, plan.pricing_variable_cost)],
                ],
            )
        ],
    )

    pricing_rows = []
    financial_warnings = []
    pricing_fields = (
        plan.proposed_price,
        plan.expected_customers,
        plan.purchases_per_customer,
        plan.discount_percent,
        plan.pricing_variable_cost,
    )
    pricing = None
    if all(str(value or "").strip() for value in pricing_fields):
        try:
            pricing = calculate_pricing(
                plan.proposed_price,
                plan.expected_customers,
                plan.purchases_per_customer,
                plan.discount_percent,
                plan.pricing_variable_cost,
            )
            currency = plan.pricing_currency
            pricing_rows.extend(
                [
                    ["Gross revenue before discount", f"{currency} {pricing['gross_revenue']}"],
                    ["Revenue after discount", f"{currency} {pricing['revenue_after_discount']}"],
                    ["Variable costs", f"{currency} {pricing['variable_costs']}"],
                    ["Contribution (before fixed costs)", f"{currency} {pricing['contribution']}"],
                    ["Contribution margin", f"{pricing['contribution_margin']}%"],
                ]
            )
        except FinancialInputError:
            financial_warnings.append("Saved pricing assumptions are invalid; estimates were not calculated.")
    else:
        financial_warnings.append("Pricing assumptions are incomplete; no pricing estimate was calculated.")

    break_even = None
    if plan.proposed_price and plan.pricing_variable_cost and plan.monthly_fixed_costs:
        try:
            price = financial_amount(plan.proposed_price, "Proposed price")
            variable = financial_amount(plan.pricing_variable_cost, "Variable cost per sale")
            if plan.billing_frequency == "Annual":
                price /= 12
                variable /= 12
            break_even = calculate_break_even(
                str(price),
                str(variable),
                plan.monthly_fixed_costs,
            )
            if break_even["achievable"]:
                pricing_rows.extend(
                    [
                        [
                            "Contribution per sale for break-even",
                            f'{plan.pricing_currency} {break_even["contribution_per_unit"]}',
                        ],
                        [
                            "Contribution margin per sale",
                            f'{break_even["contribution_margin"]}%',
                        ],
                        ["Monthly break-even units", str(break_even["break_even_units"])],
                        [
                            "Break-even revenue",
                            f'{plan.pricing_currency} {break_even["break_even_revenue"]}',
                        ],
                    ]
                )
            else:
                financial_warnings.append(
                    "Break-even cannot be achieved under the saved price and variable-cost assumptions because contribution is zero or negative."
                )
        except FinancialInputError:
            financial_warnings.append("Break-even inputs are incomplete or invalid; no break-even estimate was calculated.")

    pricing_section = _section(
        "Pricing estimates and break-even",
        tables=(
            [_table("Calculated pricing outputs", ["Measure", "Estimate"], pricing_rows)]
            if pricing_rows
            else []
        ),
        paragraphs=financial_warnings,
    )

    expense_rows = []
    for expense in expenses:
        try:
            amount = financial_money(financial_amount(expense.amount, "Expense amount"))
            display_amount = f"{expense.currency} {amount}"
        except FinancialInputError:
            display_amount = f'{expense.currency} {expense.amount} (invalid saved amount)'
        expense_rows.append(
            [expense.name, expense.category, display_amount, expense.frequency, expense.notes]
        )
    expenses_section = _section(
        "Saved expenses",
        tables=(
            [
                _table(
                    "Expense tracker entries",
                    ["Name", "Category", "Amount", "Frequency", "Notes"],
                    expense_rows,
                )
            ]
            if expense_rows
            else []
        ),
        paragraphs=(
            []
            if expense_rows
            else ["No expense entries have been saved."]
        ),
    )

    projection_section = _projection_section(plan)
    return [business_section, pricing_section, expenses_section, projection_section]


def _projection_section(plan):
    required = (
        plan.starting_customers,
        plan.new_customers_per_month,
        plan.monthly_churn_percent,
        plan.average_revenue_per_customer,
        plan.variable_cost_per_customer,
        plan.monthly_fixed_costs,
        plan.initial_startup_costs,
        plan.starting_cash,
    )
    if not all(str(value or "").strip() for value in required):
        return _section(
            "Revenue and cash-flow projection",
            paragraphs=["Projection assumptions are incomplete; no monthly projection is available."],
        )

    try:
        rows = project_months(
            plan.starting_customers,
            plan.new_customers_per_month,
            plan.monthly_churn_percent,
            plan.average_revenue_per_customer,
            plan.variable_cost_per_customer,
            plan.monthly_fixed_costs,
            plan.initial_startup_costs,
            plan.starting_cash,
            int(plan.projection_months),
        )
    except (FinancialInputError, ValueError):
        return _section(
            "Revenue and cash-flow projection",
            paragraphs=["Saved projection assumptions are invalid; no monthly projection was calculated."],
        )

    currency = plan.projection_currency
    customer_rows = [
        [
            f'Month {row["month"]}',
            row["beginning_customers"],
            row["new_customers"],
            row["lost_customers"],
            row["ending_customers"],
        ]
        for row in rows
    ]
    money_rows = [
        [
            f'Month {row["month"]}',
            f'{currency} {row["revenue"]}',
            f'{currency} {row["variable_costs"]}',
            f'{currency} {row["fixed_costs"]}',
            f'{currency} {row["initial_expenses"]}',
            f'{currency} {row["net_result"]}',
            f'{currency} {row["cumulative_cash"]}',
        ]
        for row in rows
    ]
    operating_break_even = next(
        (
            row["month"]
            for row in rows
            if row["revenue"] - row["variable_costs"] - row["fixed_costs"] >= 0
        ),
        None,
    )
    paragraphs = [
        "Customer counts use the saved starting customer total, new customers per month, and rounded monthly churn. Revenue and costs use the saved per-customer estimates; startup costs are included in month one. Cumulative cash begins with saved starting cash."
    ]
    paragraphs.append(
        f"Estimated operating break-even is reached in month {operating_break_even} under these assumptions."
        if operating_break_even is not None
        else "Monthly operating break-even is not reached within this saved projection."
    )
    return _section(
        "Revenue and cash-flow projection",
        paragraphs=paragraphs,
        fields=[
            _field("Projection duration", f"{len(rows)} months"),
            _field("Starting customers", plan.starting_customers),
            _field("New customers per month", plan.new_customers_per_month),
            _field("Monthly churn rate", f"{plan.monthly_churn_percent}%"),
            _field(
                "Average revenue per customer per month",
                _currency_input(currency, plan.average_revenue_per_customer),
            ),
            _field(
                "Variable cost per customer per month",
                _currency_input(currency, plan.variable_cost_per_customer),
            ),
            _field("Starting cash", _currency_input(currency, plan.starting_cash)),
            _field("Monthly fixed costs", _currency_input(currency, plan.monthly_fixed_costs)),
            _field("Initial startup costs", _currency_input(currency, plan.initial_startup_costs)),
        ],
        tables=[
            _table(
                "Monthly customer counts",
                ["Month", "Beginning", "New", "Lost", "Ending"],
                customer_rows,
            ),
            _table(
                "Monthly revenue and cash flow",
                ["Month", "Revenue", "Variable cost", "Fixed cost", "Initial cost", "Net result", "Cumulative cash"],
                money_rows,
            ),
        ],
    )


def _selected_sections(idea, report_type, assessment, related):
    section_builders = {
        "assessment": lambda: _assessment_sections(idea, assessment),
        "validation": lambda: _validation_sections(
            idea, related.get("validation_activities", [])
        ),
        "evidence": lambda: _evidence_sections(
            related.get("idea_assumptions", []),
            related.get("experiments", []),
            related.get("experiment_evidence", []),
        ),
        "competitors": lambda: _competitor_sections(
            idea,
            related.get("competitors", []),
            related.get("research_notes", []),
        ),
        "market": lambda: _market_sections(
            idea,
            related.get("market_personas", []),
            related.get("market_assumptions", []),
        ),
        "financial": lambda: _financial_sections(
            idea, related.get("financial_expenses", [])
        ),
    }
    if report_type == "dossier":
        sections = []
        for key in (
            "assessment",
            "validation",
            "evidence",
            "competitors",
            "market",
            "financial",
        ):
            sections.extend(section_builders[key]())
        return sections
    return section_builders[report_type]()


def build_report(idea, report_type, assessment, related=None, generated_at=None):
    """Return a bounded report document model, or raise for unsupported output."""
    if report_type not in REPORT_TYPES:
        raise ValueError("Unsupported report type.")
    related = related or {}
    report = {
        "title": REPORT_TYPES[report_type],
        "report_type": report_type,
        "idea_name": _text(idea.name),
        "idea_id": idea.id,
        "generated_at": generated_at or datetime.now().astimezone().strftime(
            "%d %B %Y, %H:%M %Z"
        ),
        "sections": _selected_sections(idea, report_type, assessment, related),
        "coverage_notes": related.get("coverage_notes", []),
        "disclaimer": (
            "This report organizes information saved by the user. Assessments, "
            "calculations, and projections are estimates based on stated assumptions, "
            "not verified facts, guarantees of business success, or professional advice."
        ),
    }
    if len(json.dumps(report, ensure_ascii=False, default=str)) > MAX_REPORT_CHARACTERS:
        raise ReportTooLargeError(
            "This report is too large to generate. Reduce the saved content and retry."
        )
    return report
