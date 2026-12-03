import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
	filters = filters or {}
	columns = [
		{"label": _("Tier"), "fieldname": "tier", "fieldtype": "Data", "width": 170},
		{"label": _("Date"), "fieldname": "posting_date", "fieldtype": "Date", "width": 100},
		{"label": _("DocType"), "fieldname": "ref_doctype", "fieldtype": "Data", "width": 130},
		{"label": _("Document"), "fieldname": "ref_name", "fieldtype": "Dynamic Link", "options": "ref_doctype", "width": 150},
		{"label": _("Party / Lot"), "fieldname": "party_or_lot", "fieldtype": "Data", "width": 160},
		{"label": _("Expected / Challan (kg)"), "fieldname": "expected_kg", "fieldtype": "Float", "width": 150},
		{"label": _("Actual / Net (kg)"), "fieldname": "actual_kg", "fieldtype": "Float", "width": 140},
		{"label": _("Variance (kg)"), "fieldname": "variance_kg", "fieldtype": "Float", "width": 120},
		{"label": _("Variance (%)"), "fieldname": "variance_pct", "fieldtype": "Float", "width": 110},
	]

	tier = filters.get("tier")
	rows = []
	if not tier or tier == "Tier 1: Procurement":
		rows.extend(_get_tier1_procurement(filters))
	if not tier or tier == "Tier 2: Milling":
		rows.extend(_get_tier2_milling(filters))
	if not tier or tier == "Tier 3: Dispatch":
		rows.extend(_get_tier3_dispatch(filters))

	rows.sort(key=lambda r: str(r.get("posting_date") or ""), reverse=True)
	return columns, rows


def _get_tier1_procurement(filters):
	pr_filters = {"docstatus": 1, "custom_supplier_challan_weight_kg": [">", 0]}
	if filters.get("from_date"):
		pr_filters["posting_date"] = [">=", filters["from_date"]]
	if filters.get("to_date"):
		pr_filters["posting_date"] = ["<=", filters["to_date"]]
	if filters.get("supplier"):
		pr_filters["supplier"] = filters["supplier"]

	prs = frappe.get_all(
		"Purchase Receipt",
		filters=pr_filters,
		fields=[
			"name",
			"posting_date",
			"supplier",
			"custom_supplier_challan_weight_kg",
			"custom_net_weight_kg",
			"custom_weighbridge_variance_kg",
			"custom_weighbridge_variance_pct",
		],
	)
	return [
		{
			"tier": "Tier 1: Procurement",
			"posting_date": d.posting_date,
			"ref_doctype": "Purchase Receipt",
			"ref_name": d.name,
			"party_or_lot": d.supplier,
			"expected_kg": flt(d.custom_supplier_challan_weight_kg, 2),
			"actual_kg": flt(d.custom_net_weight_kg, 2),
			"variance_kg": flt(d.custom_weighbridge_variance_kg, 2),
			"variance_pct": flt(d.custom_weighbridge_variance_pct, 2),
		}
		for d in prs
	]


def _get_tier2_milling(filters):
	se_filters = {"docstatus": 1, "stock_entry_type": "Manufacture"}
	if filters.get("from_date"):
		se_filters["posting_date"] = [">=", filters["from_date"]]
	if filters.get("to_date"):
		se_filters["posting_date"] = ["<=", filters["to_date"]]

	ses = frappe.get_all(
		"Stock Entry",
		filters=se_filters,
		fields=["name", "posting_date", "work_order", "custom_milling_variance_pct"],
	)
	out = []
	for d in ses:
		items = frappe.get_all(
			"Stock Entry Detail",
			filters={"parent": d.name},
			fields=["s_warehouse", "t_warehouse", "transfer_qty"],
		)
		in_kg = sum(flt(i.transfer_qty) for i in items if i.s_warehouse and not i.t_warehouse)
		out_kg = sum(flt(i.transfer_qty) for i in items if i.t_warehouse and not i.s_warehouse)
		out.append(
			{
				"tier": "Tier 2: Milling",
				"posting_date": d.posting_date,
				"ref_doctype": "Stock Entry",
				"ref_name": d.name,
				"party_or_lot": d.work_order or "Direct Batch",
				"expected_kg": flt(in_kg, 2),
				"actual_kg": flt(out_kg, 2),
				"variance_kg": flt(in_kg - out_kg, 2),
				"variance_pct": flt(d.custom_milling_variance_pct, 2),
			}
		)
	return out


def _get_tier3_dispatch(filters):
	dn = frappe.qb.DocType("Delivery Note")
	dni = frappe.qb.DocType("Delivery Note Item")
	query = (
		frappe.qb.from_(dni)
		.inner_join(dn)
		.on(dn.name == dni.parent)
		.select(
			dn.name,
			dn.posting_date,
			dn.customer,
			dni.custom_gross_dispatch_weight_kg,
			dni.custom_exact_net_billed_weight_kg,
		)
		.where((dn.docstatus == 1) & (dni.custom_gross_dispatch_weight_kg > 0))
	)
	if filters.get("from_date"):
		query = query.where(dn.posting_date >= filters["from_date"])
	if filters.get("to_date"):
		query = query.where(dn.posting_date <= filters["to_date"])

	out = []
	for d in query.run(as_dict=True):
		gross = flt(d.custom_gross_dispatch_weight_kg, 2)
		net = flt(d.custom_exact_net_billed_weight_kg, 2)
		var_kg = flt(gross - net, 2)
		var_pct = flt((abs(var_kg) / gross) * 100.0, 2) if gross > 0 else 0.0
		out.append(
			{
				"tier": "Tier 3: Dispatch",
				"posting_date": d.posting_date,
				"ref_doctype": "Delivery Note",
				"ref_name": d.name,
				"party_or_lot": d.customer,
				"expected_kg": gross,
				"actual_kg": net,
				"variance_kg": var_kg,
				"variance_pct": var_pct,
			}
		)
	return out
