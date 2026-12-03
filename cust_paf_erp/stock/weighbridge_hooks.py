import frappe
from frappe import _
from frappe.utils import flt

DEFAULT_BAG_TARE_KG = 0.12
DEFAULT_WEIGHBRIDGE_VARIANCE_PCT = 0.5
GRAIN_CLASSIFICATIONS = ("Macro Grain", "Protein Meal")


def validate_purchase_receipt(doc, method=None):
	"""Run weighbridge, bag tare deduction, and variance checks on Purchase Receipt."""
	validate_weighbridge_slip_mandatory(doc)
	compute_weighbridge_weights(doc)
	process_purchase_receipt_bag_tare(doc)
	calculate_and_validate_weighbridge_variance(doc)


def process_delivery_note_exact_net_dispatch(doc, method=None):
	"""Deduct packaging bag tare so Delivery Note bills strictly on exact net feed kg."""
	defaults = _get_milling_defaults()
	default_tare = defaults["empty_bag_tare_kg"]

	for item in doc.items or []:
		bag_count = flt(item.get("custom_bag_count"))
		gross_dispatch = flt(item.get("custom_gross_dispatch_weight_kg"))
		if bag_count <= 0 or gross_dispatch <= 0:
			continue

		bag_tare = flt(item.get("custom_empty_bag_tare_kg")) or default_tare
		item.custom_empty_bag_tare_kg = bag_tare
		total_tare = bag_count * bag_tare
		exact_net = gross_dispatch - total_tare

		if exact_net <= 0:
			frappe.throw(
				_("Row #{0}: Net dispatched feed weight cannot be zero or negative ({1} kg tare).").format(
					item.idx, total_tare
				)
			)

		conv = flt(item.conversion_factor) or 1.0
		item.qty = exact_net
		item.stock_qty = exact_net * conv
		item.custom_exact_net_billed_weight_kg = exact_net


def before_cancel_purchase_receipt(doc, method=None):
	"""Require a mandatory cancellation reason before cancelling a Purchase Receipt."""
	if not (doc.custom_return_reason or "").strip():
		frappe.throw(
			_("Please provide a Rejection / Cancellation Reason before cancelling Purchase Receipt {0}.").format(
				doc.name
			)
		)


@frappe.whitelist()
def reject_purchase_receipt_truck(pr_name, reason):
	"""Reject the entire truckload (no partial inward) with a mandatory reason."""
	reason_text = (reason or "").strip()
	if not reason_text:
		frappe.throw(_("Rejection Reason is mandatory when rejecting a truckload."))

	doc = frappe.get_doc("Purchase Receipt", pr_name)
	doc.check_permission("write")

	if doc.docstatus == 2:
		frappe.throw(_("Purchase Receipt {0} is already cancelled.").format(doc.name))

	if doc.docstatus == 1:
		doc.db_set(
			{
				"custom_return_reason": reason_text,
				"custom_rejected_full_truck": 1,
			},
			update_modified=False,
		)
		doc.reload()
		doc.cancel()
	else:
		doc.custom_return_reason = reason_text
		doc.custom_rejected_full_truck = 1
		doc.save()

	doc.add_comment("Comment", _("Full truckload rejected. Reason: {0}").format(reason_text))
	return {"status": "Rejected", "name": doc.name}


@frappe.whitelist()
def get_weighbridge_defaults():
	"""Return weighbridge and bag tare defaults from Feed Milling Settings or fallback."""
	return _get_milling_defaults()


def validate_weighbridge_slip_mandatory(doc):
	"""Require weighbridge slip number for Macro Grain / Protein Meal receipts."""
	has_grain = _receipt_has_grain_items(doc)
	if has_grain and not (doc.custom_weighbridge_slip_no or "").strip():
		frappe.throw(_("Weighbridge Slip No is mandatory for Macro Grain / Protein Meal inward."))

	if doc.custom_weighbridge_type == "Away" and not (doc.custom_away_weighbridge_slip_no or "").strip():
		frappe.throw(_("Away Weighbridge Slip No is required when Weighbridge Type is 'Away'."))


