import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from cust_paf_erp.stock.lot_engine import LotEngine


class TestManufacturing(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value(
			"Company", {}, "name"
		)
		cls.warehouse = frappe.db.get_value(
			"Warehouse", {"company": cls.company, "is_group": 0}, "name"
		)
		cls.item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "All Item Groups"
		cls.uom = frappe.db.get_value("UOM", "Kg", "name") or "Nos"

		cls.maize = cls._ensure_item("_Test Mfg Maize", "Macro Grain")
		cls.soya = cls._ensure_item("_Test Mfg Soya", "Protein Meal")
		cls.finished = cls._ensure_item("_Test Broiler Starter Feed", "")

	@classmethod
	def _ensure_item(cls, code, classification):
		if not frappe.db.exists("Item", code):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": code,
					"item_name": code,
					"item_group": cls.item_group,
					"stock_uom": cls.uom,
					"is_stock_item": 1,
					"valuation_rate": 25.0,
					"custom_ingredient_classification": classification,
				}
			).insert(ignore_permissions=True)
		return code

	def test_formula_1000kg_and_production_plan_and_work_orders(self):
		# Invalid date range must fail
		bad_formula = frappe.get_doc(
			{
				"doctype": "Feed Formula Master",
				"formula_name": "_Test Bad Formula",
				"valid_from": add_days(today(), 6),
				"valid_to": today(),
				"items": [
					{"item_code": self.maize, "rate": 29.85},
					{"item_code": self.soya, "rate": 64.63},
				],
			}
		)
		self.assertRaises(frappe.ValidationError, bad_formula.insert, ignore_permissions=True)

		# Valid formula with From Date, To Date, Material, Rate, Total
		if frappe.db.exists("Feed Formula Master", "_Test Broiler Formula 01"):
			frappe.delete_doc("Feed Formula Master", "_Test Broiler Formula 01", force=1)

		formula = frappe.get_doc(
			{
				"doctype": "Feed Formula Master",
				"formula_name": "_Test Broiler Formula 01",
				"valid_from": today(),
				"valid_to": add_days(today(), 6),
				"items": [
					{"item_code": self.maize, "rate": 29.85},
					{"item_code": self.soya, "rate": 64.63},
				],
			}
		)
		formula.insert(ignore_permissions=True)
		formula.submit()
		self.assertEqual(formula.total_rate, 94.48)

		# Production Plan for 2 tons
		plan = frappe.get_doc(
			{
				"doctype": "Feed Production Plan",
				"plan_title": "_Test Day Plan",
				"plan_date": today(),
				"company": self.company,
				"formula": formula.name,
				"planned_tonnage": 2,
			}
		)
		plan.insert(ignore_permissions=True)
		plan.submit()
		self.assertEqual(plan.items[0].required_qty_kg, 2.0)
		self.assertEqual(plan.items[1].required_qty_kg, 2.0)

		# Initially shortage detected
		self.assertEqual(plan.check_stock_availability(), "Stock Shortage Detected")
		self.assertRaises(frappe.ValidationError, plan.generate_work_orders)

		# Add sufficient stock to a non-closed lot
		lot_name = "_Test Mfg Lot 01"
		if frappe.db.exists("Feed Lot Master", lot_name):
			frappe.delete_doc("Feed Lot Master", lot_name, force=1)
		frappe.get_doc(
			{
				"doctype": "Feed Lot Master",
				"lot_name": lot_name,
				"warehouse": self.warehouse,
				"storage_type": "Silo",
				"total_capacity_kg": 10000,
			}
		).insert(ignore_permissions=True)
		LotEngine.apply_inward(lot_name, self.maize, 2000, today())
		LotEngine.apply_inward(lot_name, self.soya, 1000, today())

		self.assertEqual(plan.check_stock_availability(), "Sufficient Stock")
		wos = plan.generate_work_orders()
		self.assertEqual(len(wos), 2)

	def test_milling_exact_dosing_and_non_blocking_variance(self):
		se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Manufacture",
				"company": self.company,
				"items": [
					{
						"item_code": self.maize,
						"qty": 500,
						"custom_exact_net_dosed_kg": 650.25,
						"s_warehouse": self.warehouse,
						"allow_zero_valuation_rate": 1,
					},
					{
						"item_code": self.soya,
						"qty": 349.75,
						"custom_exact_net_dosed_kg": 349.75,
						"s_warehouse": self.warehouse,
						"allow_zero_valuation_rate": 1,
					},
					{
						"item_code": self.finished,
						"qty": 950.0,  # 5% variance > 1.5% allowed, should alert without blocking
						"t_warehouse": self.warehouse,
						"is_finished_item": 1,
						"allow_zero_valuation_rate": 1,
					},
				],
			}
		)
		se.insert(ignore_permissions=True)
		self.assertEqual(se.items[0].qty, 650.25)
		self.assertEqual(se.custom_milling_variance_pct, 5.0)
		self.assertEqual(se.custom_milling_variance_exceeded, 1)
