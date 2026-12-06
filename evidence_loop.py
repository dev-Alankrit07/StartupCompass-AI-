"""Transparent recommendations and progress summaries for the evidence loop."""

from datetime import date, datetime


ASSUMPTION_CATEGORIES = {
    "problem": "Problem",
    "demand": "Customer demand",
    "pricing": "Willingness to pay",
    "cost": "Delivery cost",
    "differentiation": "Alternatives and differentiation",
    "acquisition": "Customer acquisition",
    "other": "Other",
}
IMPORTANCE_LEVELS = {"low", "medium", "high"}
ASSUMPTION_STATUSES = {
    "untested",
    "testing",
    "supported",
    "rejected",
    "inconclusive",
}
EXPERIMENT_METHODS = {
    "interview": "Interview",
    "survey": "Survey",
    "landing_page": "Landing-page test",
    "prototype": "Prototype test",
    "price_test": "Price test",
    "supplier_quote": "Supplier quote",
    "other": "Other",
}
EXPERIMENT_STATUSES = {"planned", "in_progress", "completed", "cancelled"}
EVIDENCE_CONCLUSIONS = {"supported", "rejected", "inconclusive"}

SCORE_THRESHOLDS = {
    "clarify_below": 40,
    "test_assumptions_below": 60,
    "prioritize_evidence_below": 80,
}


def starter_assumptions(idea):
    """Return unverified hypotheses derived from the owner's submitted idea."""
    customer = " ".join(str(getattr(idea, "target_customer", "") or "").split())
    problem = " ".join(str(getattr(idea, "problem", "") or "").split())
    solution = " ".join(str(getattr(idea, "solution", "") or "").split())
    business_model = " ".join(str(getattr(idea, "business_model", "") or "").split())
    customer = customer or "the stated customer group"
    problem = problem or "the stated problem"
    solution = solution or "the proposed solution"
    customer = customer[:120]
    problem = problem[:180]
    solution = solution[:140]
    business_model = business_model[:160]

    return [
        {
            "category": "problem",
            "importance": "high",
            "description": f"{customer} experience the problem: {problem}",
        },
        {
            "category": "demand",
            "importance": "high",
            "description": f"{customer} will make time to try {solution}",
        },
        {
            "category": "pricing",
            "importance": "medium",
            "description": (
                f"Customers will pay under the proposed model: {business_model}"
                if business_model
                else "A defined customer segment is willing to pay for the proposed outcome"
            ),
        },
        {
            "category": "cost",
            "importance": "high",
            "description": "The solution can be delivered at a cost compatible with a sustainable price",
        },
        {
            "category": "differentiation",
            "importance": "medium",
            "description": "Customers prefer the proposed solution over the alternatives they currently use",
        },
    ]


def suggested_experiment(idea):
    """Offer one concrete draft test using only information in the saved idea."""
    submitted = " ".join(
        str(
            getattr(idea, field, "") or ""
        ).casefold()
        for field in ("name", "description", "solution", "problem")
    )
    customer = " ".join(
        str(getattr(idea, "target_customer", "") or "").split()
    ) or "people in the target customer group"
    if any(term in submitted for term in ("shirt", "apparel", "clothing", "t-shirt")):
        return {
            "title": "Show sample designs and compare local printing quotes",
            "method": "prototype",
            "target_group": customer,
            "hypothesis": "Potential buyers select a design, ask for a quote, and the quoted unit cost fits the planned price.",
            "steps": (
                "Prepare three clearly labeled sample designs. Show them to five people from the target group without leading them. "
                "Record each person's preferred design, whether they request a quote, and their price expectations. "
                "Ask two local printers for comparable small-batch quotes; do not place an order."
            ),
            "success_criteria": (
                "Record a selection and price response from all five participants, note how many request a quote, "
                "and compare two supplier quotes with the planned price. These are learning criteria, not a validated market benchmark."
            ),
            "budget": "Keep costs near zero by using mockups; record any actual sample or quote expenses.",
        }
    return {
        "title": "Interview target customers about a recent problem",
        "method": "interview",
        "target_group": customer,
        "hypothesis": "Several people in the target group can describe a recent instance and their current workaround.",
        "steps": (
            "Invite five people who fit the stated target group. Ask each about the last time the problem happened, "
            "what they did, and the time or money involved. Avoid pitching the solution; record observations without personal identifiers."
        ),
        "success_criteria": (
            "Record whether each participant independently describes a recent example and current workaround. "
            "Treat the sample as exploratory, not proof of broad demand."
        ),
        "budget": "Main cost is time; avoid paid recruitment for this initial exploratory test.",
    }


