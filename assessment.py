"""Transparent, local-only startup idea assessment rules.

Scores describe how much useful detail and early evidence was submitted.
They are not predictions of market demand or business success.
"""

import re


_WORD_RE = re.compile(r"[a-z0-9]+", re.IGNORECASE)
_NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_CURRENCY_RE = re.compile(r"[$₹€£]\s*\d+|\b(?:usd|inr|eur|gbp)\s*\d+", re.IGNORECASE)
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def _text(idea: object, field: str) -> str:
    value = getattr(idea, field, "") or ""
    return " ".join(str(value).split())


def _has_any(text: str, terms: tuple[str, ...]) -> bool:
    lowered = text.casefold()
    return any(term in lowered for term in terms)


def _has_reported_validation(text: str) -> bool:
    lowered = text.casefold()
    planned_or_denied = re.search(
        r"\b(?:no|not|never|haven't|hasn't|have not|has not|"
        r"plan to|planning to|will|intend to|want to)\b"
        r".{0,45}\b(?:interview|survey|test|pilot|prototype|waitlist|"
        r"sign.?up|pre.?order|feedback)\b",
        lowered,
    )
    if planned_or_denied:
        return False

    reported_activity = re.search(
        r"\b(?:interviewed|surveyed|tested|piloted|observed|launched|"
        r"conducted|received|reported|told us|signed up|purchased|paid|used by)\b"
        r"|\b\d+\s+(?:interviews|customers|users|responses|signups|sales|trials)\b",
        lowered,
    )
    return reported_activity is not None


def _excerpt(text: str, limit: int = 115) -> str:
    if not text:
        return ""
    first_sentence = _SENTENCE_RE.split(text, maxsplit=1)[0].strip()
    if len(first_sentence) <= limit:
        return first_sentence
    shortened = first_sentence[: limit - 1].rsplit(" ", maxsplit=1)[0]
    return (shortened or first_sentence[: limit - 1]) + "..."


def _score_explanation(score: int, high: str, medium: str, low: str) -> str:
    if score >= 75:
        return high
    if score >= 45:
        return medium
    return low


