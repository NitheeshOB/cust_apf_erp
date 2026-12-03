import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def after_install():
	setup_purchase_order_customizations()
	setup_purchase_receipt_customizations()
	setup_stock_lot_customizations()
	setup_selling_dispatch_customizations()
	seed_feed_milling_settings()


def after_migrate():
	setup_purchase_order_customizations()
	setup_purchase_receipt_customizations()
	setup_stock_lot_customizations()
	setup_selling_dispatch_customizations()
	seed_feed_milling_settings()


def seed_feed_milling_settings():
	"""Populate default values on Feed Milling Settings if not yet configured."""
	if not frappe.db.exists("DocType", "Feed Milling Settings"):
		return

	settings = frappe.get_single("Feed Milling Settings")
	if settings.valuation_cutoff_day:
		return

	settings.update(
		{
			"consumption_overhead_pct": 1.5,
			"default_labour_charge_per_ton": 0.0,
			"default_selling_margin_pct": 8.0,
			"valuation_cutoff_day": "Thursday",
			"rate_cycle_frequency": "Weekly",
			"rate_effective_start_day": "Friday",
			"auto_generate_price_sheets": 0,
			"default_allowed_weighbridge_variance_pct": 0.5,
			"default_allowed_milling_variance_pct": 1.5,
			"default_empty_bag_tare_kg": 0.12,
			"enable_automatic_bag_tare_deduction": 1,
			"default_packaging_type": "Bagged",
			"default_bag_size_kg": 60.0,
		}
	)
	settings.save(ignore_permissions=True)


def setup_purchase_order_customizations():
	"""Create PAF custom fields, property setters, and approval workflow for Purchase Order."""
	create_po_custom_fields()
	create_po_property_setters()
	create_po_workflow()


def setup_purchase_receipt_customizations():
	"""Create PAF custom fields for Purchase Receipt, Purchase Receipt Item, and Item."""
	create_pr_custom_fields()


def setup_stock_lot_customizations():
	"""Create PAF lot tracking custom fields on Stock Entry Detail."""
	if not frappe.db.exists("DocType", "Feed Lot Master"):
		return

	custom_fields = {
		"Stock Entry Detail": [
			{
				"fieldname": "custom_source_lot",
				"label": "Source Lot",
				"fieldtype": "Link",
				"options": "Feed Lot Master",
				"insert_after": "s_warehouse",
				"in_list_view": 1,
			},
			{
				"fieldname": "custom_target_lot",
				"label": "Target Lot",
				"fieldtype": "Link",
				"options": "Feed Lot Master",
				"insert_after": "t_warehouse",
				"in_list_view": 1,
			},
			{
				"fieldname": "custom_is_direct_consumption",
				"label": "Direct Consumption Move",
				"fieldtype": "Check",
				"default": "0",
				"insert_after": "custom_target_lot",
			},
			{
				"fieldname": "custom_is_emergency_movement",
				"label": "Is Emergency Movement",
				"fieldtype": "Check",
				"default": "0",
				"read_only": 1,
				"insert_after": "custom_is_direct_consumption",
			},
			{
				"fieldname": "custom_emergency_moved_by",
				"label": "Emergency Moved By",
				"fieldtype": "Link",
				"options": "User",
				"read_only": 1,
				"insert_after": "custom_is_emergency_movement",
			},
			{
				"fieldname": "custom_emergency_moved_role",
				"label": "Emergency Moved Role",
				"fieldtype": "Data",
				"read_only": 1,
				"insert_after": "custom_emergency_moved_by",
			},
			{
				"fieldname": "custom_emergency_moved_on",
				"label": "Emergency Moved On",
				"fieldtype": "Datetime",
				"read_only": 1,
				"insert_after": "custom_emergency_moved_role",
			},
			{
				"fieldname": "custom_override_logged",
				"label": "Override Logged",
				"fieldtype": "Check",
				"default": "0",
				"read_only": 1,
				"insert_after": "custom_emergency_moved_on",
			},
			{
				"fieldname": "custom_exact_net_dosed_kg",
				"label": "Exact Dosed Net Weight (kg)",
				"fieldtype": "Float",
				"precision": "4",
				"insert_after": "qty",
			},
		],
		"Stock Entry": [
			{
				"fieldname": "custom_milling_variance_pct",
				"label": "Milling Yield Variance (%)",
				"fieldtype": "Float",
				"precision": "2",
				"read_only": 1,
				"insert_after": "total_amount",
			},
			{
				"fieldname": "custom_milling_variance_exceeded",
				"label": "Milling Variance Exceeded",
				"fieldtype": "Check",
				"default": "0",
				"read_only": 1,
				"insert_after": "custom_milling_variance_pct",
			},
		],
	}
	create_custom_fields(custom_fields, update=True)