def recommend_next_actions(score, assumptions, experiments, evidence):
    """Recommend actions from saved records; no generated recommendation is evidence."""
    score = max(0, min(100, int(score or 0)))
    assumptions = list(assumptions or [])
    experiments = list(experiments or [])
    evidence = list(evidence or [])

    evidence_by_assumption = {}
    for record in evidence:
        assumption_id = getattr(
            getattr(record, "experiment", None), "assumption_id", None
        )
        if assumption_id is not None:
            evidence_by_assumption.setdefault(assumption_id, []).append(record)

    rejected = [
        assumption
        for assumption in assumptions
        if assumption.status == "rejected"
    ]
    if rejected:
        rejected.sort(
            key=lambda item: (
                item.importance != "high",
                getattr(item, "updated_at", None) or datetime.min,
            )
        )
        assumption = rejected[0]
        category_actions = {
            "problem": (
                "Revisit the problem or customer group",
                "Recorded evidence rejected this problem assumption. Compare the observed examples with the stated customer and revise the problem framing before building.",
            ),
            "demand": (
                "Revisit the target customer or value proposition",
                "The recorded test did not support customer interest. Review who participated, what they currently do, and whether the proposed outcome addresses a real priority.",
            ),
            "pricing": (
                "Run a focused pricing experiment",
                "Participants did not support the current willingness-to-pay assumption. Test a small set of price or packaging options and record actual choices, not just compliments.",
            ),
            "cost": (
                "Review suppliers, delivery cost, and business model",
                "Recorded evidence rejected the cost assumption. Obtain comparable supplier or delivery quotes and recalculate the price and contribution margin.",
            ),
            "differentiation": (
                "Compare the solution with current alternatives",
                "The recorded test did not show a clear preference over alternatives. Observe the existing workaround and test one specific difference customers value.",
            ),
            "acquisition": (
                "Test a narrower, lower-cost acquisition channel",
                "The recorded evidence did not support the acquisition assumption. Compare small, relevant outreach channels and include actual time or cash cost.",
            ),
        }
        title, detail = category_actions.get(
            assumption.category,
            (
                "Revise the rejected assumption",
                "Use the recorded result to change one assumption, then design a new test that could distinguish between possible explanations.",
            ),
        )
        return [{
            "title": title,
            "detail": detail,
            "reason": f"Based on the recorded result for: {assumption.description}",
            "priority": "High",
        }]

    inconclusive = [
        assumption
        for assumption in assumptions
        if assumption.status == "inconclusive"
    ]
    if inconclusive:
        assumption = sorted(
            inconclusive,
            key=lambda item: (
                item.importance != "high",
                getattr(item, "updated_at", None) or datetime.min,
            ),
        )[0]
        return [{
            "title": "Redesign the inconclusive experiment",
            "detail": "Tighten the target participant definition, success criterion, or observation method; repeat with a small, relevant sample before changing the assumption status.",
            "reason": f"The saved evidence is inconclusive for: {assumption.description}",
            "priority": "High" if assumption.importance == "high" else "Medium",
        }]

    open_assumptions = [
        assumption
        for assumption in assumptions
        if assumption.status in {"untested", "testing"}
    ]
    open_assumptions.sort(
        key=lambda item: (
            {"high": 0, "medium": 1, "low": 2}.get(item.importance, 3),
            getattr(item, "updated_at", None) or datetime.min,
        )
    )
    if open_assumptions:
        assumption = open_assumptions[0]
        active_experiment = next(
            (
                item
                for item in experiments
                if item.assumption_id == assumption.id
                and item.status == "in_progress"
            ),
            None,
        )
        planned_experiment = next(
            (
                item
                for item in experiments
                if item.assumption_id == assumption.id
                and item.status == "planned"
            ),
            None,
        )
        if active_experiment:
            return [{
                "title": f"Complete: {active_experiment.title}",
                "detail": "Run the planned steps and record observations against its success criteria. Do not treat activity completion alone as evidence that the assumption is true.",
                "reason": f"This is the active experiment for the highest-priority open assumption: {assumption.description}",
                "priority": "High" if assumption.importance == "high" else "Medium",
            }]
        if planned_experiment:
            return [{
                "title": f"Start: {planned_experiment.title}",
                "detail": "Run the low-cost test with the stated target group and record the actual outcome, including results that do not support the hypothesis.",
                "reason": f"This planned test addresses the highest-priority open assumption: {assumption.description}",
                "priority": "High" if assumption.importance == "high" else "Medium",
            }]
        if assumption.status == "testing":
            action = "Link or create an experiment for this assumption"
            detail = "The assumption is marked as testing, but no planned or active experiment is linked to it. Record the concrete test and its success criteria."
        else:
            action = "Design a small experiment"
            detail = "Choose a low-cost method, define who to involve, and set a success criterion before collecting results."
        return [{
            "title": action,
            "detail": detail,
            "reason": f"Highest-priority unresolved assumption: {assumption.description}",
            "priority": "High" if assumption.importance == "high" else "Medium",
        }]

    if not assumptions:
        if score < SCORE_THRESHOLDS["clarify_below"]:
            title = "Clarify the customer problem and audience"
            detail = "Add a recent example of the problem, identify a narrower customer group, and describe the proposed solution before planning a test."
        elif score < SCORE_THRESHOLDS["test_assumptions_below"]:
            title = "Add critical assumptions and a first experiment"
            detail = "Write down the riskiest beliefs about problem frequency, customer demand, and price, then choose one inexpensive test."
        elif score < SCORE_THRESHOLDS["prioritize_evidence_below"]:
            title = "Add evidence-focused assumptions"
            detail = "Prioritize customer demand, willingness to pay, alternatives, and delivery cost. A detailed idea still needs real-world evidence."
        else:
            title = "Add assumptions before considering a pilot"
            detail = "A high documentation score is not proof of demand. Record the important assumptions and test them before committing to a pilot."
        return [{
            "title": title,
            "detail": detail,
            "reason": f"The submitted idea has a documentation-readiness score of {score}/100, but no evidence-loop assumptions have been recorded.",
            "priority": "High",
        }]

    if score < SCORE_THRESHOLDS["clarify_below"]:
        return [{
            "title": "Clarify the customer problem and audience",
            "detail": "Strengthen the customer, problem, and solution description, then test whether the stated problem occurs in recent real situations.",
            "reason": f"The documentation-readiness score is {score}/100; this score measures submitted detail, not startup success.",
            "priority": "High",
        }]
    if score < SCORE_THRESHOLDS["test_assumptions_below"]:
        return [{
            "title": "Identify critical assumptions",
            "detail": "Separate what is known from what is still a hypothesis and design inexpensive tests for the most important unknowns.",
            "reason": f"The documentation-readiness score is {score}/100 and no untested assumption remains in the tracker.",
            "priority": "Medium",
        }]
    if score < SCORE_THRESHOLDS["prioritize_evidence_below"]:
        return [{
            "title": "Review demand, pricing, alternatives, and unit economics",
            "detail": "Check that saved evidence addresses customer behavior and willingness to pay, then compare estimated delivery costs with actual quotes.",
            "reason": f"The documentation-readiness score is {score}/100; this is a review prompt, not a readiness certification.",
            "priority": "Medium",
        }]
    if not evidence:
        return [{
            "title": "Collect evidence before a pilot",
            "detail": "Record the actual results of a small, low-cost experiment. Consider a limited pilot only after the important assumptions have relevant supporting evidence.",
            "reason": "The score is high, but no experiment evidence has been recorded.",
            "priority": "High",
        }]
    return [{
        "title": "Consider a small, reversible pilot",
        "detail": "Review participant fit, sample limitations, unresolved risks, and delivery costs. Run a limited pilot only if its scope and stop conditions are clear.",
        "reason": "All tracked assumptions have a non-open status and evidence has been recorded; this is a planning prompt, not proof of market demand.",
        "priority": "Medium",
    }]


