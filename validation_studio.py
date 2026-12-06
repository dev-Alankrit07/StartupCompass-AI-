"""Local, transparent customer-validation content tailored to a saved idea."""

import re


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def _value(idea, field):
    return " ".join(str(getattr(idea, field, "") or "").split())


def _excerpt(value, limit=100):
    if not value:
        return ""
    sentence = _SENTENCE_SPLIT.split(value, maxsplit=1)[0]
    if len(sentence) <= limit:
        return sentence
    shortened = sentence[: limit - 1].rsplit(" ", maxsplit=1)[0]
    return (shortened or sentence[: limit - 1]) + "..."


def generate_validation_kit(idea):
    """Create a local validation kit; no external model or research is used."""
    name = _value(idea, "name") or "your idea"
    customer = _excerpt(_value(idea, "target_customer"), 90) or "people who may experience this problem"
    problem = _excerpt(_value(idea, "problem"), 100) or "the problem you want to understand"
    solution = _excerpt(_value(idea, "solution"), 100) or "your proposed approach"
    alternatives = _excerpt(_value(idea, "competitors"), 100)
    business_model = _excerpt(_value(idea, "business_model"), 100)

    interviews = [
        f"As a {customer}, think about the last time you experienced “{problem}.” What happened from beginning to end?",
        "How often has this happened in the past month or term? Can you recall another recent example?",
        "What part of that experience took the most time, effort, or money?",
        "What did you do to handle it the last time it happened?",
        f"Which tools, services, people, or workarounds do you currently use for “{problem}”?",
        "What have you tried before, and what made you continue or stop using it?",
        "Do you currently spend money or paid time addressing this? What does that involve?",
        "Who else is involved in choosing, using, or paying for a different approach?",
        f"What would make an approach like “{solution}” difficult to try or adopt?",
        "What important question about this problem have I not asked?",
    ]
    follow_ups = [
        "Could you walk me through a specific recent example?",
        "What happened next, and how did you decide what to do?",
        "How did you measure the time, cost, or impact?",
        "Would you be comfortable showing me how you handle it today?",
    ]
    existing_alternatives = (
        f"Begin by asking about the alternatives they actually use; your submission mentioned “{alternatives}.”"
        if alternatives
        else "Ask about products, services, manual workarounds, and choosing to do nothing."
    )
    spending_follow_up = (
        f"If relevant, explore the submitted model assumption “{business_model}” without presenting it as established pricing."
        if business_model
        else "If the person pays for anything today, ask what they paid for and when; do not suggest a price first."
    )

    survey = [
        {
            "type": "multiple_choice",
            "question": "How often have you experienced this problem recently?",
            "choices": ["Daily", "Weekly", "Monthly", "Less than monthly", "Never / not applicable"],
        },
        {
            "type": "multiple_choice",
            "question": "What do you usually do when this problem occurs?",
            "choices": ["Use a product or service", "Use a manual workaround", "Ask another person", "Wait or do nothing", "Other"],
        },
        {
            "type": "short_answer",
            "question": f"Please describe the most recent time this happened to you as a {customer}.",
            "placeholder": "What happened, and what did you do next?",
        },
        {
            "type": "multiple_choice",
            "question": "In the past 3 months, what have you spent to address this problem?",
            "choices": ["Nothing", "Under $10 (or local equivalent)", "$10–$49", "$50–$199", "$200 or more", "Prefer not to say"],
        },
        {
            "type": "short_answer",
            "question": "Which specific products, services, or workarounds have you used, and what was your experience?",
            "placeholder": "Names and concrete examples are helpful; skipping is okay.",
        },
        {
            "type": "multiple_choice",
            "question": "If a new approach addressed this problem, what would you most likely do first?",
            "choices": ["Try a free version", "Join a pilot or waitlist", "Consider paying after seeing it work", "Continue with my current approach", "Not sure"],
        },
        {
            "type": "short_answer",
            "question": "What would you need to see before considering a paid solution?",
            "placeholder": "Describe evidence, features, trust, or results that matter to you.",
        },
    ]

    experiments = [
        {
            "key": "interviews",
            "title": "Customer problem interviews",
            "objective": f"Learn whether {customer.lower()} experience “{problem}” and how they currently respond.",
            "instructions": "Recruit 5 people who fit the target group. Ask about recent behavior and examples; do not pitch during discovery. Record notes without identifying personal details.",
            "time": "Suggested: 2–4 hours over 3–5 days.",
            "cost": "Relative cost: Low (mainly time).",
            "evidence": "Recent examples, reported frequency, impact, current workaround, and whether the story repeats across participants.",
            "criterion": "Suggested criterion: at least 3 of 5 participants independently describe a recent instance of the same core problem. This is a learning threshold, not a benchmark.",
        },
        {
            "key": "landing",
            "title": "Landing-page message test",
            "objective": f"Check whether a clear description of the problem resonates with {customer.lower()}.",
            "instructions": f"Create a simple page describing the problem and one specific next step (for example, request an interview). Share it with a small, relevant audience; do not imply that {name} is already available.",
            "time": "Suggested: 3–6 hours to prepare and observe for 5–7 days.",
            "cost": "Relative cost: Low without paid promotion; avoid paid spend for the first test.",
            "evidence": "Where visitors came from, relevant visits, completed interview requests, and the wording people responded to.",
            "criterion": "Suggested criterion: obtain 5 relevant conversations or sign-ups from the first 50 qualified visits, then investigate why others did not act. Not a verified conversion benchmark.",
        },
        {
            "key": "prototype",
            "title": "Clickable or paper prototype",
            "objective": f"See whether people in the target group can understand a proposed way to address “{problem}.”",
            "instructions": f"Sketch the smallest version of {solution}. Ask 3 people to complete a realistic task while thinking aloud. Observe confusion before explaining the design.",
            "time": "Suggested: 4–8 hours to prepare and run 3 sessions.",
            "cost": "Relative cost: Low; paper or a free design tool may be enough.",
            "evidence": "Task completion, points of confusion, questions asked, and changes participants make to their approach.",
            "criterion": "Suggested criterion: 2 of 3 participants complete the core task without step-by-step coaching, and you identify the biggest usability issue. Learning threshold only.",
        },
        {
            "key": "manual",
            "title": "Manual concierge service test",
            "objective": f"Test whether delivering the core outcome of “{solution}” manually is useful enough for people to use again.",
            "instructions": "Offer the outcome to 1–3 carefully selected participants using existing tools and clear consent. Limit the scope and record the time required to serve each person.",
            "time": "Suggested: 1–2 weeks, including follow-up.",
            "cost": "Relative cost: Low; mainly founder time and basic materials.",
            "evidence": "Whether participants complete the process, return, refer someone, and what manual effort or exception handling is required.",
            "criterion": "Suggested criterion: at least 2 participants complete the service and one returns or asks for it again. Interpret in context; this is not a market guarantee.",
        },
        {
            "key": "payment",
            "title": "Willingness-to-pay test",
            "objective": "Explore who might pay, what they would pay for, and what proof they need before committing.",
            "instructions": "After discussing the customer's current behavior, describe one clearly labeled pilot offer and ask for a concrete next step. Do not charge, take deposits, or claim availability unless you can safely and honestly deliver.",
            "time": "Suggested: 2–5 hours across 5 customer conversations.",
            "cost": "Relative cost: Low; no payment tooling required for the initial conversations.",
            "evidence": "Who controls the budget, existing spend, objections, requested proof, and whether anyone takes a specific follow-up action.",
            "criterion": "Suggested criterion: 2 of 5 qualified buyers agree to a concrete follow-up such as reviewing a pilot scope. Verbal enthusiasm alone does not count as a purchase.",
        },
    ]

    return {
        "idea_name": name,
        "customer": customer,
        "problem": problem,
        "solution": solution,
        "interviews": {
            "questions": interviews,
            "follow_ups": follow_ups,
            "alternatives_follow_up": existing_alternatives,
            "spending_follow_up": spending_follow_up,
        },
        "survey": survey,
        "experiments": experiments,
        "method_note": (
            "Generated with transparent local templates using this saved idea. "
            "Time, cost, sample sizes, and success criteria are suggestions, not verified benchmarks. "
            "No external research or AI model is used."
        ),
    }
