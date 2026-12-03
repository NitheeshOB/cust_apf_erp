import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from cust_paf_erp.stock.weighbridge_hooks import reject_purchase_receipt_truck


class TestWeighbridgeHooks(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value(
			"Company", {}, "name"
		)
		cls.warehouse = frappe.db.get_value(
			"Warehouse", {"company": cls.company, "is_group": 0}, "name"
		)
		cls.supplier = frappe.db.get_value("Supplier", {}, "name")
		if not cls.supplier:
			supplier_group = frappe.db.get_value("Supplier Group", {}, "name") or "All Supplier Groups"
			cls.supplier = frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": "_Test WB Supplier",
					"supplier_group": supplier_group,
				}
			).insert(ignore_permissions=True).name

		cls.grain_item = "_Test WB Maize"
		if not frappe.db.exists("Item", cls.grain_item):
			item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "All Item Groups"
			uom = frappe.db.get_value("UOM", "Kg", "name") or "Nos"
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": cls.grain_item,
					"item_name": cls.grain_item,
					"item_group": item_group,
					"stock_uom": uom,
					"is_stock_item": 1,
					"custom_ingredient_classification": "Macro Grain",
				}
			).insert(ignore_permissions=True)

	def _make_approved_po(self):
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier,
				"company": self.company,
				"transaction_date": today(),
				"schedule_date": add_days(today(), 2),
				"items": [
					{
						"item_code": self.grain_item,
						"qty": 10000,
						"rate": 25,
						"warehouse": self.warehouse,
						"schedule_date": add_days(today(), 2),
					}
				],
			}
		)
		po.insert(ignore_permissions=True)
		po.workflow_state = "Pending Approval"
		po.save(ignore_permissions=True)
		po.workflow_state = "Approved"
		po.submit()
		return po

	def test_bag_tare_deduction_and_variance_guard(self):
		po = self._make_approved_po()

		# Missing weighbridge slip for Macro Grain must fail
		pr_missing_slip = frappe.get_doc(
			{
				"doctype": "Purchase Receipt",
				"supplier": self.supplier,
				"company": self.company,
				"items": [
					{
						"item_code": self.grain_item,
						"qty": 5000,
						"rate": 25,
						"warehouse": self.warehouse,
						"purchase_order": po.name,
						"purchase_order_item": po.items[0].name,
					}
				],
			}
		)
		self.assertRaises(frappe.ValidationError, pr_missing_slip.insert, ignore_permissions=True)

		# Valid slip + bagged tare deduction (100 bags * 0.12 = 12 kg deducted from 5000 -> 4988 kg)
		pr = frappe.get_doc(
			{
				"doctype": "Purchase Receipt",
				"supplier": self.supplier,
				"company": self.company,
				"custom_weighbridge_type": "Factory",
				"custom_weighbridge_slip_no": "WB-2026-001",
				"custom_gross_weight_kg": 15000,
				"custom_tare_weight_kg": 10000,
				"custom_supplier_challan_weight_kg": 5200,  # 200/5200 = 3.85% > 0.5%
				"items": [
					{
						"item_code": self.grain_item,
						"qty": 5000,
						"rate": 25,
						"warehouse": self.warehouse,
						"purchase_order": po.name,
						"purchase_order_item": po.items[0].name,
						"custom_bag_count": 100,
						"custom_empty_bag_tare_kg": 0.12,
						"custom_gross_bagged_weight_kg": 5000,
					}
				],
			}
		)
		pr.insert(ignore_permissions=True)
		self.assertEqual(pr.custom_net_weight_kg, 5000)
		self.assertEqual(pr.items[0].qty, 4988)
		self.assertEqual(pr.custom_variance_exceeded, 1)

		# Submit without override must fail
		self.assertRaises(frappe.ValidationError, pr.submit)

		# Approve override and submit
		pr.reload()
		pr.custom_variance_override_approved = 1
		pr.save(ignore_permissions=True)
		pr.submit()

		# Cancel without reason must fail
		self.assertRaises(frappe.ValidationError, pr.cancel)

		# Reject full truck with reason
		res = reject_purchase_receipt_truck(pr.name, "High moisture > 15%")
		self.assertEqual(res["status"], "Rejected")
		pr.reload()
		self.assertEqual(pr.docstatus, 2)
		self.assertEqual(pr.custom_rejected_full_truck, 1)