def setup_selling_dispatch_customizations():
	"""Create PAF pricing, packaging, and exact net dispatch fields on Sales Order & Delivery Note."""
	custom_fields = {
		"Sales Order": [
			{
				"fieldname": "custom_paf_packaging_section",
				"label": "PAF Packaging & Pricing",
				"fieldtype": "Section Break",
				"insert_after": "order_type",
			},
			{
				"fieldname": "custom_packaging_type",
				"label": "Packaging Type",
				"fieldtype": "Select",
				"options": "Bagged\nBulk",
				"default": "Bagged",
				"insert_after": "custom_paf_packaging_section",
			},
			{
				"fieldname": "custom_bag_size_option",
				"label": "Bag Size Option",
				"fieldtype": "Select",
				"options": "50\n60\n75\nCustom",
				"default": "60",
				"insert_after": "custom_packaging_type",
				"depends_on": "eval:doc.custom_packaging_type=='Bagged'",
			},
			{
				"fieldname": "custom_bag_size_kg",
				"label": "Bag Size (kg)",
				"fieldtype": "Float",
				"default": "60",
				"insert_after": "custom_bag_size_option",
				"depends_on": "eval:doc.custom_packaging_type=='Bagged'",
			},
		],
		"Sales Order Item": [
			{
				"fieldname": "custom_feed_price_sheet_ref",
				"label": "Feed Price Sheet Ref",
				"fieldtype": "Link",
				"options": "Weekly Feed Price Sheet",
				"insert_after": "rate",
				"read_only": 1,
			},
			{
				"fieldname": "custom_bag_count",
				"label": "Bag Count",
				"fieldtype": "Int",
				"insert_after": "qty",
				"read_only": 1,
			},
			{
				"fieldname": "custom_price_per_bag",
				"label": "Price per Bag",
				"fieldtype": "Currency",
				"insert_after": "custom_bag_count",
				"read_only": 1,
			},
		],
		"Delivery Note Item": [
			{
				"fieldname": "custom_bag_count",
				"label": "Dispatched Bag Count",
				"fieldtype": "Int",
				"insert_after": "qty",
			},
			{
				"fieldname": "custom_empty_bag_tare_kg",
				"label": "Packaging Bag Tare (kg/bag)",
				"fieldtype": "Float",
				"default": "0.12",
				"insert_after": "custom_bag_count",
			},
			{
				"fieldname": "custom_gross_dispatch_weight_kg",
				"label": "Gross Loaded Weight (kg)",
				"fieldtype": "Float",
				"insert_after": "custom_empty_bag_tare_kg",
			},
			{
				"fieldname": "custom_exact_net_billed_weight_kg",
				"label": "Exact Net Billed Weight (kg)",
				"fieldtype": "Float",
				"insert_after": "custom_gross_dispatch_weight_kg",
				"read_only": 1,
			},
		],
	}
	create_custom_fields(custom_fields, update=True)


def create_po_custom_fields():
	custom_fields = {
		"Purchase Order": [
			{
				"fieldname": "custom_paf_approval_section",
				"label": "PAF Approval & Governance",
				"fieldtype": "Section Break",
				"insert_after": "company",
				"collapsible": 0,
			},
			{
				"fieldname": "custom_admin_approval_status",
				"label": "Admin Approval Status",
				"fieldtype": "Select",
				"options": "Draft\nPending Approval\nApproved\nCompleted\nReturned\nCancelled",
				"default": "Draft",
				"insert_after": "custom_paf_approval_section",
				"read_only": 1,
				"in_list_view": 1,
				"in_standard_filter": 1,
				"allow_on_submit": 1,
				"no_copy": 1,
			},
			{
				"fieldname": "custom_approval_locked",
				"label": "Approval Locked",
				"fieldtype": "Check",
				"default": "0",
				"insert_after": "custom_admin_approval_status",
				"read_only": 1,
				"allow_on_submit": 1,
				"no_copy": 1,
			},
			{
				"fieldname": "custom_paf_approval_cb",
				"fieldtype": "Column Break",
				"insert_after": "custom_approval_locked",
			},
			{
				"fieldname": "custom_approved_by",
				"label": "Approved By",
				"fieldtype": "Link",
				"options": "User",
				"insert_after": "custom_paf_approval_cb",
				"read_only": 1,
				"allow_on_submit": 1,
				"no_copy": 1,
			},
			{
				"fieldname": "custom_approved_on",
				"label": "Approved On",
				"fieldtype": "Datetime",
				"insert_after": "custom_approved_by",
				"read_only": 1,
				"allow_on_submit": 1,
				"no_copy": 1,
			},
			{
				"fieldname": "custom_return_reason",
				"label": "Return / Cancellation Reason",
				"fieldtype": "Small Text",
				"insert_after": "custom_approved_on",
				"read_only": 1,
				"allow_on_submit": 1,
				"no_copy": 1,
			},
		],
		"Purchase Order Item": [
			{
				"fieldname": "custom_target_lot",
				"label": "Target Lot",
				"fieldtype": "Link",
				"options": "Feed Lot Master",
				"insert_after": "warehouse",
				"in_list_view": 1,
			},
		],
	}
	create_custom_fields(custom_fields, update=True)


