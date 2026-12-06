"""Local hypothesis generation for user-entered competitor information."""

import re


_TOKEN_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_SPLIT_RE = re.compile(r"[,;\n]+")


def _clean(value):
    return " ".join(str(value or "").split())


def _tokens(*values):
    return {
        token.casefold()
        for value in values
        for token in _TOKEN_RE.findall(value or "")
        if len(token) > 3
    }


def analyze_differentiation(idea, competitors):
    """Summarize user-provided competitor data as hypotheses, never market facts."""
    idea_solution = _clean(getattr(idea, "solution", ""))
    idea_problem = _clean(getattr(idea, "problem", ""))
    idea_customer = _clean(getattr(idea, "target_customer", ""))
    idea_description = _clean(getattr(idea, "description", ""))

    feature_sets = []
    competitors_with_data = []
    for competitor in competitors:
        features = _clean(competitor.features)
        parsed_features = [
            item.strip()
            for item in _SPLIT_RE.split(features)
            if item.strip()
        ]
        if parsed_features:
            feature_sets.append(
                {feature.casefold() for feature in parsed_features}
            )
        competitors_with_data.append(competitor)

    common_features = []
    if feature_sets:
        shared = set.intersection(*feature_sets) if len(feature_sets) > 1 else feature_sets[0]
        common_features = sorted(shared, key=str.casefold)[:6]

    customer_tokens = _tokens(idea_customer)
    served_customers = set()
    for competitor in competitors_with_data:
        served_customers.update(_tokens(competitor.target_customers))
    customer_gap_tokens = sorted(customer_tokens - served_customers)[:8]

    potential_gaps = []
    if not competitors_with_data:
        potential_gaps.append(
            "No competitors are recorded yet. Add researched alternatives before drawing comparison-based conclusions."
        )
    elif not any(_clean(item.target_customers) for item in competitors_with_data):
        potential_gaps.append(
            "Competitor target-customer fields are empty. Research who each alternative actually serves."
        )
    elif customer_gap_tokens:
        potential_gaps.append(
            "The entered target-customer wording includes terms not present in the competitors' audience descriptions "
            f"({', '.join(customer_gap_tokens)}). This may indicate an underserved segment, or simply missing competitor data."
        )
    else:
        potential_gaps.append(
            "The entered audience descriptions share terms. Look for needs or contexts that existing options do not address."
        )

    described_limitations = [
        item for item in competitors_with_data if _clean(item.weaknesses)
    ]
    if described_limitations:
        potential_gaps.append(
            "User-entered competitor limitation notes may point to needs worth testing: "
            + "; ".join(
                f"{item.name}: {_clean(item.weaknesses)[:150]}"
                for item in described_limitations[:3]
            )
        )
    else:
        potential_gaps.append(
            "No competitor limitations are recorded. Ask prospective customers what frustrates them about current alternatives."
        )

    idea_terms = _tokens(idea_solution, idea_problem, idea_description)
    differentiators = []
    unique_features = []
    per_competitor = {}
    for competitor in competitors_with_data:
        competitor_terms = _tokens(
            competitor.description,
            competitor.features,
            competitor.target_customers,
        )
        distinct_terms = idea_terms - competitor_terms
        if distinct_terms:
            terms = sorted(distinct_terms)[:5]
            unique_features.append((competitor.name, terms))
            per_competitor[competitor.id] = (
                f"Your submitted idea text includes “{', '.join(terms)}” where this competitor's "
                "entered description does not. Verify whether this reflects a real difference customers value."
            )
        else:
            per_competitor[competitor.id] = (
                "The entered text does not reveal a distinct angle. Compare actual customer outcomes and verify with current sources."
            )

    if unique_features:
        name, terms = unique_features[0]
        differentiators.append(
            f"Test whether your stated approach around {', '.join(terms)} matters to customers when compared with {name}. "
            "This is a language-based hypothesis, not evidence that the competitor lacks those capabilities."
        )
    else:
        differentiators.append(
            "Describe one customer outcome in your solution that can be compared with each alternative; submitted text is too limited to identify a defensible difference."
        )

    if idea_customer:
        differentiators.append(
            f"Test a narrower experience for “{idea_customer[:180]}” rather than claiming to serve everyone better."
        )
    if idea_problem:
        differentiators.append(
            f"Explore a workflow focused on “{idea_problem[:180]}” and verify that customers consider this problem important."
        )
    if len(differentiators) < 3:
        differentiators.append(
            "Consider a different delivery approach, service level, or onboarding experience only if interviews show customers value it."
        )

    questions = [
        "Which alternative did each customer actually use most recently, and what did they do with it?",
        "What is the original source and date for each feature, pricing, strength, and limitation claim?",
        "Which customer segment or use case is not represented in the current competitor notes?",
        "What would make a customer switch, and what would make switching too costly or risky?",
        "Are listed prices current, comparable, and for the same plan or customer type?",
    ]
    actions = [
        {
            "title": "Verify the comparison with primary sources",
            "detail": "Review current product pages, documentation, and public pricing, then store each source and the date checked.",
        },
        {
            "title": "Ask customers about their real alternatives",
            "detail": "In interviews, ask what they used the last time the problem occurred and what they liked or disliked about that experience.",
        },
        {
            "title": "Test one differentiation hypothesis",
            "detail": "Choose one potential gap above, show a small prototype or service test to target customers, and record observed behavior rather than relying only on stated preference.",
        },
    ]
    if common_features:
        common_summary = common_features
    else:
        common_summary = []

    return {
        "common_features": common_summary,
        "per_competitor": per_competitor,
        "potential_gaps": potential_gaps[:3],
        "differentiators": differentiators[:3],
        "research_questions": questions,
        "actions": actions,
        "note": (
            "All comparisons and differentiation suggestions are hypotheses derived only from the information entered here. "
            "No competitor websites are fetched, and no claims about market share, ratings, prices, or market facts are independently verified."
        ),
        "has_competitors": bool(competitors_with_data),
    }
