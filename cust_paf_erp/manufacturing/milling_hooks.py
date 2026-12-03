import frappe
from frappe import _
from frappe.utils import flt

DEFAULT_MILLING_VARIANCE_PCT = 1.5


def validate_milling_stock_entry(doc, method=None):
	"""Sync exact dosed net weights and alert (without blocking) on milling yield variance."""
	apply_exact_net_dosing(doc)

	if doc.stock_entry_type != "Manufacture":
		return

	input_kg = sum(flt(r.transfer_qty or r.qty) for r in (doc.items or []) if r.s_warehouse and not r.t_warehouse)
	output_kg = sum(flt(r.transfer_qty or r.qty) for r in (doc.items or []) if r.t_warehouse and not r.s_warehouse)
	if input_kg <= 0 or output_kg <= 0:
		return

	variance_pct = flt((abs(input_kg - output_kg) / input_kg) * 100.0, 2)
	doc.custom_milling_variance_pct = variance_pct

	allowed_pct = _get_allowed_milling_variance_pct()
	if variance_pct > allowed_pct:
		doc.custom_milling_variance_exceeded = 1
		frappe.msgprint(
			_(
				"Milling Variance Threshold Exceeded: {0}% (Allowed: {1}%). "
				"Input: {2} kg, Output: {3} kg. Logged for review (production not blocked)."
			).format(variance_pct, allowed_pct, input_kg, output_kg),
			title=_("Milling Variance Alert"),
			indicator="orange",
			alert=True,
		)
	else:
		doc.custom_milling_variance_exceeded = 0


def apply_exact_net_dosing(doc):
	"""Use exact net kg dosed on the scale (no bag-fraction entry)."""
	for row in doc.items or []:
		dosed_kg = flt(row.get("custom_exact_net_dosed_kg"), 4)
		if dosed_kg > 0:
			row.qty = dosed_kg
			row.transfer_qty = dosed_kg * (flt(row.conversion_factor) or 1.0)


def _get_allowed_milling_variance_pct():
	if frappe.db.exists("DocType", "Feed Milling Settings"):
		val = frappe.db.get_single_value("Feed Milling Settings", "default_allowed_milling_variance_pct")
		if flt(val) > 0:
			return flt(val)
	return DEFAULT_MILLING_VARIANCE_PCT
