import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from cust_paf_erp.stock.lot_engine import LotEngine, check_lot_transfer_compatibility


class TestLotEngine(FrappeTestCase):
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

		cls.grain_item = cls._ensure_item("_Test Lot Maize", "Macro Grain", 90)
		cls.soya_item = cls._ensure_item("_Test Lot Soya", "Protein Meal", 60)
		cls.med_item = cls._ensure_item("_Test Lot Antibiotic", "Medicine", 180)

	@classmethod
	def _ensure_item(cls, code, classification, shelf_life):
		if not frappe.db.exists("Item", code):
			frappe.get_doc(
				{
					"doctype": "Item",
					"item_code": code,
					"item_name": code,
					"item_group": cls.item_group,
					"stock_uom": cls.uom,
					"is_stock_item": 1,
					"custom_ingredient_classification": classification,
					"custom_default_shelf_life_days": shelf_life,
				}
			).insert(ignore_permissions=True)
		return code

	def _make_lot(self, name, capacity=20000, is_med=0):
		if frappe.db.exists("Feed Lot Master", name):
			frappe.delete_doc("Feed Lot Master", name, force=1)
		return frappe.get_doc(
			{
				"doctype": "Feed Lot Master",
				"lot_name": name,
				"warehouse": self.warehouse,
				"storage_type": "Medicine Store" if is_med else "Silo",
				"total_capacity_kg": capacity,
			}
		).insert(ignore_permissions=True)

	def test_inward_weighted_expiry_compatibility_and_lifecycle(self):
		lot = self._make_lot("_Test Silo Lot 01", capacity=10000)
		self.assertEqual(lot.fill_status, "Empty")

		# Empty lot passes compatibility with no warning
		self.assertEqual(check_lot_transfer_compatibility(lot.name, self.grain_item), {})

		# Two partial inwards on different dates -> weighted average expiry & moisture
		LotEngine.apply_inward(lot.name, self.grain_item, 4000, posting_date=today(), moisture_pct=12.0)
		lot.reload()
		self.assertEqual(lot.fill_status, "Filling")
		self.assertEqual(lot.current_stock_kg, 4000)
		self.assertEqual(lot.available_space_kg, 6000)

		LotEngine.apply_inward(
			lot.name, self.grain_item, 4000, posting_date=add_days(today(), 10), moisture_pct=14.0
		)
		lot.reload()
		self.assertEqual(lot.current_stock_kg, 8000)
		self.assertEqual(lot.avg_moisture_percentage, 13.0)
		# Weighted expiry between +90d and +100d -> +95d
		self.assertEqual(str(lot.items_in_stock[0].item_avg_expiry_date), add_days(today(), 95))

		# Unfilled emergency check on source lot
		src_check = check_lot_transfer_compatibility(lot.name, self.grain_item, is_source=True)
		self.assertEqual(src_check.get("action"), "WARN_UNFILLED_EMERGENCY")

		# Medicine into grain lot check
		med_check = check_lot_transfer_compatibility(lot.name, self.med_item, is_source=False)
		self.assertEqual(med_check.get("action"), "WARN_MEDICINE_IN_GRAIN")

		# Item mismatch check
		mismatch = check_lot_transfer_compatibility(lot.name, self.soya_item, is_source=False)
		self.assertEqual(mismatch.get("action"), "WARN_ITEM_MISMATCH")

		# Mark as Filled -> Re-open -> Mark as Filled -> Outward -> Empty -> Close for Cleanout
		lot.mark_as_filled()
		self.assertEqual(lot.fill_status, "Filled")
		lot.reopen_for_filling()
		self.assertEqual(lot.fill_status, "Filling")
		lot.mark_as_filled()

		LotEngine.apply_outward(lot.name, self.grain_item, 8000)
		lot.reload()
		self.assertEqual(lot.fill_status, "Empty")
		self.assertEqual(lot.current_stock_kg, 0)

		lot.close_for_cleanout()
		self.assertEqual(lot.fill_status, "Closed")
		self.assertRaises(
			frappe.ValidationError,
			LotEngine.apply_inward,
			lot.name,
			self.grain_item,
			100,
			today(),
		)

	def test_lot_inward_move_via_background_stock_entry_and_ledger_history(self):
		from cust_paf_erp.cust_paf_erp.doctype.feed_lot_master.feed_lot_master import (
			add_stock_to_lot,
			get_lot_history,
			move_or_issue_lot_stock,
		)

		lot1 = self._make_lot("_Test SLE Lot 01", capacity=10000)
		lot2 = self._make_lot("_Test SLE Lot 02", capacity=10000)

		se_in = add_stock_to_lot(lot1.name, self.grain_item, 1500, today(), moisture_pct=12.5)
		self.assertTrue(se_in)
		lot1.reload()
		self.assertEqual(lot1.current_stock_kg, 1500)

		# Move 500 kg from Filling lot1 to lot2 as emergency movement
		se_move = move_or_issue_lot_stock(
			lot1.name,
			"Transfer to Another Lot",
			self.grain_item,
			500,
			target_lot=lot2.name,
			posting_date=today(),
			is_emergency=1,
		)
		self.assertTrue(se_move)
		lot1.reload()
		lot2.reload()
		self.assertEqual(lot1.current_stock_kg, 1000)
		self.assertEqual(lot2.current_stock_kg, 500)

		hist1 = get_lot_history(lot1.name)
		self.assertTrue(any(h["direction"] == "IN" and h["qty_kg"] == 1500 for h in hist1))
		self.assertTrue(any(h["direction"] == "OUT" and h["qty_kg"] == 500 for h in hist1))
