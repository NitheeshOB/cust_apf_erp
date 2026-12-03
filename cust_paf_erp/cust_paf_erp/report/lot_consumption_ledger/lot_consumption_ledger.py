import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = filters or {}
	columns = [
		{"label": _("Posting Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 105},
		{"label": _("Stock Entry"), "fieldname": "stock_entry", "fieldtype": "Link", "options": "Stock Entry", "width": 150},
		{"label": _("Entry Type"), "fieldname": "stock_entry_type", "fieldtype": "Data", "width": 130},
		{"label": _("Source Lot"), "fieldname": "source_lot", "fieldtype": "Link", "options": "Feed Lot Master", "width": 140},
		{"label": _("Item Code"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 140},
		{"label": _("Item Name"), "fieldname": "item_name", "fieldtype": "Data", "width": 160},
		{"label": _("Consumed Qty (kg)"), "fieldname": "qty", "fieldtype": "Float", "width": 130},
		{"label": _("Work Order"), "fieldname": "work_order", "fieldtype": "Link", "options": "Work Order", "width": 140},
		{"label": _("Emergency Move"), "fieldname": "is_emergency", "fieldtype": "Check", "width": 110},
	]

	se = frappe.qb.DocType("Stock Entry")
	sed = frappe.qb.DocType("Stock Entry Detail")

	query = (
		frappe.qb.from_(sed)
		.inner_join(se)
		.on(se.name == sed.parent)
		.select(
			se.posting_date,
			se.name.as_("stock_entry"),
			se.stock_entry_type,
			sed.custom_source_lot.as_("source_lot"),
			sed.item_code,
			sed.item_name,
			sed.transfer_qty.as_("qty"),
			se.work_order,
			sed.custom_is_emergency_movement.as_("is_emergency"),
		)
		.where((se.docstatus == 1) & (sed.custom_source_lot.isnotnull()) & (sed.custom_source_lot != ""))
		.orderby(se.posting_date, order=frappe.qb.desc)
	)

	if filters.get("lot"):
		query = query.where(sed.custom_source_lot == filters["lot"])
	if filters.get("item_code"):
		query = query.where(sed.item_code == filters["item_code"])
	if filters.get("from_date"):
		query = query.where(se.posting_date >= filters["from_date"])
	if filters.get("to_date"):
		query = query.where(se.posting_date <= filters["to_date"])
	if filters.get("work_order"):
		query = query.where(se.work_order == filters["work_order"])

	data = query.run(as_dict=True)
	for row in data:
		row["qty"] = flt(row["qty"], 4)
	return columns, data
