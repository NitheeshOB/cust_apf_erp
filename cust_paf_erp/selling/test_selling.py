import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from cust_paf_erp.cust_paf_erp.doctype.weekly_feed_price_sheet.weekly_feed_price_sheet import (
	calculate_adjusted_cp_option_b,
)


class TestSelling(FrappeTestCase):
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

		cls.maize = cls._ensure_item("_Test Sell Maize", 20.0)
		cls.soya = cls._ensure_item("_Test Sell Soya", 40.0)
		cls.feed = cls._ensure_item("_Test Sell Broiler Feed", 30.0)

		cls.customer = frappe.db.get_value("Customer", {}, "name")
		if not cls.customer:
			cust_group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name") or "All Customer Groups"
			territory = frappe.db.get_value("Territory", {"is_group": 0}, "name") or "All Territories"
			cls.customer = frappe.get_doc(
				{
					"doctype": "Customer",
					"customer_name": "_Test PAF Customer",
					"customer_group": cust_group,
					"territory": territory,
				}
			).insert(ignore_permissions=True).name

	@classmethod
	def _ensure_item(cls, code, val_rate):
		if not frappe.db.exists("Item", code):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": code,
					"item_name": code,
					"item_group": cls.item_group,
					"stock_uom": cls.uom,
					"is_stock_item": 1,
					"valuation_rate": val_rate,
				}
			).insert(ignore_permissions=True)
		return code

	def test_price_sheet_option_b_sales_order_and_delivery_note(self):
		# Formula: 700 kg @ 20 + 300 kg @ 40 = 14,000 + 12,000 = 26,000 / ton
		if frappe.db.exists("Feed Formula Master", "_Test Sell Formula 01"):
			frappe.delete_doc("Feed Formula Master", "_Test Sell Formula 01", force=1)

		formula = frappe.get_doc(
			{
				"doctype": "Feed Formula Master",
				"formula_name": "_Test Sell Formula 01",
				"valid_from": today(),
				"valid_to": add_days(today(), 6),
				"items": [
					{"item_code": self.maize, "rate": 14000},
					{"item_code": self.soya, "rate": 12000},
				],
			}
		)
		formula.insert(ignore_permissions=True)
		formula.submit()

		sheet = frappe.get_doc(
			{
				"doctype": "Weekly Feed Price Sheet",
				"sheet_title": "_Test Weekly Sheet",
				"formula_ref": formula.name,
				"finished_item": self.feed,
				"effective_from": today(),
				"effective_to": add_days(today(), 6),
				"consumption_expenditure_pct": 1.5,
				"labour_charge_per_ton": 500,
				"margin_percentage": 8.0,
				"bag_size_kg": 60,
				"legacy_software_rate_per_ton": 29000,
			}
		)
		sheet.insert(ignore_permissions=True)
		sheet.submit()

		self.assertEqual(sheet.raw_material_cost_per_ton, 26000.0)
		self.assertEqual(sheet.consumption_expenditure_amt, 390.0)
		self.assertEqual(sheet.total_cost_price_per_ton, 26890.0)
		self.assertEqual(sheet.selling_price_per_ton, 29041.2)

		# Option B adjustment test
		opt_b = calculate_adjusted_cp_option_b(30, 200, 80, 37)
		self.assertEqual(opt_b["net_value_pool"], 3040.0)
		self.assertEqual(opt_b["remaining_qty"], 120.0)

		# Sales Order auto-fetches price sheet rate
		price_list = frappe.db.get_value("Price List", {"selling": 1, "enabled": 1}, "name") or "Standard Selling"
		so = frappe.get_doc(
			{
				"doctype": "Sales Order",
				"customer": self.customer,
				"company": self.company,
				"selling_price_list": price_list,
				"transaction_date": today(),
				"delivery_date": add_days(today(), 2),
				"custom_packaging_type": "Bagged",
				"custom_bag_size_option": "60",
				"items": [
					{
						"item_code": self.feed,
						"qty": 600,
						"warehouse": self.warehouse,
						"delivery_date": add_days(today(), 2),
					}
				],
			}
		)
		so.insert(ignore_permissions=True)
		self.assertEqual(so.items[0].custom_feed_price_sheet_ref, sheet.name)
		self.assertEqual(so.items[0].custom_bag_count, 10)

		# Delivery Note deducts empty bag tare (333 bags * 0.12 = 39.96 kg from 20019.96 -> 19980 kg)
		dn = frappe.get_doc(
			{
				"doctype": "Delivery Note",
				"customer": self.customer,
				"company": self.company,
				"selling_price_list": price_list,
				"items": [
					{
						"item_code": self.feed,
						"qty": 20019.96,
						"rate": sheet.selling_price_per_kg,
						"warehouse": self.warehouse,
						"custom_bag_count": 333,
						"custom_empty_bag_tare_kg": 0.12,
						"custom_gross_dispatch_weight_kg": 20019.96,
					}
				],
			}
		)
		dn.insert(ignore_permissions=True)
		self.assertEqual(dn.items[0].qty, 19980.0)
		self.assertEqual(dn.items[0].custom_exact_net_billed_weight_kg, 19980.0)
