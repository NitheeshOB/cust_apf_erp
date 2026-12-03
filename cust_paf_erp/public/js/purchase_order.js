const RETURN_REASONS = [
	"High Moisture (> 14%)",
	"Foreign Matter / Dust",
	"Mold / Aflatoxin",
	"Pest Infestation",
	"Weight / Quality Discrepancy",
	"Other",
];

frappe.ui.form.on("Purchase Order", {
	refresh(frm) {
		frm.set_df_property("naming_series", "read_only", 1);
		render_paf_status_banner(frm);
		add_supplier_return_button(frm);
		setTimeout(() => {
			frm.remove_custom_button(__("Purchase Invoice"), __("Create"));
			frm.remove_custom_button(__("Payment"), __("Create"));
			frm.remove_custom_button(__("Payment Request"), __("Create"));
			if (frm.doc.custom_admin_approval_status === "Returned") {
				frm.remove_custom_button(__("Purchase Receipt"), __("Create"));
			}
		}, 50);
	},

	before_workflow_action(frm) {
		const action = frm.selected_workflow_action;
		if (!["Return", "Cancel"].includes(action) || frm.doc.custom_return_reason) {
			return;
		}

		return prompt_reason_dialog({
			title: action === "Return" ? __("Return Purchase Order") : __("Cancel Purchase Order"),
			primary_label: action === "Return" ? __("Confirm Return") : __("Confirm Cancel"),
			include_category: action === "Return",
		}).then((reason) => {
			if (frm.doc.docstatus === 1) {
				return frappe.db.set_value("Purchase Order", frm.doc.name, "custom_return_reason", reason).then(() => {
					frm.doc.custom_return_reason = reason;
				});
			}
			frm.set_value("custom_return_reason", reason);
		});
	},

	before_cancel(frm) {
		if (frm.doc.custom_return_reason) {
			return;
		}

		return prompt_reason_dialog({
			title: __("Cancel Purchase Order"),
			primary_label: __("Confirm Cancel"),
			include_category: false,
		}).then((reason) => {
			return frappe.db.set_value("Purchase Order", frm.doc.name, "custom_return_reason", reason).then(() => {
				frm.doc.custom_return_reason = reason;
			});
		});
	},
});

frappe.ui.form.on("Purchase Order Item", {
	custom_target_lot(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.custom_target_lot) {
			return;
		}
		frappe.db.get_value("Feed Lot Master", row.custom_target_lot, "warehouse").then((r) => {
			if (r.message && r.message.warehouse) {
				frappe.model.set_value(cdt, cdn, "warehouse", r.message.warehouse);
			}
		});
	},
});

function render_paf_status_banner(frm) {
	const status = frm.doc.custom_admin_approval_status;
	if (!status || frm.is_new()) {
		return;
	}

	if (status === "Approved" && frm.doc.custom_approval_locked) {
		frm.dashboard.set_headline_alert(
			__("Approved & Locked — core Purchase Order fields cannot be modified."),
			"green"
		);
	} else if (status === "Returned") {
		const reason = frappe.utils.escape_html(frm.doc.custom_return_reason || __("Not specified"));
		frm.dashboard.set_headline_alert(
			__("Returned to Supplier — Reason: {0}", [reason]),
			"red"
		);
	} else if (status === "Cancelled" && frm.doc.custom_return_reason) {
		const reason = frappe.utils.escape_html(frm.doc.custom_return_reason);
		frm.dashboard.set_headline_alert(
			__("Cancelled — Reason: {0}", [reason]),
			"red"
		);
	}
}

function add_supplier_return_button(frm) {
	const can_return =
		frm.doc.docstatus === 1 &&
		frm.doc.custom_admin_approval_status === "Approved" &&
		(frappe.user.has_role("Purchase Manager") || frappe.user.has_role("System Manager"));

	if (!can_return) {
		return;
	}

	frm.add_custom_button(
		__("Record Supplier Return"),
		() => {
			prompt_reason_dialog({
				title: __("Consignment Rejection & Supplier Return"),
				primary_label: __("Confirm Return"),
				include_category: true,
			}).then((reason) => {
				frappe.call({
					method: "cust_paf_erp.buying.po_hooks.mark_po_as_returned",
					args: {
						po_name: frm.doc.name,
						reason: reason,
					},
					freeze: true,
					callback(r) {
						if (!r.exc) {
							frappe.show_alert({
								message: __("Purchase Order {0} marked as Returned.", [frm.doc.name]),
								indicator: "orange",
							});
							frm.reload_doc();
						}
					},
				});
			});
		},
		__("Actions")
	).addClass("btn-danger");
}

function prompt_reason_dialog({ title, primary_label, include_category }) {
	return new Promise((resolve, reject) => {
		let submitted = false;
		const fields = [];

		if (include_category) {
			fields.push({
				label: __("Reason Category"),
				fieldname: "reason_category",
				fieldtype: "Select",
				options: RETURN_REASONS.join("\n"),
				reqd: 1,
			});
		}

		fields.push({
			label: __("Details / Remarks"),
			fieldname: "reason_details",
			fieldtype: "Small Text",
			reqd: 1,
			description: __("Mandatory reason for audit & supplier return log."),
		});

		const dialog = new frappe.ui.Dialog({
			title,
			fields,
			primary_action_label: primary_label,
			primary_action(values) {
				const details = (values.reason_details || "").trim();
				const reason = include_category
					? `${values.reason_category}: ${details}`
					: details;

				if (!reason) {
					frappe.msgprint(__("Please enter a valid reason."));
					return;
				}
				submitted = true;
				dialog.hide();
				resolve(reason);
			},
		});

		dialog.onhide = () => {
			if (!submitted) {
				reject();
			}
		};

		dialog.show();
	});
}
