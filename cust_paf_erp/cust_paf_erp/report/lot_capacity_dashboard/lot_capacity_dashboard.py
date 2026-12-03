import frappe
from frappe import _
from frappe.utils import date_diff, flt, nowdate


def execute(filters=None):
	filters = filters or {}
	columns = [
		{"label": _("Lot"), "fieldname": "lot_name", "fieldtype": "Link", "options": "Feed Lot Master", "width": 140},
		{"label": _("Storage Type"), "fieldname": "storage_type", "fieldtype": "Data", "width": 110},
		{"label": _("Fill Status"), "fieldname": "fill_status", "fieldtype": "Data", "width": 115},
		{"label": _("Capacity (kg)"), "fieldname": "total_capacity_kg", "fieldtype": "Float", "width": 115},
		{"label": _("Filled (kg)"), "fieldname": "current_stock_kg", "fieldtype": "Float", "width": 115},
		{"label": _("Remaining Space (kg)"), "fieldname": "available_space_kg", "fieldtype": "Float", "width": 140},
		{"label": _("Avg Moisture (%)"), "fieldname": "avg_moisture_percentage", "fieldtype": "Percent", "width": 115},
		{"label": _("Item"), "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 130},
		{"label": _("Item Qty (kg)"), "fieldname": "item_qty_kg", "fieldtype": "Float", "width": 110},
		{"label": _("Avg Expiry Date"), "fieldname": "item_avg_expiry_date", "fieldtype": "Date", "width": 115},
		{"label": _("Remaining Days"), "fieldname": "remaining_days", "fieldtype": "Int", "width": 115},
	]

	lot_filters = {}
	if filters.get("fill_status"):
		lot_filters["fill_status"] = filters["fill_status"]
	if filters.get("storage_type"):
		lot_filters["storage_type"] = filters["storage_type"]

	lots = frappe.get_all(
		"Feed Lot Master",
		filters=lot_filters,
		fields=[
			"name",
			"lot_name",
			"storage_type",
			"fill_status",
			"total_capacity_kg",
			"current_stock_kg",
			"available_space_kg",
			"avg_moisture_percentage",
		],
		order_by="lot_name asc",
	)

	today_str = nowdate()
	rows = []
	for lot in lots:
		items = frappe.get_all(
			"Feed Lot Item Stock",
			filters={"parent": lot.name},
			fields=["item_code", "current_qty_kg", "item_avg_expiry_date"],
		)
		if not items:
			rows.append(
				{
					"lot_name": lot.name,
					"storage_type": lot.storage_type,
					"fill_status": lot.fill_status,
					"total_capacity_kg": flt(lot.total_capacity_kg, 2),
					"current_stock_kg": flt(lot.current_stock_kg, 2),
					"available_space_kg": flt(lot.available_space_kg, 2),
					"avg_moisture_percentage": flt(lot.avg_moisture_percentage, 2),
				}
			)
			continue

		for item in items:
			rem_days = (
				date_diff(item.item_avg_expiry_date, today_str) if item.item_avg_expiry_date else None
			)
			rows.append(
				{
					"lot_name": lot.name,
					"storage_type": lot.storage_type,
					"fill_status": lot.fill_status,
					"total_capacity_kg": flt(lot.total_capacity_kg, 2),
					"current_stock_kg": flt(lot.current_stock_kg, 2),
					"available_space_kg": flt(lot.available_space_kg, 2),
					"avg_moisture_percentage": flt(lot.avg_moisture_percentage, 2),
					"item_code": item.item_code,
					"item_qty_kg": flt(item.current_qty_kg, 2),
					"item_avg_expiry_date": item.item_avg_expiry_date,
					"remaining_days": rem_days,
				}
			)

	return columns, rows
