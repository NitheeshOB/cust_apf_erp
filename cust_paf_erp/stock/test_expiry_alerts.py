import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from cust_paf_erp.stock.expiry_alerts import get_expiring_lot_items, send_lot_expiry_alerts
from cust_paf_erp.stock.lot_engine import LotEngine


class TestExpiryAlerts(FrappeTestCase):
	def test_near_expiry_detection_and_notification(self):
		company = frappe.db.get_single_value("Global Defaults", "default_company") or frappe.db.get_value(
			"Company", {}, "name"
		)
		warehouse = frappe.db.get_value("Warehouse", {"company": company, "is_group": 0}, "name")
		item_group = frappe.db.get_value("Item Group", {"is_group": 0}, "name") or "All Item Groups"
		uom = frappe.db.get_value("UOM", "Kg", "name") or "Nos"

		item_code = "_Test Expiring Maize"
		if not frappe.db.exists("Item", item_code):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": item_code,
					"item_name": item_code,
					"item_group": item_group,
					"stock_uom": uom,
					"is_stock_item": 1,
					"custom_default_shelf_life_days": 5,
				}
			).insert(ignore_permissions=True)

		lot_name = "_Test Expiry Lot 01"
		if frappe.db.exists("Feed Lot Master", lot_name):
			frappe.delete_doc("Feed Lot Master", lot_name, force=1)
		frappe.get_doc(
			{
				"doctype": "Feed Lot Master",
				"lot_name": lot_name,
				"warehouse": warehouse,
				"storage_type": "Silo",
				"total_capacity_kg": 5000,
			}
		).insert(ignore_permissions=True)

		LotEngine.apply_inward(lot_name, item_code, 1000, posting_date=today())
		expiring = get_expiring_lot_items(15)
		match = [r for r in expiring if r["lot_name"] == lot_name]
		self.assertEqual(len(match), 1)
		self.assertEqual(match[0]["severity"], "Critical")
		self.assertLessEqual(match[0]["remaining_days"], 7)

		# Ensure daily alert function runs cleanly
		send_lot_expiry_alerts()
