"""Transparent, assumption-based market sizing and research suggestions."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext


CENT = Decimal("0.01")
MAX_VALUE = Decimal("999999999999999999999999")


class MarketInputError(ValueError):
    """Raised when a market-sizing value is missing or invalid."""


def parse_nonnegative_decimal(value, label, required=False):
    value = (value or "").strip()
    if not value:
        if required:
            raise MarketInputError(f"{label} is required.")
        return None
    if len(value) > 40:
        raise MarketInputError(f"{label} is too large.")
    try:
        parsed = Decimal(value)
    except InvalidOperation as error:
        raise MarketInputError(f"{label} must be a valid number.") from error
    if not parsed.is_finite():
        raise MarketInputError(f"{label} must be a finite number.")
    if parsed < 0:
        raise MarketInputError(f"{label} cannot be negative.")
    if parsed > MAX_VALUE:
        raise MarketInputError(f"{label} is too large to calculate safely.")
    return parsed


def _percentage(value, label, required=True):
    percentage = parse_nonnegative_decimal(value, label, required)
    if percentage is not None and percentage > 100:
        raise MarketInputError(f"{label} must be between 0 and 100.")
    return percentage


def _money(value):
    with localcontext() as context:
        context.prec = 60
        return value.quantize(CENT, rounding=ROUND_HALF_UP)


def _serialize_calculation(tam, serviceable_percentage, obtainable_percentage):
    with localcontext() as context:
        context.prec = 60
        sam = _money(tam * serviceable_percentage / Decimal("100"))
        som = _money(sam * obtainable_percentage / Decimal("100"))
    return {"tam": _money(tam), "sam": sam, "som": som}


def calculate_bottom_up(customers, annual_spend, serviceable_percentage, obtainable_percentage):
    """Calculate TAM, SAM and SOM from customer count and annual spend."""
    customer_count = parse_nonnegative_decimal(customers, "Potential customers", True)
    if customer_count != customer_count.to_integral_value():
        raise MarketInputError("Potential customers must be a whole number.")
    spend = parse_nonnegative_decimal(annual_spend, "Annual spend per customer", True)
    serviceable = _percentage(serviceable_percentage, "Serviceable percentage")
    obtainable = _percentage(obtainable_percentage, "Obtainable percentage")
    if customer_count > MAX_VALUE or spend > MAX_VALUE:
        raise MarketInputError("Inputs are too large to calculate safely.")
    with localcontext() as context:
        context.prec = 60
        tam = customer_count * spend
        if tam > MAX_VALUE:
            raise MarketInputError("Calculated TAM is too large to display safely.")
        result = _serialize_calculation(tam, serviceable, obtainable)
    result.update({
        "method": "bottom_up",
        "inputs": {
            "potential_customers": customer_count,
            "annual_spend": spend,
            "serviceable_percentage": serviceable,
            "obtainable_percentage": obtainable,
        },
        "formulas": [
            "TAM = potential customers x expected annual spend per customer",
            "SAM = TAM x serviceable percentage / 100",
            "SOM = SAM x obtainable percentage / 100",
        ],
    })
    return result


def calculate_top_down(market_size, serviceable_percentage, obtainable_percentage):
    """Calculate SAM and SOM from an entered TAM and percentages."""
    tam = parse_nonnegative_decimal(market_size, "Entered total market size (TAM)", True)
    serviceable = _percentage(serviceable_percentage, "Serviceable percentage")
    obtainable = _percentage(obtainable_percentage, "Obtainable percentage")
    result = _serialize_calculation(tam, serviceable, obtainable)
    result.update({
        "method": "top_down",
        "inputs": {
            "market_size": tam,
            "serviceable_percentage": serviceable,
            "obtainable_percentage": obtainable,
        },
        "formulas": [
            "TAM = total market size entered by you",
            "SAM = TAM x serviceable percentage / 100",
            "SOM = SAM x obtainable percentage / 100",
        ],
    })
    return result


def generate_market_recommendations(idea):
    """Suggest research actions using idea text, without inventing evidence."""
    segment = (idea.target_customer or "").strip() or "the customer segment you described"
    problem = (idea.problem or "").strip() or "the problem in your idea"
    solution = (idea.solution or "").strip() or "your proposed solution"
    name = (idea.name or "").strip() or "this idea"
    return [
        {
            "title": "Interview people in the stated customer segment",
            "detail": (
                f"Recruit people who match “{segment}” and ask for recent examples "
                f"of how they handled “{problem}”. Ask about past behavior rather "
                "than whether they like the proposed idea."
            ),
        },
        {
            "title": "Find credible reports without assuming their figures apply",
            "detail": (
                f"Search library databases, industry associations, and named "
                f"research publishers for reports related to {segment}. Record the "
                "publication date, geography, population, methodology, and whether "
                "the report measures the same market as your idea."
            ),
        },
        {
            "title": "Check official statistics and public datasets",
            "detail": (
                f"Look for official population, business, or sector datasets that "
                f"describe {segment} in your intended service area. Record the "
                "dataset owner, release date, definitions, and applicable geography."
            ),
        },
        {
            "title": "Rebuild the market-size estimate from explicit assumptions",
            "detail": (
                f"For {name}, document the source and date behind customer counts, "
                "annual spending, and serviceable percentages. Compare the bottom-up "
                "calculation with any independent top-down source; investigate large "
                "differences instead of averaging them."
            ),
        },
        {
            "title": "Look for underserved segments and alternatives",
            "detail": (
                f"Compare how different groups currently address “{problem}”, "
                f"including manual workarounds and doing nothing. Test whether "
                f"{solution} addresses a meaningful unmet need for a specific group."
            ),
        },
        {
            "title": "Check regulations that apply to the market",
            "detail": (
                f"Identify the product category, customer location, and data or "
                f"transactions involved in {name}. Check the relevant government "
                "regulator's current guidance or consult a qualified professional; "
                "requirements depend on jurisdiction and implementation."
            ),
        },
    ]
