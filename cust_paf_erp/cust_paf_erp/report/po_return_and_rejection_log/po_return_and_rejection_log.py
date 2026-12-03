import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = filters or {}
	columns = [
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("DocType"), "fieldname": "ref_doctype", "fieldtype": "Data", "width": 135},
		{"label": _("Document"), "fieldname": "ref_name", "fieldtype": "Dynamic Link", "options": "ref_doctype", "width": 150},
		{"label": _("Supplier"), "fieldname": "supplier", "fieldtype": "Link", "options": "Supplier", "width": 160},
		{"label": _("Weighbridge Slip No"), "fieldname": "weighbridge_slip_no", "fieldtype": "Data", "width": 140},
		{"label": _("Full Qty (kg)"), "fieldname": "total_qty", "fieldtype": "Float", "width": 115},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 125},
		{"label": _("Return / Rejection Reason"), "fieldname": "reason", "fieldtype": "Data", "width": 260},
	]

	rows = []
	rows.extend(_get_returned_pos(filters))
	rows.extend(_get_rejected_prs(filters))
	rows.sort(key=lambda r: str(r.get("posting_date") or ""), reverse=True)
	return columns, rows


def _get_returned_pos(filters):
	po_filters = {"custom_admin_approval_status": ["in", ["Returned", "Cancelled"]]}
	if filters.get("supplier"):
		po_filters["supplier"] = filters["supplier"]
	if filters.get("from_date"):
		po_filters["transaction_date"] = [">=", filters["from_date"]]
	if filters.get("to_date"):
		po_filters["transaction_date"] = ["<=", filters["to_date"]]

	pos = frappe.get_all(
		"Purchase Order",
		filters=po_filters,
		fields=[
			"name",
			"transaction_date",
			"supplier",
			"total_qty",
			"custom_admin_approval_status",
			"custom_return_reason",
		],
	)
	return [
		{
			"posting_date": d.transaction_date,
			"ref_doctype": "Purchase Order",
			"ref_name": d.name,
			"supplier": d.supplier,
			"weighbridge_slip_no": "",
			"total_qty": flt(d.total_qty, 2),
			"status": d.custom_admin_approval_status,
			"reason": d.custom_return_reason,
		}
		for d in pos
	]


def _get_rejected_prs(filters):
	pr_filters = {"custom_rejected_full_truck": 1}
	if filters.get("supplier"):
		pr_filters["supplier"] = filters["supplier"]
	if filters.get("from_date"):
		pr_filters["posting_date"] = [">=", filters["from_date"]]
	if filters.get("to_date"):
		pr_filters["posting_date"] = ["<=", filters["to_date"]]

	prs = frappe.get_all(
		"Purchase Receipt",
		filters=pr_filters,
		fields=[
			"name",
			"posting_date",
			"supplier",
			"custom_weighbridge_slip_no",
			"total_qty",
			"custom_return_reason",
		],
	)
	return [
		{
			"posting_date": d.posting_date,
			"ref_doctype": "Purchase Receipt",
			"ref_name": d.name,
			"supplier": d.supplier,
			"weighbridge_slip_no": d.custom_weighbridge_slip_no,
			"total_qty": flt(d.total_qty, 2),
			"status": "Full Truck Rejected",
			"reason": d.custom_return_reason,
		}
		for d in prs
	]
