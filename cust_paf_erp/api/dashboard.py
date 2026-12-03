import frappe
from frappe.query_builder.functions import Count
from frappe.utils import date_diff, flt, nowdate


@frappe.whitelist()
def get_paf_dashboard_data():
	"""Return live PO status counts, individual lot capacities/items, and production shortage alerts."""
	return {
		"po_summary": _get_po_status_counts(),
		"lots": _get_lots_with_items(),
		"shortage_plans": _get_shortage_plans(),
	}


def _get_po_status_counts():
	statuses = ["Draft", "Pending Approval", "Approved", "Completed", "Returned", "Cancelled"]
	counts = {s: 0 for s in statuses}

	po = frappe.qb.DocType("Purchase Order")
	rows = (
		frappe.qb.from_(po)
		.select(po.custom_admin_approval_status.as_("status"), Count(po.name).as_("total"))
		.groupby(po.custom_admin_approval_status)
	).run(as_dict=True)

	for r in rows:
		key = r.get("status") or "Draft"
		if key in counts:
			counts[key] += int(r["total"])
		else:
			counts["Draft"] += int(r["total"])

	return counts


def _get_lots_with_items():
	lots = frappe.get_all(
		"Feed Lot Master",
		fields=[
			"name",
			"lot_name",
			"warehouse",
			"storage_type",
			"fill_status",
			"total_capacity_kg",
			"current_stock_kg",
			"available_space_kg",
			"avg_moisture_percentage",
		],
		order_by="lot_name asc",
	)
	if not lots:
		return []

	lot_names = [l["name"] for l in lots]
	items = frappe.get_all(
		"Feed Lot Item Stock",
		filters={"parent": ["in", lot_names]},
		fields=[
			"parent",
			"item_code",
			"item_name",
			"current_qty_kg",
			"default_shelf_life_days",
			"item_avg_expiry_date",
		],
		order_by="idx asc",
	)

	today_str = nowdate()
	items_by_lot = {}
	for it in items:
		rem_days = date_diff(it.item_avg_expiry_date, today_str) if it.item_avg_expiry_date else None
		items_by_lot.setdefault(it["parent"], []).append(
			{
				"item_code": it["item_code"],
				"item_name": it["item_name"],
				"current_qty_kg": flt(it["current_qty_kg"], 2),
				"item_avg_expiry_date": str(it["item_avg_expiry_date"]) if it["item_avg_expiry_date"] else "",
				"remaining_days": rem_days,
			}
		)

	for lot in lots:
		cap = flt(lot["total_capacity_kg"], 2)
		curr = flt(lot["current_stock_kg"], 2)
		lot["total_capacity_kg"] = cap
		lot["current_stock_kg"] = curr
		lot["available_space_kg"] = flt(lot["available_space_kg"], 2)
		lot["fill_pct"] = flt((curr / cap) * 100.0, 1) if cap > 0 else 0.0
		lot["items"] = items_by_lot.get(lot["name"], [])

	return lots


def _get_shortage_plans():
	return frappe.get_all(
		"Feed Production Plan",
		filters={"docstatus": ["<", 2], "stock_status": "Stock Shortage Detected"},
		fields=["name", "plan_title", "plan_date", "formula", "planned_tonnage"],
		order_by="plan_date desc",
		limit=5,
	)
