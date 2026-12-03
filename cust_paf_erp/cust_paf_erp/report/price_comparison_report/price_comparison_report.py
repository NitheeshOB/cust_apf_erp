import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = filters or {}
	columns = [
		{"label": _("Price Sheet"), "fieldname": "name", "fieldtype": "Link", "options": "Weekly Feed Price Sheet", "width": 150},
		{"label": _("Sheet Title"), "fieldname": "sheet_title", "fieldtype": "Data", "width": 160},
		{"label": _("Finished Feed"), "fieldname": "finished_item", "fieldtype": "Link", "options": "Item", "width": 150},
		{"label": _("Effective From"), "fieldname": "effective_from", "fieldtype": "Date", "width": 110},
		{"label": _("Effective To"), "fieldname": "effective_to", "fieldtype": "Date", "width": 110},
		{"label": _("Raw Material / Ton"), "fieldname": "raw_material_cost_per_ton", "fieldtype": "Currency", "width": 140},
		{"label": _("Total Cost / Ton"), "fieldname": "total_cost_price_per_ton", "fieldtype": "Currency", "width": 130},
		{"label": _("PAF Selling / Ton"), "fieldname": "selling_price_per_ton", "fieldtype": "Currency", "width": 135},
		{"label": _("Legacy Rate / Ton"), "fieldname": "legacy_software_rate_per_ton", "fieldtype": "Currency", "width": 135},
		{"label": _("Variance vs Legacy (%)"), "fieldname": "variance_vs_legacy_pct", "fieldtype": "Float", "width": 145},
	]

	sheet_filters = {"docstatus": ["<", 2]}
	if filters.get("finished_item"):
		sheet_filters["finished_item"] = filters["finished_item"]
	if filters.get("from_date"):
		sheet_filters["effective_from"] = [">=", filters["from_date"]]
	if filters.get("to_date"):
		sheet_filters["effective_to"] = ["<=", filters["to_date"]]

	data = frappe.get_all(
		"Weekly Feed Price Sheet",
		filters=sheet_filters,
		fields=[
			"name",
			"sheet_title",
			"finished_item",
			"effective_from",
			"effective_to",
			"raw_material_cost_per_ton",
			"total_cost_price_per_ton",
			"selling_price_per_ton",
			"legacy_software_rate_per_ton",
			"variance_vs_legacy_pct",
		],
		order_by="effective_from desc",
	)
	for row in data:
		row["variance_vs_legacy_pct"] = flt(row.get("variance_vs_legacy_pct"), 2)
	return columns, data
