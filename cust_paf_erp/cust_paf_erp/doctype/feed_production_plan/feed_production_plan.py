import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder.functions import Sum
from frappe.utils import cint, flt


class FeedProductionPlan(Document):
	def validate(self):
		if cint(self.planned_tonnage) <= 0 or flt(self.planned_tonnage) != cint(self.planned_tonnage):
			frappe.throw(_("Planned Tonnage must be a positive whole integer (1-ton multiples only)."))

		formula_doc = frappe.get_doc("Feed Formula Master", self.formula)
		if formula_doc.docstatus != 1:
			frappe.throw(_("Feed Formula {0} must be Submitted before planning production.").format(self.formula))

		self.populate_required_items(formula_doc)

	def populate_required_items(self, formula_doc):
		tonnage = cint(self.planned_tonnage)
		existing_avail = {r.item_code: flt(r.available_lot_qty_kg) for r in (self.items or [])}
		self.set("items", [])
		for f_row in formula_doc.items:
			req_qty = (flt(f_row.get("qty_kg"), 4) or 1.0) * tonnage
			avail = existing_avail.get(f_row.item_code, 0.0)
			item_name = f_row.get("item_name") or frappe.db.get_value("Item", f_row.item_code, "item_name")
			self.append(
				"items",
				{
					"item_code": f_row.item_code,
					"item_name": item_name,
					"required_qty_kg": req_qty,
					"available_lot_qty_kg": avail,
					"shortage_qty_kg": max(0.0, flt(req_qty - avail, 4)) if avail else req_qty,
				},
			)

	@frappe.whitelist()
	def check_stock_availability(self):
		"""Check live stock across all non-closed Feed Lot Master records."""
		available_map = _get_live_lot_stock_map()
		any_shortage = False

		for row in self.items or []:
			avail = flt(available_map.get(row.item_code, 0.0), 4)
			shortage = max(0.0, flt(flt(row.required_qty_kg) - avail, 4))
			row.available_lot_qty_kg = avail
			row.shortage_qty_kg = shortage
			if shortage > 0.0001:
				any_shortage = True

		self.stock_status = "Stock Shortage Detected" if any_shortage else "Sufficient Stock"
		if self.docstatus == 1:
			self.flags.ignore_validate_update_after_submit = True
		self.save()
		return self.stock_status

	@frappe.whitelist()
	def generate_work_orders(self):
		"""Create standard ERPNext Work Orders in 1,000 kg batches once stock is sufficient."""
		if self.docstatus != 1:
			frappe.throw(_("Submit the Feed Production Plan before generating Work Orders."))

		self.check_stock_availability()
		if self.stock_status != "Sufficient Stock":
			frappe.throw(_("Cannot generate Work Orders while Stock Shortage is detected."))

		if self.work_orders_generated:
			frappe.throw(_("Work Orders have already been generated for this plan."))

		formula_doc = frappe.get_doc("Feed Formula Master", self.formula)
		finished_item = formula_doc.get("finished_item") or (
			formula_doc.items[0].item_code if formula_doc.items else None
		)
		bom_no = (
			formula_doc.ensure_linked_bom()
			if hasattr(formula_doc, "ensure_linked_bom")
			else frappe.db.get_value("BOM", {"item": finished_item, "is_active": 1, "docstatus": 1}, "name")
		)
		if not bom_no:
			bom_doc = frappe.get_doc(
				{
					"doctype": "BOM",
					"item": finished_item,
					"company": self.company,
					"quantity": 1000.0,
					"is_active": 1,
					"items": [
						{"item_code": r.item_code, "qty": flt(r.get("qty_kg")) or 500.0}
						for r in formula_doc.items
					],
				}
			)
			bom_doc.insert(ignore_permissions=True)
			bom_doc.submit()
			bom_no = bom_doc.name

		settings = (
			frappe.get_cached_doc("Feed Milling Settings")
			if frappe.db.exists("DocType", "Feed Milling Settings")
			else None
		)
		fg_warehouse = (settings.get("default_raw_material_warehouse") if settings else None) or frappe.db.get_value(
			"Warehouse", {"company": self.company, "is_group": 0}, "name"
		)
		wip_warehouse = fg_warehouse

		created_wos = []
		for _batch in range(cint(self.planned_tonnage)):
			wo = frappe.get_doc(
				{
					"doctype": "Work Order",
					"production_item": finished_item,
					"bom_no": bom_no,
					"qty": 1000.0,
					"company": self.company,
					"fg_warehouse": fg_warehouse,
					"wip_warehouse": wip_warehouse,
					"planned_start_date": self.plan_date,
				}
			)
			wo.insert(ignore_permissions=True)
			created_wos.append(wo.name)

		self.db_set("work_orders_generated", 1, update_modified=False)
		return created_wos


def _get_live_lot_stock_map():
	"""Sum item_code quantities across all non-Closed Feed Lot Master records via frappe.qb."""
	lot = frappe.qb.DocType("Feed Lot Master")
	lot_item = frappe.qb.DocType("Feed Lot Item Stock")

	rows = (
		frappe.qb.from_(lot_item)
		.inner_join(lot)
		.on(lot.name == lot_item.parent)
		.select(lot_item.item_code, Sum(lot_item.current_qty_kg).as_("total_qty"))
		.where(lot.fill_status != "Closed")
		.groupby(lot_item.item_code)
	).run(as_dict=True)

	return {r["item_code"]: flt(r["total_qty"]) for r in rows}
