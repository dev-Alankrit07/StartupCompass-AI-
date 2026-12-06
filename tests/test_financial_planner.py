import unittest
from decimal import Decimal

from app import FinancialExpense, FinancialPlan, StartupIdea, User, app, db
from financial_planner import (
    FinancialInputError,
    calculate_break_even,
    calculate_pricing,
    project_months,
)
from test_support import create_logged_in_user, post_with_csrf


class FinancialCalculatorTests(unittest.TestCase):
    def test_pricing_calculates_revenue_and_contribution(self):
        result = calculate_pricing("20", "50", "2", "10", "4")

        self.assertEqual(result["gross_revenue"], Decimal("2000.00"))
        self.assertEqual(result["revenue_after_discount"], Decimal("1800.00"))
        self.assertEqual(result["variable_costs"], Decimal("400.00"))
        self.assertEqual(result["contribution"], Decimal("1400.00"))
        self.assertEqual(result["contribution_margin"], Decimal("77.78"))

    def test_pricing_rejects_negative_and_invalid_percentages_and_handles_zero(self):
        with self.assertRaises(FinancialInputError):
            calculate_pricing("-1", "2", "1", "0", "0")
        with self.assertRaises(FinancialInputError):
            calculate_pricing("1", "2", "1", "101", "0")
        zero = calculate_pricing("0", "0", "0", "0", "0")
        self.assertEqual(zero["contribution"], Decimal("0.00"))
        self.assertEqual(zero["contribution_margin"], Decimal("0.00"))

    def test_projection_and_cashflow(self):
        rows = project_months("10", "5", "10", "20", "3", "100", "200", "1000", 2)
        self.assertEqual(
            [rows[0][key] for key in (
                "beginning_customers", "new_customers", "lost_customers",
                "ending_customers", "revenue", "variable_costs", "fixed_costs",
                "initial_expenses", "net_result", "cumulative_cash",
            )],
            [10, 5, 1, 14, Decimal("280.00"), Decimal("42.00"),
             Decimal("100.00"), Decimal("200.00"), Decimal("-62.00"),
             Decimal("938.00")],
        )
        self.assertEqual(rows[1]["ending_customers"], 18)
        self.assertEqual(rows[1]["net_result"], Decimal("206.00"))
        self.assertEqual(rows[1]["cumulative_cash"], Decimal("1144.00"))

    def test_projection_rejects_fractional_customers_and_invalid_limits(self):
        with self.assertRaises(FinancialInputError):
            project_months("1.5", "2", "0", "10", "1", "10", "0", "0", 1)
        with self.assertRaises(FinancialInputError):
            project_months("1", "2", "101", "10", "1", "10", "0", "0", 1)
        with self.assertRaises(FinancialInputError):
            project_months("1", "2", "0", "10", "1", "10", "0", "0", 13)

    def test_break_even_rounds_units_up_and_reports_unachievable_cases(self):
        result = calculate_break_even("20", "3", "100")
        self.assertEqual(result["contribution_per_unit"], Decimal("17.00"))
        self.assertEqual(result["contribution_margin"], Decimal("85.00"))
        self.assertEqual(result["break_even_units"], 6)
        self.assertEqual(result["break_even_revenue"], Decimal("120.00"))
        self.assertFalse(calculate_break_even("3", "3", "100")["achievable"])
        self.assertFalse(calculate_break_even("2", "3", "100")["achievable"])


class FinancialPlannerRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        self.user_id, _email = create_logged_in_user(self.client)
        self.idea = StartupIdea(
            owner_id=self.user_id,
            name="Temporary Financial Planner Test",
            description="A temporary financial planning integration idea.",
            target_customer="Small teams",
            problem="Teams need a way to coordinate project work.",
            solution="A simple project coordination service.",
            competitors="",
            validation_evidence="",
            business_model="",
        )
        with app.app_context():
            db.session.add(self.idea)
            db.session.commit()
            self.idea_id = self.idea.id

    def tearDown(self):
        with app.app_context():
            user = db.session.get(User, self.user_id)
            if user is not None:
                db.session.delete(user)
                db.session.commit()

    def post(self, data):
        return post_with_csrf(
            self.client,
            f"/financial-planner/{self.idea_id}",
            data,
        )

    def test_business_model_pricing_expenses_and_projection_persist(self):
        self.assertEqual(self.client.get("/financial-planner").status_code, 200)
        self.assertEqual(self.client.get("/financial-planner/99999999").status_code, 404)

        model_data = {
            "action": "save_business_model",
            "value_proposition": "Help teams find project partners more quickly",
            "target_customer": "Students in project-based courses",
            "customer_problem": "Finding available teammates with suitable skills",
            "revenue_model": "Subscription",
            "sales_channels": "Campus communities",
            "acquisition_approach": "Test student club outreach",
            "key_activities": "Maintain matching platform",
            "key_resources": "Software and community support",
            "key_partners": "Campus clubs",
            "main_cost_drivers": "Hosting and support",
        }
        self.assertEqual(self.post(model_data).status_code, 302)

        pricing_data = {
            "action": "save_pricing", "pricing_currency": "USD",
            "product_name": "Team plan", "pricing_model": "Subscription",
            "proposed_price": "20", "billing_frequency": "Monthly",
            "expected_customers": "50", "purchases_per_customer": "2",
            "discount_percent": "10", "pricing_variable_cost": "4",
        }
        self.assertEqual(self.post(pricing_data).status_code, 302)
        page = self.client.get(f"/financial-planner/{self.idea_id}")
        self.assertIn(b"USD 2,000.00", page.data)
        self.assertIn(b"USD 1,800.00", page.data)
        self.assertIn(b"USD 1,400.00", page.data)
        invalid_pricing = dict(pricing_data, proposed_price="-1")
        self.assertEqual(self.post(invalid_pricing).status_code, 400)

        expense = {
            "action": "save_expense", "name": "Hosting", "category": "Hosting and software",
            "amount": "120", "currency": "USD", "frequency": "Monthly",
            "notes": "Initial hosting estimate",
        }
        self.assertEqual(self.post(expense).status_code, 302)
        self.assertEqual(self.post(dict(expense, name="Annual license", amount="1200", frequency="Annual")).status_code, 302)
        self.assertEqual(self.post(dict(expense, name="Laptop", amount="400", frequency="One-time")).status_code, 302)
        with app.app_context():
            expense_rows = FinancialExpense.query.filter_by(idea_id=self.idea_id).order_by(FinancialExpense.id).all()
            first_expense_id = expense_rows[0].id
        page = self.client.get(f"/financial-planner/{self.idea_id}")
        self.assertIn(b"220.00", page.data)
        self.assertIn(b"2,640.00", page.data)
        self.assertIn(b"400.00", page.data)
        self.assertEqual(
            self.client.get(
                f"/financial-planner/{self.idea_id}?edit_expense={first_expense_id}"
            ).status_code,
            200,
        )
        self.assertEqual(
            self.post({
                "action": "save_expense", "expense_id": str(first_expense_id),
                "name": "Updated hosting", "category": "Hosting and software",
                "amount": "150", "currency": "EUR", "frequency": "Monthly",
                "notes": "Currency-specific amount",
            }).status_code,
            302,
        )
        with app.app_context():
            edited = db.session.get(FinancialExpense, first_expense_id)
            self.assertEqual(edited.currency, "EUR")
            self.assertEqual(edited.amount, "150")
        page = self.client.get(f"/financial-planner/{self.idea_id}")
        self.assertIn(b"EUR", page.data)
        self.assertIn(b"150.00", page.data)
        self.assertEqual(
            self.post({
                "action": "save_expense", "name": "Bad", "category": "Other",
                "amount": "-1", "currency": "USD", "frequency": "Monthly", "notes": "",
            }).status_code,
            400,
        )

        projection_data = {
            "action": "save_projection", "projection_currency": "USD",
            "starting_customers": "10", "new_customers_per_month": "5",
            "monthly_churn_percent": "10", "average_revenue_per_customer": "20",
            "variable_cost_per_customer": "3", "monthly_fixed_costs": "100",
            "initial_startup_costs": "200", "starting_cash": "1000",
            "projection_months": "2",
        }
        self.assertEqual(self.post(projection_data).status_code, 302)
        page = self.client.get(f"/financial-planner/{self.idea_id}")
        self.assertIn(b"USD 280.00", page.data)
        self.assertIn(b"USD 938.00", page.data)
        self.assertIn(b"7 units / month", page.data)
        self.assertIn(b"USD 140.00", page.data)
        invalid_projection = dict(projection_data, monthly_churn_percent="101")
        self.assertEqual(self.post(invalid_projection).status_code, 400)

        with app.app_context():
            plan = FinancialPlan.query.filter_by(idea_id=self.idea_id).one()
            self.assertEqual(plan.revenue_model, "Subscription")
            self.assertEqual(plan.projection_months, 2)

        self.assertIn(
            f"/financial-planner/{self.idea_id}".encode(),
            self.client.get("/dashboard").data,
        )
        self.assertIn(
            f"/financial-planner/{self.idea_id}".encode(),
            self.client.get(f"/results/{self.idea_id}").data,
        )

        self.assertEqual(
            self.post({"action": "delete_expense", "expense_id": str(first_expense_id)}).status_code,
            302,
        )
        with app.app_context():
            self.assertEqual(FinancialExpense.query.filter_by(idea_id=self.idea_id).count(), 2)


if __name__ == "__main__":
    unittest.main()
