"""Decimal-safe financial estimates calculated only from user inputs."""

from decimal import (
    Decimal,
    InvalidOperation,
    ROUND_CEILING,
    ROUND_HALF_UP,
    localcontext,
)


CENT = Decimal("0.01")
MAX_VALUE = Decimal("999999999999999999999999")


class FinancialInputError(ValueError):
    """Raised for missing or invalid financial assumptions."""


def amount(value, label, required=True):
    text = (value or "").strip()
    if not text:
        if required:
            raise FinancialInputError(f"{label} is required.")
        return Decimal("0")
    if len(text) > 40:
        raise FinancialInputError(f"{label} is too large.")
    try:
        result = Decimal(text)
    except InvalidOperation as error:
        raise FinancialInputError(f"{label} must be a valid number.") from error
    if not result.is_finite() or result < 0:
        raise FinancialInputError(f"{label} must be a finite, non-negative number.")
    if result > MAX_VALUE:
        raise FinancialInputError(f"{label} is too large to calculate safely.")
    return result


def percent(value, label):
    result = amount(value, label)
    if result > 100:
        raise FinancialInputError(f"{label} must be between 0 and 100.")
    return result


def money(value):
    if not isinstance(value, Decimal):
        value = Decimal(value)
    with localcontext() as context:
        context.prec = 60
        return value.quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_pricing(price, customers, purchases, discount_percent, variable_cost):
    price_value = amount(price, "Proposed price")
    customer_count = amount(customers, "Expected customers")
    purchases_each = amount(purchases, "Expected purchases per customer")
    discount = percent(discount_percent, "Discount")
    variable = amount(variable_cost, "Variable cost per sale")
    with localcontext() as context:
        context.prec = 60
        gross = customer_count * purchases_each * price_value
        net_revenue = gross * (Decimal("1") - discount / Decimal("100"))
        total_variable_cost = customer_count * purchases_each * variable
        contribution = net_revenue - total_variable_cost
    return {
        "gross_revenue": money(gross),
        "revenue_after_discount": money(net_revenue),
        "variable_costs": money(total_variable_cost),
        "contribution": money(contribution),
        "contribution_margin": (
            (contribution / net_revenue * Decimal("100")).quantize(
                CENT, rounding=ROUND_HALF_UP
            )
            if net_revenue > 0
            else Decimal("0.00")
        ),
    }


def project_months(
    starting_customers,
    new_customers_per_month,
    churn_percent,
    revenue_per_customer,
    variable_cost_per_customer,
    monthly_fixed_costs,
    initial_startup_costs,
    starting_cash,
    months,
):
    starts = amount(starting_customers, "Starting customers")
    new = amount(new_customers_per_month, "New customers per month")
    churn = percent(churn_percent, "Monthly churn rate")
    revenue_each = amount(revenue_per_customer, "Monthly revenue per customer")
    variable_each = amount(variable_cost_per_customer, "Variable cost per customer")
    fixed = amount(monthly_fixed_costs, "Monthly fixed costs")
    initial = amount(initial_startup_costs, "Initial startup costs")
    cash = amount(starting_cash, "Starting cash")
    if starts != starts.to_integral_value() or new != new.to_integral_value():
        raise FinancialInputError("Customer counts must be whole numbers.")
    if isinstance(months, bool) or not isinstance(months, int) or not 1 <= months <= 12:
        raise FinancialInputError("Projection duration must be between 1 and 12 months.")

    rows = []
    beginning = int(starts)
    cumulative = money(cash)
    with localcontext() as context:
        context.prec = 60
        for month in range(1, months + 1):
            lost = int(
                (Decimal(beginning) * churn / Decimal("100")).quantize(
                    Decimal("1"), rounding=ROUND_HALF_UP
                )
            )
            ended = max(0, beginning - lost) + int(new)
            revenue = money(Decimal(ended) * revenue_each)
            variable = money(Decimal(ended) * variable_each)
            initial_cost = money(initial if month == 1 else Decimal("0"))
            operating_result = money(revenue - variable - fixed)
            net_result = money(operating_result - initial_cost)
            cumulative = money(cumulative + net_result)
            rows.append({
                "month": month,
                "beginning_customers": beginning,
                "new_customers": int(new),
                "lost_customers": lost,
                "ending_customers": ended,
                "revenue": revenue,
                "variable_costs": variable,
                "fixed_costs": money(fixed),
                "initial_expenses": initial_cost,
                "net_result": net_result,
                "cumulative_cash": cumulative,
            })
            beginning = ended
    return rows


def calculate_break_even(price, variable_cost, monthly_fixed_costs):
    selling_price = amount(price, "Selling price")
    variable = amount(variable_cost, "Variable cost per unit")
    fixed = amount(monthly_fixed_costs, "Monthly fixed costs")
    contribution = money(selling_price - variable)
    margin = (
        (contribution / selling_price * Decimal("100")).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
        if selling_price > 0
        else Decimal("0.00")
    )
    if contribution <= 0:
        return {
            "contribution_per_unit": contribution,
            "contribution_margin": margin,
            "break_even_units": None,
            "break_even_revenue": None,
            "achievable": False,
        }
    units = int((fixed / contribution).to_integral_value(rounding=ROUND_CEILING))
    return {
        "contribution_per_unit": contribution,
        "contribution_margin": margin,
        "break_even_units": units,
        "break_even_revenue": money(Decimal(units) * selling_price),
        "achievable": True,
    }


def annual_to_monthly(amount_value):
    return money(amount_value / Decimal("12"))