def dashboard_metrics(assumptions, experiments, evidence, today=None):
    assumptions = list(assumptions or [])
    experiments = list(experiments or [])
    evidence = list(evidence or [])
    today = today or date.today()
    untested = sum(item.status in {"untested", "testing"} for item in assumptions)
    planned = sum(item.status == "planned" for item in experiments)
    completed = sum(item.status == "completed" for item in experiments)
    counts_by_status = {
        status: sum(item.status == status for item in assumptions)
        for status in ("supported", "rejected", "inconclusive")
    }
    months = []
    for offset in range(5, -1, -1):
        month_index = today.year * 12 + today.month - 1 - offset
        year, zero_based_month = divmod(month_index, 12)
        month_number = zero_based_month + 1
        months.append((year, month_number))
    timeline = []
    for year, month in months:
        count = sum(
            getattr(item, "recorded_at", None) is not None
            and item.recorded_at.year == year
            and item.recorded_at.month == month
            for item in evidence
        )
        timeline.append({
            "label": date(year, month, 1).strftime("%b %Y"),
            "count": count,
        })
    max_count = max((item["count"] for item in timeline), default=0)
    for item in timeline:
        item["width"] = round(item["count"] * 100 / max_count) if max_count else 0

    return {
        "assumptions": len(assumptions),
        "untested": untested,
        "planned_experiments": planned,
        "completed_experiments": completed,
        "evidence_records": len(evidence),
        **counts_by_status,
        "timeline": timeline,
        "progress_note": (
            "Activity counts show work recorded in the app; they do not measure evidence quality or prove demand."
        ),
    }