def create_pr_custom_fields():
	existing_lot_cf = frappe.db.get_value("Custom Field", "Purchase Receipt-custom_target_lot", "fieldtype")
	if existing_lot_cf == "Data":
		frappe.delete_doc("Custom Field", "Purchase Receipt-custom_target_lot", force=1)

	custom_fields = {
		"Item": [
			{
				"fieldname": "custom_paf_item_section",
				"label": "PAF Feed & Shelf Life",
				"fieldtype": "Section Break",
				"insert_after": "shelf_life_in_days",
			},
			{
				"fieldname": "custom_default_shelf_life_days",
				"label": "Default Shelf Life (Days)",
				"fieldtype": "Int",
				"insert_after": "custom_paf_item_section",
			},
			{
				"fieldname": "custom_ingredient_classification",
				"label": "Ingredient Classification",
				"fieldtype": "Select",
				"options": "\nMacro Grain\nProtein Meal\nPremix\nMineral\nMedicine\nAdditive",
				"insert_after": "custom_default_shelf_life_days",
			},
		],
		"Purchase Receipt": [
			{
				"fieldname": "custom_weighbridge_section",
				"label": "Weighbridge & Gate Control",
				"fieldtype": "Section Break",
				"insert_after": "supplier_delivery_note",
			},
			{
				"fieldname": "custom_weighbridge_type",
				"label": "Weighbridge Type",
				"fieldtype": "Select",
				"options": "Factory\nAway",
				"default": "Factory",
				"insert_after": "custom_weighbridge_section",
			},
			{
				"fieldname": "custom_weighbridge_slip_no",
				"label": "Weighbridge Slip No",
				"fieldtype": "Data",
				"insert_after": "custom_weighbridge_type",
			},
			{
				"fieldname": "custom_gross_weight_kg",
				"label": "Gross Weight (kg)",
				"fieldtype": "Float",
				"insert_after": "custom_weighbridge_slip_no",
			},
			{
				"fieldname": "custom_tare_weight_kg",
				"label": "Tare Weight (kg)",
				"fieldtype": "Float",
				"insert_after": "custom_gross_weight_kg",
			},
			{
				"fieldname": "custom_net_weight_kg",
				"label": "Net Received Weight (kg)",
				"fieldtype": "Float",
				"insert_after": "custom_tare_weight_kg",
				"read_only": 1,
			},
			{
				"fieldname": "custom_weighbridge_cb",
				"fieldtype": "Column Break",
				"insert_after": "custom_net_weight_kg",
			},
			{
				"fieldname": "custom_away_weighbridge_slip_no",
				"label": "Away Weighbridge Slip No",
				"fieldtype": "Data",
				"insert_after": "custom_weighbridge_cb",
				"depends_on": "eval:doc.custom_weighbridge_type=='Away'",
			},
			{
				"fieldname": "custom_away_weighbridge_weight_kg",
				"label": "Away Weighbridge Weight (kg)",
				"fieldtype": "Float",
				"insert_after": "custom_away_weighbridge_slip_no",
				"depends_on": "eval:doc.custom_weighbridge_type=='Away'",
			},
			{
				"fieldname": "custom_bridge_variance_kg",
				"label": "Bridge Variance (kg)",
				"fieldtype": "Float",
				"insert_after": "custom_away_weighbridge_weight_kg",
				"read_only": 1,
				"depends_on": "eval:doc.custom_weighbridge_type=='Away'",
			},
			{
				"fieldname": "custom_supplier_challan_weight_kg",
				"label": "Supplier Challan Weight (kg)",
				"fieldtype": "Float",
				"insert_after": "custom_bridge_variance_kg",
			},
			{
				"fieldname": "custom_weighbridge_variance_kg",
				"label": "Weighbridge Variance (kg)",
				"fieldtype": "Float",
				"insert_after": "custom_supplier_challan_weight_kg",
				"read_only": 1,
			},
			{
				"fieldname": "custom_weighbridge_variance_pct",
				"label": "Weighbridge Variance (%)",
				"fieldtype": "Float",
				"precision": "2",
				"insert_after": "custom_weighbridge_variance_kg",
				"read_only": 1,
			},
			{
				"fieldname": "custom_lot_routing_section",
				"label": "Lot Routing & Rejection Governance",
				"fieldtype": "Section Break",
				"insert_after": "custom_weighbridge_variance_pct",
			},
			{
				"fieldname": "custom_target_lot",
				"label": "Target Lot",
				"fieldtype": "Link",
				"options": "Feed Lot Master",
				"insert_after": "custom_lot_routing_section",
			},
			{
				"fieldname": "custom_moisture_percentage",
				"label": "Moisture (%)",
				"fieldtype": "Percent",
				"insert_after": "custom_weighbridge_variance_pct",
			},
			{
				"fieldname": "custom_direct_to_consumption",
				"label": "Direct to Consumption",
				"fieldtype": "Check",
				"default": "0",
				"insert_after": "custom_target_lot",
			},
			{
				"fieldname": "custom_lot_routing_cb",
				"fieldtype": "Column Break",
				"insert_after": "custom_direct_to_consumption",
			},
			{
				"fieldname": "custom_variance_exceeded",
				"label": "Variance Exceeded",
				"fieldtype": "Check",
				"default": "0",
				"insert_after": "custom_lot_routing_cb",
				"read_only": 1,
				"no_copy": 1,
			},
			{
				"fieldname": "custom_variance_override_approved",
				"label": "Variance Override Approved",
				"fieldtype": "Check",
				"default": "0",
				"insert_after": "custom_variance_exceeded",
				"read_only": 1,
				"allow_on_submit": 1,
				"no_copy": 1,
			},
			{
				"fieldname": "custom_rejected_full_truck",
				"label": "Full Truck Rejected",
				"fieldtype": "Check",
				"default": "0",
				"insert_after": "custom_variance_override_approved",
				"read_only": 1,
				"allow_on_submit": 1,
				"no_copy": 1,
			},
			{
				"fieldname": "custom_return_reason",
				"label": "Rejection / Cancellation Reason",
				"fieldtype": "Small Text",
				"insert_after": "custom_rejected_full_truck",
				"read_only": 1,
				"allow_on_submit": 1,
				"no_copy": 1,
			},
		],
		"Purchase Receipt Item": [
			{
				"fieldname": "custom_bag_count",
				"label": "Inward Bag Count",
				"fieldtype": "Int",
				"insert_after": "qty",
			},
			{
				"fieldname": "custom_nominal_bag_weight_kg",
				"label": "Nominal Bag Weight (kg)",
				"fieldtype": "Float",
				"insert_after": "custom_bag_count",
			},
			{
				"fieldname": "custom_empty_bag_tare_kg",
				"label": "Empty Bag Tare (kg/bag)",
				"fieldtype": "Float",
				"default": "0.12",
				"insert_after": "custom_nominal_bag_weight_kg",
			},
			{
				"fieldname": "custom_gross_bagged_weight_kg",
				"label": "Gross Bagged Weight (kg)",
				"fieldtype": "Float",
				"insert_after": "custom_empty_bag_tare_kg",
			},
		],
	}
	create_custom_fields(custom_fields, update=True)