def compute_weighbridge_weights(doc):
	"""Compute net received weight and away-bridge variance."""
	gross = flt(doc.custom_gross_weight_kg)
	tare = flt(doc.custom_tare_weight_kg)

	if gross > 0 and tare > 0:
		net = gross - tare
		if net <= 0:
			frappe.throw(_("Net Received Weight (Gross - Tare) must be greater than zero."))
		doc.custom_net_weight_kg = net

		if doc.custom_weighbridge_type == "Away" and flt(doc.custom_away_weighbridge_weight_kg) > 0:
			doc.custom_bridge_variance_kg = flt(doc.custom_away_weighbridge_weight_kg) - net


def process_purchase_receipt_bag_tare(doc):
	"""Deduct empty bag tare from gross bagged weight so stock posts exact net kg."""
	defaults = _get_milling_defaults()
	if not defaults["auto_deduct"]:
		return

	for item in doc.items:
		bag_count = flt(item.custom_bag_count)
		gross_weight = flt(item.custom_gross_bagged_weight_kg)
		if bag_count <= 0 or gross_weight <= 0:
			continue

		bag_tare = flt(item.custom_empty_bag_tare_kg) or defaults["empty_bag_tare_kg"]
		item.custom_empty_bag_tare_kg = bag_tare
		total_tare = bag_count * bag_tare
		exact_net = gross_weight - total_tare

		if exact_net <= 0:
			frappe.throw(
				_("Row #{0}: Net material weight cannot be zero or negative after bag tare deduction ({1} kg).").format(
					item.idx, total_tare
				)
			)

		conv = flt(item.conversion_factor) or 1.0
		item.qty = exact_net
		item.stock_qty = exact_net * conv
		item.received_qty = exact_net + flt(item.rejected_qty)
		item.received_stock_qty = item.received_qty * conv


def calculate_and_validate_weighbridge_variance(doc):
	"""Compare supplier challan weight vs net received weight and enforce tolerance."""
	challan = flt(doc.custom_supplier_challan_weight_kg)
	net_received = flt(doc.custom_net_weight_kg)
	if challan <= 0 or net_received <= 0:
		return

	variance_kg = challan - net_received
	variance_pct = flt((abs(variance_kg) / challan) * 100.0, 2)
	doc.custom_weighbridge_variance_kg = variance_kg
	doc.custom_weighbridge_variance_pct = variance_pct

	defaults = _get_milling_defaults()
	allowed_pct = defaults["allowed_weighbridge_variance_pct"]

	if variance_pct > allowed_pct:
		doc.custom_variance_exceeded = 1
		if doc.docstatus == 1 and not doc.custom_variance_override_approved:
			frappe.throw(
				_(
					"Weighbridge Variance ({0}%) exceeds factory tolerance ({1}%). "
					"Supplier Challan: {2} kg, Net Received: {3} kg. Supervisor override is required."
				).format(variance_pct, allowed_pct, challan, net_received)
			)
	else:
		doc.custom_variance_exceeded = 0


def _receipt_has_grain_items(doc):
	item_codes = [d.item_code for d in (doc.items or []) if d.item_code]
	if not item_codes:
		return False

	classifications = frappe.get_all(
		"Item",
		filters={"name": ["in", item_codes]},
		pluck="custom_ingredient_classification",
	)
	return any(c in GRAIN_CLASSIFICATIONS for c in classifications)


def _get_milling_defaults():
	if frappe.db.exists("DocType", "Feed Milling Settings"):
		settings = frappe.get_cached_doc("Feed Milling Settings")
		return {
			"empty_bag_tare_kg": flt(settings.get("default_empty_bag_tare_kg")) or DEFAULT_BAG_TARE_KG,
			"allowed_weighbridge_variance_pct": flt(settings.get("default_allowed_weighbridge_variance_pct"))
			or DEFAULT_WEIGHBRIDGE_VARIANCE_PCT,
			"auto_deduct": bool(settings.get("enable_automatic_bag_tare_deduction", 1)),
		}
	return {
		"empty_bag_tare_kg": DEFAULT_BAG_TARE_KG,
		"allowed_weighbridge_variance_pct": DEFAULT_WEIGHBRIDGE_VARIANCE_PCT,
		"auto_deduct": True,
	}
