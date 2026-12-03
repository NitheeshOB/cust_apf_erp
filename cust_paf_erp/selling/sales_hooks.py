import frappe
from frappe import _
from frappe.utils import flt, nowdate


def validate_sales_order(doc, method=None):
	"""Apply active Weekly Feed Price Sheet rates, Sales Manager override check, and bag counts."""
	is_sales_manager = any(r in frappe.get_roles() for r in ("Sales Manager", "System Manager"))
	bag_size = _resolve_bag_size(doc)
	is_bagged = (doc.get("custom_packaging_type") or "Bagged") == "Bagged"
	tx_date = doc.transaction_date or nowdate()

	for item in doc.items or []:
		sheet = get_active_price_sheet(item.item_code, tx_date)
		if sheet:
			expected_rate = flt(sheet["selling_price_per_kg"], 4)
			if not item.get("custom_feed_price_sheet_ref"):
				item.custom_feed_price_sheet_ref = sheet["name"]
				if not flt(item.rate):
					item.rate = expected_rate

			if (
				item.get("custom_feed_price_sheet_ref") == sheet["name"]
				and abs(flt(item.rate) - expected_rate) > 0.01
				and not is_sales_manager
			):
				frappe.throw(
					_(
						"Row #{0}: Rate ({1}) differs from active Price Sheet {2} ({3}/kg). "
						"Only a Sales Manager can override the rate."
					).format(item.idx, flt(item.rate), sheet["name"], expected_rate)
				)

		if is_bagged and bag_size > 0:
			item.custom_bag_count = round(flt(item.qty) / bag_size)
			item.custom_price_per_bag = flt(flt(item.rate) * bag_size, 2)
		else:
			item.custom_bag_count = 0
			item.custom_price_per_bag = 0.0


@frappe.whitelist()
def get_active_price_sheet(item_code, transaction_date=None):
	"""Return the active submitted Weekly Feed Price Sheet for an item on a given date."""
	if not item_code or not frappe.db.exists("DocType", "Weekly Feed Price Sheet"):
		return None

	tx_date = transaction_date or nowdate()
	rows = frappe.get_all(
		"Weekly Feed Price Sheet",
		filters={
			"finished_item": item_code,
			"docstatus": 1,
			"effective_from": ["<=", tx_date],
			"effective_to": [">=", tx_date],
		},
		fields=["name", "selling_price_per_kg", "selling_price_per_ton", "selling_price_per_bag", "bag_size_kg"],
		order_by="modified desc",
		limit=1,
	)
	return rows[0] if rows else None


def _resolve_bag_size(doc):
	if (doc.get("custom_packaging_type") or "Bagged") != "Bagged":
		return 0.0
	opt = doc.get("custom_bag_size_option")
	if opt in ("50", "60", "75"):
		doc.custom_bag_size_kg = flt(opt)
	return flt(doc.get("custom_bag_size_kg")) or 60.0