def assess_idea(idea: object) -> dict:
    """Return a detailed assessment derived only from the submitted fields."""
    name = _text(idea, "name") or "Your idea"
    description = _text(idea, "description")
    target = _text(idea, "target_customer")
    problem = _text(idea, "problem")
    solution = _text(idea, "solution")
    competitors = _text(idea, "competitors")
    validation = _text(idea, "validation_evidence")
    business_model = _text(idea, "business_model")

    problem_terms = (
        "often", "daily", "weekly", "monthly", "every ", "hours", "minutes",
        "cost", "lose", "spend", "struggle", "difficult", "cannot", "can't",
        "miss", "delay", "frustrat", "waste",
    )
    situation_terms = (
        "when ", "during ", "before ", "after ", "because ", "for example",
        "such as", "currently", "today",
    )
    impact_terms = (
        "time", "money", "cost", "stress", "miss", "lose", "delay",
        "frustrat", "waste", "revenue",
    )
    problem_score = (
        (25 if len(problem) >= 20 else 0)
        + (20 if len(problem) >= 80 else 0)
        + (15 if len(problem) >= 180 else 0)
        + (15 if _has_any(problem, problem_terms) else 0)
        + (15 if _has_any(problem, situation_terms) else 0)
        + (10 if _has_any(problem, impact_terms) else 0)
    )
    problem_missing = []
    if len(problem) < 80:
        problem_missing.append("Add a recent, specific example of the problem.")
    if not _has_any(problem, problem_terms):
        problem_missing.append("Estimate how often it happens and the time, cost, or effort involved.")
    if not _has_any(problem, situation_terms):
        problem_missing.append("Describe the situation in which customers encounter it.")
    problem_missing = problem_missing[:2]
    problem_recommendations = [
        {
            "title": "Document one recent occurrence",
            "detail": (
                f"Ask a target customer to walk through the last time "
                f"they experienced “{_excerpt(problem, 75) or 'this problem'}.” "
                "Capture what happened, how often it happens, and what it cost them."
            ),
        },
        {
            "title": "Measure the current workaround",
            "detail": (
                "Record the time, money, or effort customers currently spend "
                "on the problem before deciding whether a new solution is valuable."
            ),
        },
    ]

    audience_terms = (
        "student", "college", "university", "parent", "teacher", "freelancer",
        "employee", "owner", "manager", "small business", "team", "age ",
        "years old", "located", "looking for", "working in", "who ",
    )
    buying_terms = ("pay", "buy", "purchase", "choose", "decision", "budget", "use ")
    target_score = (
        (25 if len(target) >= 10 else 0)
        + (20 if len(target) >= 30 else 0)
        + (15 if len(target) >= 60 else 0)
        + (20 if _has_any(target, audience_terms) else 0)
        + (10 if _has_any(target, ("who ", "that ", "with ", "looking for", "working in")) else 0)
        + (10 if _has_any(target, buying_terms) else 0)
    )
    target_missing = []
    if len(target) < 30:
        target_missing.append("Narrow the audience to a specific role, situation, or customer group.")
    if not _has_any(target, buying_terms):
        target_missing.append("Identify who uses the product and who would decide or pay for it.")
    if not _has_any(target, ("who ", "that ", "with ", "looking for", "working in")):
        target_missing.append("Add a context or behavior that distinguishes this group.")
    target_missing = target_missing[:2]
    target_recommendations = [
        {
            "title": "Choose one first customer segment",
            "detail": (
                f"Start with the group you named — “{_excerpt(target, 85) or 'your target customers'}” — "
                "and add a defining context such as role, location, frequency of need, or current behavior."
            ),
        },
        {
            "title": "Separate user from buyer",
            "detail": (
                "Write down who experiences the problem, who chooses a solution, "
                "and who controls the budget. They may be different people."
            ),
        },
    ]

    solution_action_terms = (
        "app", "platform", "service", "tool", "marketplace", "connect",
        "automate", "provide", "offer", "deliver", "help", "enable",
        "software", "subscription", "booking", "matching", "recommend",
    )
    problem_words = {
        word.casefold()
        for word in _WORD_RE.findall(problem)
        if len(word) > 4
    }
    solution_words = {
        word.casefold()
        for word in _WORD_RE.findall(solution)
        if len(word) > 4
    }
    shared_words = problem_words.intersection(solution_words)
    description_words = {
        word.casefold()
        for word in _WORD_RE.findall(description)
        if len(word) > 4
    }
    idea_overlap = solution_words.intersection(description_words)
    solution_score = (
        (20 if len(solution) >= 20 else 0)
        + (20 if len(solution) >= 80 else 0)
        + (15 if len(solution) >= 180 else 0)
        + (20 if _has_any(solution, solution_action_terms) else 0)
        + (15 if shared_words else 0)
        + (10 if idea_overlap else 0)
        + (10 if _has_any(solution, ("instead of", "so that", "by ", "through", "without")) else 0)
    )
    solution_missing = []
    if len(solution) < 80:
        solution_missing.append("Explain the first steps a customer would take to use the solution.")
    if not _has_any(solution, solution_action_terms):
        solution_missing.append("Name the product or service mechanism, not only the intended benefit.")
    if not shared_words:
        solution_missing.append("Connect the solution's main activity to the problem described.")
    solution_missing = solution_missing[:2]
    solution_recommendations = [
        {
            "title": "Describe a simple customer journey",
            "detail": (
                f"Using “{_excerpt(solution, 75) or 'your proposed solution'}” as a starting point, "
                "write the first three actions a customer would take and the outcome of each."
            ),
        },
        {
            "title": "Test the smallest version of the solution",
            "detail": (
                "Offer the core outcome manually to one potential customer before "
                "building software or investing in a full product."
            ),
        },
    ]

    validation_signal_terms = (
        "paid", "purchased", "signed up", "signup", "conversion",
        "returned", "repeat", "completed", "booked", "deposit",
    )
    has_reported_validation = _has_reported_validation(validation)
    validation_score = 0
    if has_reported_validation:
        validation_score = (
            20
            + (15 if len(validation) >= 80 else 0)
            + (30 if has_reported_validation else 0)
            + (15 if _NUMBER_RE.search(validation) else 0)
            + (10 if _has_any(validation, validation_signal_terms) else 0)
            + (10 if _has_any(validation, ("last month", "last week", "in ", "among", "from ", "with ")) else 0)
        )
    validation_missing = []
    if not validation:
        validation_missing.append("No customer interviews, tests, or other validation evidence was entered.")
    elif not has_reported_validation:
        validation_missing.append("Clarify what real customers did or said; plans to test are not results.")
    if not _NUMBER_RE.search(validation):
        validation_missing.append("Record a count, date, conversion, or other observable result.")
    validation_missing = validation_missing[:2]
    validation_recommendations = [
        {
            "title": "Run five problem interviews",
            "detail": (
                f"Recruit people matching “{_excerpt(target, 70) or 'your target customers'}.” "
                f"Ask about their last experience with “{_excerpt(problem, 65) or 'the problem'},” "
                "and record examples rather than hypothetical interest."
            ),
        },
        {
            "title": "Keep a small evidence log",
            "detail": (
                "For each conversation or test, record the date, participant profile, "
                "what they did, and what changed your assumptions. Do not treat an intention as a result."
            ),
        },
    ]

    comparison_terms = (
        "compare", "compared", "difference", "different", "alternative",
        "manual", "spreadsheet", "price", "feature", "switch", "gap",
        "advantage", "weakness", "currently use",
    )
    competitor_score = (
        (15 if len(competitors) >= 5 else 0)
        + (20 if len(competitors) >= 30 else 0)
        + (15 if len(competitors) >= 100 else 0)
        + (20 if _has_any(competitors, comparison_terms) else 0)
        + (15 if _has_any(competitors, ("customer", "user", "market", "review", "research")) else 0)
        + (15 if _has_any(competitors, ("manual", "spreadsheet", "do nothing", "existing", "workaround")) else 0)
    )
    competitor_missing = []
    if not competitors:
        competitor_missing.append("No direct competitors or current alternatives were listed.")
    elif len(competitors) < 30:
        competitor_missing.append("Add how each named alternative serves the customer today.")
    if not _has_any(competitors, comparison_terms):
        competitor_missing.append("Compare strengths, gaps, pricing, or switching costs instead of only listing names.")
    competitor_missing = competitor_missing[:2]
    competitor_recommendations = [
        {
            "title": "Map direct and indirect alternatives",
            "detail": (
                f"{'Begin with the alternatives you named: ' + _excerpt(competitors, 85) + '. ' if competitors else 'Begin with the problem and customer group you described. '}"
                "Include manual workarounds, spreadsheets, and the option of doing nothing."
            ),
        },
        {
            "title": "Ask customers what they used most recently",
            "detail": (
                "Search product directories and relevant communities for tools in this space, "
                "then verify with customers which alternatives they actually use and why."
            ),
        },
    ]

    monetization_terms = (
        "price", "pricing", "charge", "paid", "pay ", "revenue", "subscription",
        "commission", "fee", "sell", "sales", "per month", "per user", "freemium",
    )
    payer_terms = ("customer pays", "users pay", "businesses pay", "buyer", "payer", "per user", "per month")
    cost_terms = ("cost", "expense", "margin", "acquisition", "distribution", "delivery", "support")
    business_score = (
        (20 if len(business_model) >= 20 else 0)
        + (15 if len(business_model) >= 80 else 0)
        + (25 if _has_any(business_model, monetization_terms) else 0)
        + (15 if _has_any(business_model, payer_terms) else 0)
        + (15 if _has_any(business_model, cost_terms) else 0)
        + (10 if _CURRENCY_RE.search(business_model) or _NUMBER_RE.search(business_model) else 0)
    )
    business_missing = []
    if not business_model:
        business_missing.append("No pricing, revenue, or payer information was entered.")
    elif not _has_any(business_model, monetization_terms):
        business_missing.append("Explain how the idea could generate revenue, if applicable.")
    if not _has_any(business_model, payer_terms):
        business_missing.append("Identify who pays, what they pay for, and how often.")
    if not _has_any(business_model, cost_terms):
        business_missing.append("Estimate the largest delivery, support, or customer-acquisition costs.")
    business_missing = business_missing[:2]
    business_recommendations = [
        {
            "title": "Write down a testable first revenue hypothesis",
            "detail": (
                "State who would pay, what they receive, and a plausible price or payment "
                "frequency. Treat it as a hypothesis until tested with customers."
            ),
        },
        {
            "title": "List the costs required to serve one customer",
            "detail": (
                "Estimate delivery, support, and customer-acquisition costs, then identify "
                "which assumption could most change the economics."
            ),
        },
    ]

    categories = [
        {
            "key": "problem",
            "title": "Problem clarity",
            "score": min(problem_score, 100),
            "explanation": _score_explanation(
                problem_score,
                "The problem includes useful context and impact details. Confirm these details with customers.",
                "A problem is described, but its frequency, setting, or impact could be clearer.",
                "The problem statement has limited detail, so its context and impact remain uncertain.",
            ),
            "missing": problem_missing,
            "recommendations": problem_recommendations,
        },
        {
            "key": "customer",
            "title": "Target customer specificity",
            "score": min(target_score, 100),
            "explanation": _score_explanation(
                target_score,
                "The audience has several identifying details. Verify that this group experiences the problem consistently.",
                "A starting audience is named, but it may still include customers with different needs.",
                "The audience description is broad or too brief to guide recruiting and product decisions.",
            ),
            "missing": target_missing,
            "recommendations": target_recommendations,
        },
        {
            "key": "solution",
            "title": "Proposed solution",
            "score": min(solution_score, 100),
            "explanation": _score_explanation(
                solution_score,
                "The solution describes a concrete approach. Validate that customers prefer it to their current workaround.",
                "A solution is present, but its mechanism or connection to the stated problem needs more detail.",
                "The proposed solution needs more explanation before it can be meaningfully tested.",
            ),
            "missing": solution_missing,
            "recommendations": solution_recommendations,
        },
        {
            "key": "validation",
            "title": "Market validation readiness",
            "score": min(validation_score, 100),
            "explanation": _score_explanation(
                validation_score,
                "The submission includes reported customer activity and measurable details. These are user-provided, not independently verified.",
                "Some validation activity is described, but the sample or observable outcome needs clarification.",
                "There is little reported customer evidence yet. This measures evidence submitted, not market demand.",
            ),
            "missing": validation_missing,
            "recommendations": validation_recommendations,
        },
        {
            "key": "competition",
            "title": "Competition awareness",
            "score": min(competitor_score, 100),
            "explanation": _score_explanation(
                competitor_score,
                "Alternatives and comparison details are included. Confirm the findings with customers and current sources.",
                "Some alternatives are named, but their trade-offs or customer usage need more research.",
                "Little competitor or substitute information was submitted; customers may already use other ways to solve this.",
            ),
            "missing": competitor_missing,
            "recommendations": competitor_recommendations,
        },
        {
            "key": "business_model",
            "title": "Business model readiness",
            "score": min(business_score, 100),
            "explanation": _score_explanation(
                business_score,
                "A payer, monetization approach, and some operating assumptions are described. Validate them before relying on them.",
                "A possible revenue approach appears, but the payer, pricing, or costs need more definition.",
                "No clear revenue or cost assumptions were submitted. This is an information gap, not a verdict on viability.",
            ),
            "missing": business_missing,
            "recommendations": business_recommendations,
        },
    ]

    overall_score = (sum(category["score"] for category in categories) + 3) // len(categories)
    lowest = sorted(categories, key=lambda category: category["score"])
    label = (
        "Evidence taking shape" if overall_score >= 75
        else "Useful next questions identified" if overall_score >= 45
        else "Early-stage idea"
    )

    strengths = []
    if problem:
        strengths.append({
            "title": "A customer problem is on the table",
            "detail": (
                f"You described: “{_excerpt(problem)}.” "
                "That gives interviews a concrete starting point."
            ),
        })
    else:
        strengths.append({
            "title": "A clear discovery opportunity",
            "detail": "The problem field is blank, so the first useful step is to learn about a specific customer difficulty.",
        })
    if target:
        strengths.append({
            "title": "An initial audience is identified",
            "detail": (
                f"The submission names “{_excerpt(target)}.” "
                "Use this group to recruit focused discovery conversations."
            ),
        })
    else:
        strengths.append({
            "title": "A clear discovery opportunity",
            "detail": "The target-customer field is blank, making audience selection a useful first research task.",
        })
    if validation:
        strengths.append({
            "title": "Customer evidence was reported",
            "detail": (
                f"You entered: “{_excerpt(validation)}.” "
                "Keep the evidence traceable to actual conversations or observed behavior."
            ),
        })
    elif solution:
        strengths.append({
            "title": "There is a solution hypothesis to test",
            "detail": (
                f"The proposed approach is: “{_excerpt(solution)}.” "
                "It can be tested in a small, manual form before building."
            ),
        })
    else:
        strengths.append({
            "title": "A clear discovery opportunity",
            "detail": "The solution field is blank, so you can first explore what customers already do to address the problem.",
        })

    risks = []
    for category in lowest[:3]:
        gap = category["missing"][0] if category["missing"] else category["recommendations"][0]["detail"]
        risks.append({
            "title": category["title"],
            "detail": gap,
        })

    recommendations_by_category = [
        recommendation
        for category in lowest
        for recommendation in category["recommendations"]
    ]
    action_plan = []
    for index, recommendation in enumerate(recommendations_by_category[:5]):
        action_plan.append({
            **recommendation,
            "priority": "Start now" if index == 0 else "Next" if index < 3 else "Then",
        })

    problem_anchor = _excerpt(problem, 85) or "the problem you described"
    customer_anchor = _excerpt(target, 85) or "people who may experience this problem"
    interview_questions = [
        f"Tell me about the last time you experienced “{problem_anchor}.” What happened?",
        f"What do you currently do when this happens, and who is involved?",
        "How often has this happened recently? Can you recall a specific example?",
        "What is most difficult about the current approach, and what does it cost in time, money, or effort?",
        "What have you already tried, and why did you keep or stop using it?",
        "Who would decide to use or pay for a different approach, and what would they need to see first?",
    ]

    validation_experiments = [
        {
            "title": "Problem interviews",
            "detail": (
                f"Speak with five people matching “{customer_anchor}.” Ask about past behavior "
                f"around “{problem_anchor}”; do not pitch the solution during the first questions."
            ),
        },
        {
            "title": "Manual concierge test",
            "detail": (
                f"Deliver the core outcome implied by “{_excerpt(solution, 70) or 'your solution'}” "
                "manually for one or two customers, then record time spent and whether they return."
            ),
        },
        {
            "title": "Simple landing-page message test",
            "detail": (
                f"Describe the problem for “{_excerpt(target, 65) or 'your target customers'}” "
                "and invite a concrete next step such as a short interview. Track real responses; "
                "do not treat page visits alone as proof of demand."
            ),
        },
        {
            "title": "Willingness-to-pay conversation",
            "detail": (
                "After learning about current behavior, discuss a specific price or paid pilot "
                "and ask what the customer would need to approve it. Do not count hypothetical interest as a sale."
            ),
        },
    ]

    if competitors:
        competitor_search = (
            f"Start with “{_excerpt(competitors, 95)},” then compare each alternative's "
            "target user, price, core workflow, and customer complaints."
        )
    else:
        competitor_search = (
            f"Search for tools and workarounds used by “{_excerpt(target, 65) or 'your target customers'}” "
            f"to address “{_excerpt(problem, 65) or 'this problem'}.” Include manual options and doing nothing."
        )
    competitor_research = [
        {
            "title": "Build a direct and indirect alternatives list",
            "detail": competitor_search,
        },
        {
            "title": "Compare evidence, not just feature lists",
            "detail": (
                "Use current product pages, public pricing, reviews, and customer interviews "
                "to record what each alternative does well, where it falls short, and why people switch."
            ),
        },
        {
            "title": "Ask customers to show their current workflow",
            "detail": (
                "Ask which product, service, spreadsheet, person, or manual process they used most recently. "
                "This surfaces substitutes that a web search may miss."
            ),
        },
    ]

    summary = (
        f"{name} scores {overall_score}/100 on a rule-based documentation and evidence-readiness checklist. "
        f"The strongest current submission area is {max(categories, key=lambda item: item['score'])['title'].lower()}, "
        f"while {lowest[0]['title'].lower()} is the first area to investigate. "
        "The score describes information provided; it does not verify market demand or predict business success."
    )

    return {
        "score": overall_score,
        "label": label,
        "summary": summary,
        "categories": categories,
        "strengths": strengths[:3],
        "risks": risks[:3],
        "action_plan": action_plan,
        "interview_questions": interview_questions,
        "experiments": validation_experiments,
        "competitor_research": competitor_research,
        "method_note": (
            "This assessment is generated by transparent local rules from the information submitted. "
            "No AI model, external research, customer interviews, or market data are used or independently verified."
        ),
    }