def create_po_property_setters():
	property_setters = [
		{
			"doctype": "Purchase Order",
			"fieldname": "naming_series",
			"property": "read_only",
			"value": "1",
			"property_type": "Check",
		},
		{
			"doctype": "Purchase Order",
			"fieldname": "naming_series",
			"property": "default",
			"value": "PUR-ORD-.YYYY.-",
			"property_type": "Text",
		},
		{
			"doctype": "Purchase Order Item",
			"fieldname": "warehouse",
			"property": "in_list_view",
			"value": "0",
			"property_type": "Check",
		},
		{
			"doctype": "Stock Entry Detail",
			"fieldname": "s_warehouse",
			"property": "in_list_view",
			"value": "0",
			"property_type": "Check",
		},
		{
			"doctype": "Stock Entry Detail",
			"fieldname": "t_warehouse",
			"property": "in_list_view",
			"value": "0",
			"property_type": "Check",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "from_warehouse",
			"property": "in_list_view",
			"value": "0",
			"property_type": "Check",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "from_warehouse",
			"property": "in_standard_filter",
			"value": "0",
			"property_type": "Check",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "to_warehouse",
			"property": "in_list_view",
			"value": "0",
			"property_type": "Check",
		},
		{
			"doctype": "Stock Entry",
			"fieldname": "to_warehouse",
			"property": "in_standard_filter",
			"value": "0",
			"property_type": "Check",
		},
	]

	for ps in property_setters:
		if frappe.db.exists(
			"Property Setter",
			{
				"doc_type": ps["doctype"],
				"field_name": ps["fieldname"],
				"property": ps["property"],
			},
		):
			name = frappe.db.get_value(
				"Property Setter",
				{
					"doc_type": ps["doctype"],
					"field_name": ps["fieldname"],
					"property": ps["property"],
				},
			)
			frappe.db.set_value("Property Setter", name, "value", ps["value"])
		else:
			frappe.make_property_setter(
				{
					"doctype": ps["doctype"],
					"fieldname": ps["fieldname"],
					"property": ps["property"],
					"value": ps["value"],
					"property_type": ps["property_type"],
				}
			)


