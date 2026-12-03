import frappe
from frappe import _
from frappe.utils import date_diff, flt, nowdate

CRITICAL_DAYS = 7
WARNING_DAYS = 15
ALERT_ROLES = ("Stock Manager", "Quality Manager")


@frappe.whitelist()
def get_expiring_lot_items(max_days=WARNING_DAYS):
	"""Return all non-Closed lot items whose weighted avg expiry is within max_days."""
	lot = frappe.qb.DocType("Feed Lot Master")
	lot_item = frappe.qb.DocType("Feed Lot Item Stock")

	rows = (
		frappe.qb.from_(lot_item)
		.inner_join(lot)
		.on(lot.name == lot_item.parent)
		.select(
			lot.name.as_("lot_name"),
			lot.fill_status,
			lot_item.item_code,
			lot_item.item_name,
			lot_item.current_qty_kg,
			lot_item.item_avg_expiry_date,
		)
		.where((lot.fill_status != "Closed") & (lot_item.item_avg_expiry_date.isnotnull()))
	).run(as_dict=True)

	today_str = nowdate()
	expiring = []
	for r in rows:
		rem = date_diff(r["item_avg_expiry_date"], today_str)
		if rem <= int(max_days):
			r["remaining_days"] = rem
			r["severity"] = "Critical" if rem <= CRITICAL_DAYS else "Near-Expiry"
			r["current_qty_kg"] = flt(r["current_qty_kg"], 2)
			expiring.append(r)

	expiring.sort(key=lambda x: x["remaining_days"])
	return expiring


def send_lot_expiry_alerts():
	"""Daily job: notify Stock & Quality Managers of lot items with <= 7 or <= 15 days left."""
	expiring = get_expiring_lot_items(WARNING_DAYS)
	if not expiring:
		return 0

	recipients = _get_alert_recipients()
	if not recipients:
		return 0

	subject = _("PAF Lot Expiry Alert: {0} item(s) expiring within {1} days").format(
		len(expiring), WARNING_DAYS
	)
	body = _build_alert_html(expiring)

	sent_count = 0
	for user_email in recipients:
		already_sent = frappe.db.exists(
			"Notification Log",
			{
				"for_user": user_email,
				"subject": subject,
				"creation": [">=", f"{nowdate()} 00:00:00"],
			},
		)
		if already_sent:
			continue

		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"subject": subject,
				"email_content": body,
				"type": "Alert",
				"for_user": user_email,
				"document_type": "Feed Lot Master",
				"document_name": expiring[0]["lot_name"],
			}
		).insert(ignore_permissions=True)
		sent_count += 1

	try:
		frappe.sendmail(recipients=recipients, subject=subject, message=body, delayed=True)
	except Exception:
		frappe.log_error("PAF Lot Expiry Email Alert skipped (no outgoing mail configured)")

	return sent_count


def _get_alert_recipients():
	has_role = frappe.qb.DocType("Has Role")
	user = frappe.qb.DocType("User")

	return (
		frappe.qb.from_(has_role)
		.inner_join(user)
		.on(user.name == has_role.parent)
		.select(user.name)
		.distinct()
		.where(
			(has_role.role.isin(ALERT_ROLES))
			& (has_role.parenttype == "User")
			& (user.enabled == 1)
			& (user.name != "Guest")
		)
	).run(pluck=True)


def _build_alert_html(expiring):
	rows = "".join(
		f"<tr><td>{frappe.utils.escape_html(r['lot_name'])}</td>"
		f"<td>{frappe.utils.escape_html(r['item_name'] or r['item_code'])}</td>"
		f"<td>{r['current_qty_kg']} kg</td>"
		f"<td>{r['item_avg_expiry_date']}</td>"
		f"<td><b>{r['remaining_days']}d ({r['severity']})</b></td></tr>"
		for r in expiring
	)
	return (
		"<p>The following Feed Lot items are nearing expiry or expired:</p>"
		"<table border='1' cellpadding='5' cellspacing='0'>"
		"<thead><tr><th>Lot</th><th>Item</th><th>Qty</th><th>Avg Expiry</th><th>Remaining</th></tr></thead>"
		f"<tbody>{rows}</tbody></table>"
	)
