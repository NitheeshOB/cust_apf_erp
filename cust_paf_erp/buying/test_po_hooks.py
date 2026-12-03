import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from cust_paf_erp.buying.po_hooks import mark_po_as_returned


class TestPOHooks(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value(
			"Company", {}, "name"
		)
		if not cls.company:
			cls.company = frappe.get_doc(
				{
					"doctype": "Company",
					"company_name": "_Test PAF Company",
					"abbr": "_TPAF",
					"default_currency": "INR",
					"country": "India",
				}
			).insert(ignore_permissions=True).name

		cls.warehouse = frappe.db.get_value(
			"Warehouse", {"company": cls.company, "is_group": 0}, "name"
		)
		if not cls.warehouse:
			parent_wh = frappe.db.get_value("Warehouse", {"company": cls.company, "is_group": 1}, "name")
			cls.warehouse = frappe.get_doc(
				{
					"doctype": "Warehouse",
					"warehouse_name": "_Test PAF Store",
					"company": cls.company,
					"parent_warehouse": parent_wh,
				}
			).insert(ignore_permissions=True).name

		cls.supplier = frappe.db.get_value("Supplier", {}, "name")
		if not cls.supplier:
			supplier_group = frappe.db.get_value("Supplier Group", {}, "name") or "All Supplier Groups"
			cls.supplier = frappe.get_doc(
				{
					"doctype": "Supplier",
					"supplier_name": "_Test PAF Supplier",
					"supplier_group": supplier_group,
				}
			).insert(ignore_permissions=True).name

		cls.item = "_Test PAF Maize"
		if not frappe.db.exists("Item", cls.item):
			item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "All Item Groups"
			uom = frappe.db.get_value("UOM", "Kg", "name") or "Nos"
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": cls.item,
					"item_name": cls.item,
					"item_group": item_group,
					"stock_uom": uom,
					"is_stock_item": 1,
				}
			).insert(ignore_permissions=True)

	def _make_po(self):
		po = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": self.supplier,
				"company": self.company,
				"transaction_date": today(),
				"schedule_date": add_days(today(), 2),
				"items": [
					{
						"item_code": self.item,
						"qty": 1000,
						"rate": 25,
						"warehouse": self.warehouse,
						"schedule_date": add_days(today(), 2),
					}
				],
			}
		)
		po.insert(ignore_permissions=True)
		return po

	def test_unapproved_po_blocks_pr_pi_se(self):
		po = self._make_po()
		self.assertEqual(po.naming_series, "PUR-ORD-.YYYY.-")
		self.assertEqual(po.custom_admin_approval_status, "Draft")

		pr = frappe.get_doc(
			{
				"doctype": "Purchase Receipt",
				"supplier": self.supplier,
				"company": self.company,
				"items": [
					{
						"item_code": self.item,
						"qty": 100,
						"rate": 25,
						"warehouse": self.warehouse,
						"purchase_order": po.name,
						"purchase_order_item": po.items[0].name,
					}
				],
			}
		)
		self.assertRaises(frappe.ValidationError, pr.insert, ignore_permissions=True)

		pi = frappe.get_doc(
			{
				"doctype": "Purchase Invoice",
				"supplier": self.supplier,
				"company": self.company,
				"items": [
					{
						"item_code": self.item,
						"qty": 100,
						"rate": 25,
						"purchase_order": po.name,
						"po_detail": po.items[0].name,
					}
				],
			}
		)
		self.assertRaises(frappe.ValidationError, pi.insert, ignore_permissions=True)

		se = frappe.get_doc(
			{
				"doctype": "Stock Entry",
				"stock_entry_type": "Material Receipt",
				"company": self.company,
				"purchase_order": po.name,
				"items": [
					{
						"item_code": self.item,
						"qty": 10,
						"t_warehouse": self.warehouse,
					}
				],
			}
		)
		self.assertRaises(frappe.ValidationError, se.insert, ignore_permissions=True)

	def test_approved_po_lock_and_return_and_cancel_reason(self):
		po = self._make_po()
		po.workflow_state = "Pending Approval"
		po.save(ignore_permissions=True)
		self.assertEqual(po.custom_admin_approval_status, "Pending Approval")

		po.workflow_state = "Approved"
		po.submit()
		po.reload()
		self.assertEqual(po.custom_admin_approval_status, "Approved")
		self.assertEqual(po.custom_approval_locked, 1)

		# Locked field modification must fail
		po.schedule_date = add_days(today(), 5)
		self.assertRaises(frappe.ValidationError, po.save, ignore_permissions=True)

		# Cancel without reason must fail
		po.reload()
		self.assertRaises(frappe.ValidationError, po.cancel)

		# Mark as returned with reason
		res = mark_po_as_returned(po.name, "High Moisture (> 14%): 16.5% measured")
		self.assertEqual(res["status"], "Returned")
		po.reload()
		self.assertEqual(po.custom_admin_approval_status, "Returned")
		self.assertEqual(po.workflow_state, "Returned")
		self.assertIn("High Moisture", po.custom_return_reason)