def create_po_workflow():
	"""Ensure the PO Approval Workflow exists with Draft -> Pending Approval -> Approved -> Returned/Cancelled."""
	states = ["Draft", "Pending Approval", "Approved", "Returned", "Cancelled"]
	styles = {
		"Draft": "",
		"Pending Approval": "Warning",
		"Approved": "Success",
		"Returned": "Danger",
		"Cancelled": "Danger",
	}
	for state_name in states:
		if not frappe.db.exists("Workflow State", state_name):
			frappe.get_doc(
				{
					"doctype": "Workflow State",
					"workflow_state_name": state_name,
					"style": styles[state_name],
				}
			).insert(ignore_permissions=True)

	actions = ["Submit for Approval", "Approve", "Return", "Cancel"]
	for action_name in actions:
		if not frappe.db.exists("Workflow Action Master", action_name):
			frappe.get_doc(
				{
					"doctype": "Workflow Action Master",
					"workflow_action_name": action_name,
				}
			).insert(ignore_permissions=True)

	workflow_name = "PO Approval Workflow"
	if frappe.db.exists("Workflow", workflow_name):
		return

	workflow = frappe.get_doc(
		{
			"doctype": "Workflow",
			"workflow_name": workflow_name,
			"document_type": "Purchase Order",
			"is_active": 1,
			"send_email_alert": 0,
			"override_status": 0,
			"workflow_state_field": "workflow_state",
			"states": [
				{
					"state": "Draft",
					"doc_status": "0",
					"allow_edit": "Purchase User",
				},
				{
					"state": "Pending Approval",
					"doc_status": "0",
					"allow_edit": "Purchase Manager",
				},
				{
					"state": "Approved",
					"doc_status": "1",
					"allow_edit": "Purchase Manager",
				},
				{
					"state": "Returned",
					"doc_status": "1",
					"allow_edit": "Purchase Manager",
				},
				{
					"state": "Cancelled",
					"doc_status": "2",
					"allow_edit": "Purchase Manager",
				},
			],
			"transitions": [
				{
					"state": "Draft",
					"action": "Submit for Approval",
					"next_state": "Pending Approval",
					"allowed": "Purchase User",
					"allow_self_approval": 1,
				},
				{
					"state": "Draft",
					"action": "Submit for Approval",
					"next_state": "Pending Approval",
					"allowed": "Purchase Manager",
					"allow_self_approval": 1,
				},
				{
					"state": "Pending Approval",
					"action": "Approve",
					"next_state": "Approved",
					"allowed": "Purchase Manager",
					"allow_self_approval": 1,
				},
				{
					"state": "Pending Approval",
					"action": "Return",
					"next_state": "Draft",
					"allowed": "Purchase Manager",
					"allow_self_approval": 1,
				},
				{
					"state": "Approved",
					"action": "Cancel",
					"next_state": "Cancelled",
					"allowed": "Purchase Manager",
					"allow_self_approval": 1,
				},
			],
		}
	)
	workflow.insert(ignore_permissions=True)
