import frappe
from frappe import _
from frappe.utils import flt, now_datetime

ALLOWED_NAMING_SERIES = "PUR-ORD-.YYYY.-"
LOCKED_PO_FIELDS = (
	"naming_series",
	"supplier",
	"company",
	"order_type",
	"schedule_date",
	"currency",
	"buying_price_list",
	"items",
	"taxes",
)


def validate_purchase_order(doc, method=None):
	"""Run all PAF Purchase Order governance checks on validate."""
	enforce_sequential_naming(doc)
	sync_po_approval_state(doc)
	validate_purchase_order_lock(doc)
	validate_po_rejection_reason(doc)


def validate_purchase_order_update_after_submit(doc, method=None):
	"""Enforce approval lock and rejection reason on submitted PO updates."""
	validate_purchase_order_lock(doc)
	validate_po_rejection_reason(doc)


def before_cancel_purchase_order(doc, method=None):
	"""Require a mandatory reason before cancelling a Purchase Order."""
	if not (doc.custom_return_reason or "").strip():
		frappe.throw(
			_("Please provide a Return / Cancellation Reason before cancelling Purchase Order {0}.").format(
				doc.name
			)
		)
	doc.custom_admin_approval_status = "Cancelled"


def on_update_after_submit_po(doc, method=None):
	"""Keep custom_admin_approval_status synced with ERPNext Completed lifecycle."""
	if doc.custom_admin_approval_status in ("Returned", "Cancelled"):
		return

	if _is_po_completed(doc) and doc.custom_admin_approval_status != "Completed":
		doc.db_set("custom_admin_approval_status", "Completed", update_modified=False)


def validate_linked_po_approved(doc, method=None):
	"""Block Purchase Receipt, Purchase Invoice, or Stock Entry if linked PO is not Approved."""
	po_names = _collect_linked_po_names(doc)
	if doc.doctype == "Purchase Receipt" and not po_names:
		frappe.throw(
			_("Purchase Receipt can only be created against an Approved Purchase Order.")
		)

	for po_name in po_names:
		po_info = frappe.db.get_value(
			"Purchase Order",
			po_name,
			["docstatus", "custom_admin_approval_status", "workflow_state", "status"],
			as_dict=True,
		)
		if not po_info:
			continue

		current_status = (
			po_info.custom_admin_approval_status
			or po_info.workflow_state
			or po_info.status
			or "Draft"
		)
		if po_info.docstatus != 1 or current_status not in ("Approved", "Completed"):
			frappe.throw(
				_(
					"Cannot create or submit {0} against Purchase Order {1}. "
					"Current PO status is '{2}'. Only Approved Purchase Orders are allowed."
				).format(doc.doctype, po_name, current_status)
			)


@frappe.whitelist()
def mark_po_as_returned(po_name, reason):
	"""Mark a submitted Purchase Order as Returned with a mandatory reason."""
	if not any(role in frappe.get_roles() for role in ("Purchase Manager", "System Manager")):
		frappe.throw(_("Only a Purchase Manager or System Manager can mark a PO as Returned."), frappe.PermissionError)

	reason_text = (reason or "").strip()
	if not reason_text:
		frappe.throw(_("Return Reason is mandatory when returning a Purchase Order to the supplier."))

	doc = frappe.get_doc("Purchase Order", po_name)
	doc.check_permission("write")

	if doc.docstatus != 1:
		frappe.throw(_("Only an Approved (submitted) Purchase Order can be marked as Returned."))

	if doc.custom_admin_approval_status in ("Returned", "Cancelled"):
		frappe.throw(_("Purchase Order {0} is already {1}.").format(doc.name, doc.custom_admin_approval_status))

	doc.db_set(
		{
			"custom_return_reason": reason_text,
			"custom_admin_approval_status": "Returned",
			"workflow_state": "Returned",
			"custom_approval_locked": 1,
		}
	)
	doc.add_comment("Comment", _("PO marked as Returned to Supplier. Reason: {0}").format(reason_text))
	return {"status": "Returned", "name": doc.name}


def enforce_sequential_naming(doc):
	"""Ensure PO uses strict sequential naming series without manual overrides."""
	if doc.is_new() and doc.naming_series != ALLOWED_NAMING_SERIES:
		doc.naming_series = ALLOWED_NAMING_SERIES


def sync_po_approval_state(doc):
	"""Sync custom_admin_approval_status and approval audit metadata from workflow/docstatus."""
	if doc.docstatus == 2:
		doc.custom_admin_approval_status = "Cancelled"
		return

	if doc.custom_admin_approval_status == "Returned":
		return

	workflow_state = getattr(doc, "workflow_state", None)
	if workflow_state in ("Draft", "Pending Approval", "Approved", "Returned", "Cancelled"):
		doc.custom_admin_approval_status = workflow_state
	elif doc.docstatus == 1:
		doc.custom_admin_approval_status = "Approved"
	else:
		doc.custom_admin_approval_status = "Draft"

	if doc.custom_admin_approval_status == "Approved":
		if not doc.custom_approval_locked:
			doc.custom_approval_locked = 1
		if not doc.custom_approved_by:
			doc.custom_approved_by = frappe.session.user
		if not doc.custom_approved_on:
			doc.custom_approved_on = now_datetime()

	if doc.docstatus == 1 and _is_po_completed(doc):
		doc.custom_admin_approval_status = "Completed"


def validate_purchase_order_lock(doc):
	"""Prevent modifications to core fields once a Purchase Order is Approved."""
	if doc.is_new():
		return

	old_doc = doc.get_doc_before_save()
	if not old_doc:
		return

	is_locked = old_doc.custom_approval_locked or old_doc.custom_admin_approval_status in (
		"Approved",
		"Completed",
	)
	if not is_locked:
		return

	for field in LOCKED_PO_FIELDS:
		if _field_changed(old_doc, doc, field):
			frappe.throw(
				_("Purchase Order {0} is locked after Approval. Modifying '{1}' is prohibited.").format(
					doc.name, field
				)
			)


def validate_po_rejection_reason(doc):
	"""Ensure Returned or Cancelled Purchase Orders always carry a reason."""
	status_values = {doc.custom_admin_approval_status, getattr(doc, "workflow_state", None)}
	if status_values & {"Returned", "Cancelled"} and not (doc.custom_return_reason or "").strip():
		frappe.throw(
			_("Please provide a Return / Cancellation Reason before returning or cancelling this Purchase Order.")
		)


def _is_po_completed(doc):
	return doc.status == "Completed" or (flt(doc.per_received) >= 100 and flt(doc.per_billed) >= 100)


def _collect_linked_po_names(doc):
	po_names = set()
	if doc.get("purchase_order"):
		po_names.add(doc.purchase_order)
	for item in doc.get("items") or []:
		if item.get("purchase_order"):
			po_names.add(item.purchase_order)
	return sorted(po_names)


def _field_changed(old_doc, new_doc, field):
	old_val = old_doc.get(field)
	new_val = new_doc.get(field)
	if isinstance(old_val, list) and isinstance(new_val, list):
		if len(old_val) != len(new_val):
			return True
		return any(o.as_dict() != n.as_dict() for o, n in zip(old_val, new_val))
	return old_val != new_val
