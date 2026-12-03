frappe.ui.form.on("Purchase Receipt Item", {
	purchase_order_item(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.purchase_order_item && !frm.doc.custom_target_lot) {
			frappe.db
				.get_value("Purchase Order Item", row.purchase_order_item, "custom_target_lot")
				.then((r) => {
					if (r.message && r.message.custom_target_lot) {
						frm.set_value("custom_target_lot", r.message.custom_target_lot);
					}
				});
		}
	},
	custom_gross_bagged_weight_kg(frm, cdt, cdn) {
		calculate_item_net_weight(frm, cdt, cdn);
	},
	custom_bag_count(frm, cdt, cdn) {
		calculate_item_net_weight(frm, cdt, cdn);
	},
	custom_empty_bag_tare_kg(frm, cdt, cdn) {
		calculate_item_net_weight(frm, cdt, cdn);
	},
});

frappe.ui.form.on("Purchase Receipt", {
	setup(frm) {
		frm.set_query("purchase_order", "items", () => ({
			filters: {
				docstatus: 1,
				custom_admin_approval_status: ["in", ["Approved", "Completed"]],
			},
		}));
	},

	refresh(frm) {
		render_pr_status_banner(frm);
		add_reject_inward_button(frm);
		if (frm.doc.docstatus === 0 && !frm.doc.is_return && frm.doc.status !== "Closed") {
			setTimeout(() => {
				frm.remove_custom_button(__("Purchase Order"), __("Get Items From"));
				frm.add_custom_button(
					__("Purchase Order"),
					() => {
						if (!frm.doc.supplier) {
							frappe.throw({
								title: __("Mandatory"),
								message: __("Please Select a Supplier"),
							});
						}
						erpnext.utils.map_current_doc({
							method: "erpnext.buying.doctype.purchase_order.purchase_order.make_purchase_receipt",
							source_doctype: "Purchase Order",
							target: frm,
							setters: {
								supplier: frm.doc.supplier,
								schedule_date: undefined,
							},
							get_query_filters: {
								docstatus: 1,
								custom_admin_approval_status: ["in", ["Approved", "Completed"]],
								status: ["not in", ["Closed", "On Hold"]],
								per_received: ["<", 99.99],
								company: frm.doc.company,
							},
						});
					},
					__("Get Items From")
				);
			}, 100);
		}
		if (frm.is_new() && !frm.doc.custom_target_lot && frm.doc.items && frm.doc.items[0] && frm.doc.items[0].purchase_order_item) {
			frappe.db
				.get_value("Purchase Order Item", frm.doc.items[0].purchase_order_item, "custom_target_lot")
				.then((r) => {
					if (r.message && r.message.custom_target_lot) {
						frm.set_value("custom_target_lot", r.message.custom_target_lot);
					}
				});
		}
	},

	custom_target_lot(frm) {
		if (!frm.doc.custom_target_lot) {
			return;
		}
		frappe.db.get_value("Feed Lot Master", frm.doc.custom_target_lot, "warehouse").then((r) => {
			if (r.message && r.message.warehouse) {
				frm.set_value("set_warehouse", r.message.warehouse);
				(frm.doc.items || []).forEach((row) => {
					frappe.model.set_value(row.doctype, row.name, "warehouse", r.message.warehouse);
				});
			}
		});
		if (!frm.doc.custom_direct_to_consumption) {
			check_pr_lot_item_mismatch(frm);
		}
	},

	custom_gross_weight_kg(frm) {
		frm.trigger("calculate_weighbridge_and_variance");
	},
	custom_tare_weight_kg(frm) {
		frm.trigger("calculate_weighbridge_and_variance");
	},
	custom_away_weighbridge_weight_kg(frm) {
		frm.trigger("calculate_weighbridge_and_variance");
	},
	custom_supplier_challan_weight_kg(frm) {
		frm.trigger("calculate_weighbridge_and_variance");
	},

	calculate_weighbridge_and_variance(frm) {
		const gross = flt(frm.doc.custom_gross_weight_kg);
		const tare = flt(frm.doc.custom_tare_weight_kg);
		const challan = flt(frm.doc.custom_supplier_challan_weight_kg);

		if (gross > 0 && tare > 0) {
			const net = gross - tare;
			frm.set_value("custom_net_weight_kg", net);

			if (frm.doc.custom_weighbridge_type === "Away" && flt(frm.doc.custom_away_weighbridge_weight_kg) > 0) {
				frm.set_value("custom_bridge_variance_kg", flt(frm.doc.custom_away_weighbridge_weight_kg) - net);
			}

			if (challan > 0) {
				const variance_kg = challan - net;
				const variance_pct = flt((Math.abs(variance_kg) / challan) * 100, 2);
				frm.set_value("custom_weighbridge_variance_kg", variance_kg);
				frm.set_value("custom_weighbridge_variance_pct", variance_pct);
				check_weighbridge_variance_tolerance(frm, challan, net, variance_pct);
			}
		}
	},

	before_cancel(frm) {
		if (frm.doc.custom_return_reason) {
			return;
		}
		return prompt_pr_rejection_dialog(__("Cancel Purchase Receipt"), __("Confirm Cancel")).then((reason) => {
			return frappe.db.set_value("Purchase Receipt", frm.doc.name, "custom_return_reason", reason).then(() => {
				frm.doc.custom_return_reason = reason;
			});
		});
	},
});

function calculate_item_net_weight(frm, cdt, cdn) {
	const row = locals[cdt][cdn];
	const gross = flt(row.custom_gross_bagged_weight_kg);
	const bags = flt(row.custom_bag_count);
	const tare = flt(row.custom_empty_bag_tare_kg) || 0.12;

	if (gross > 0 && bags > 0) {
		const total_tare = bags * tare;
		const net_kg = gross - total_tare;
		frappe.model.set_value(cdt, cdn, "qty", Math.max(0, net_kg));
		frappe.show_alert({
			message: __("Deducted {0} kg bag tare ({1} bags @ {2} kg). Net Material: {3} kg", [
				total_tare.toFixed(2),
				bags,
				tare,
				net_kg.toFixed(2),
			]),
			indicator: "blue",
		});
	}
}

function check_weighbridge_variance_tolerance(frm, challan, net, variance_pct) {
	frappe.call({
		method: "cust_paf_erp.stock.weighbridge_hooks.get_weighbridge_defaults",
		callback(r) {
			const allowed_pct = flt(r.message && r.message.allowed_weighbridge_variance_pct) || 0.5;
			if (variance_pct <= allowed_pct) {
				frm.set_value("custom_variance_exceeded", 0);
				return;
			}

			frm.set_value("custom_variance_exceeded", 1);
			if (frm.doc.custom_variance_override_approved) {
				return;
			}

			frappe.confirm(
				__(
					"<b>Weighbridge Variance Exceeded!</b><br><br>" +
						"Supplier Challan Net: <b>{0} kg</b><br>" +
						"Actual Net Received: <b>{1} kg</b><br>" +
						"Variance: <b style='color:red;'>{2}%</b> (Allowed: <b>{3}%</b>)<br><br>" +
						"Confirm & Apply Penalty, or Cancel & Reject Inward?",
					[challan.toLocaleString(), net.toLocaleString(), variance_pct, allowed_pct]
				),
				() => {
					frm.set_value("custom_variance_override_approved", 1);
					frappe.show_alert({
						message: __("Variance Override Confirmed — Penalty Flagged"),
						indicator: "orange",
					});
				},
				() => {
					frm.set_value("custom_variance_override_approved", 0);
					if (!frm.is_new()) {
						trigger_full_truck_rejection(frm);
					}
				}
			);
		},
	});
}

function render_pr_status_banner(frm) {
	if (frm.is_new()) {
		return;
	}
	if (frm.doc.custom_rejected_full_truck) {
		const reason = frappe.utils.escape_html(frm.doc.custom_return_reason || __("Not specified"));
		frm.dashboard.set_headline_alert(__("Full Truck Rejected — Reason: {0}", [reason]), "red");
	} else if (frm.doc.custom_variance_exceeded && !frm.doc.custom_variance_override_approved) {
		frm.dashboard.set_headline_alert(
			__("Weighbridge Variance ({0}%) exceeds tolerance — Supervisor Override required before submit.", [
				frm.doc.custom_weighbridge_variance_pct,
			]),
			"orange"
		);
	}
}

function add_reject_inward_button(frm) {
	if (frm.is_new() || frm.doc.docstatus === 2 || frm.doc.custom_rejected_full_truck) {
		return;
	}
	frm.add_custom_button(
		__("Reject Inward"),
		() => trigger_full_truck_rejection(frm),
		__("Actions")
	).addClass("btn-danger");
}

function trigger_full_truck_rejection(frm) {
	prompt_pr_rejection_dialog(__("Reject Full Truckload"), __("Confirm Rejection")).then((reason) => {
		frappe.call({
			method: "cust_paf_erp.stock.weighbridge_hooks.reject_purchase_receipt_truck",
			args: { pr_name: frm.doc.name, reason },
			freeze: true,
			callback(r) {
				if (!r.exc) {
					frappe.show_alert({
						message: __("Full truckload rejected on {0}.", [frm.doc.name]),
						indicator: "red",
					});
					frm.reload_doc();
				}
			},
		});
	});
}

function prompt_pr_rejection_dialog(title, primary_label) {
	return new Promise((resolve, reject) => {
		let submitted = false;
		const dialog = new frappe.ui.Dialog({
			title,
			fields: [
				{
					label: __("Rejection / Cancellation Reason"),
					fieldname: "reason",
					fieldtype: "Small Text",
					reqd: 1,
					description: __("Specify quality/weight failure reason (whole truck rejected, no partial receipt)."),
				},
			],
			primary_action_label: primary_label,
			primary_action(values) {
				const reason = (values.reason || "").trim();
				if (!reason) {
					frappe.msgprint(__("Please enter a reason."));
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

function check_pr_lot_item_mismatch(frm) {
	const first_item = (frm.doc.items || []).find((r) => r.item_code);
	if (!first_item) {
		return;
	}
	frappe.call({
		method: "cust_paf_erp.stock.lot_engine.check_lot_transfer_compatibility",
		args: {
			lot_name: frm.doc.custom_target_lot,
			transfer_item_code: first_item.item_code,
			is_source: 0,
		},
		callback(r) {
			const res = r.message || {};
			if (!res.action) {
				return;
			}
			if (res.action === "BLOCK_CLOSED_LOT") {
				frm.set_value("custom_target_lot", "");
				frappe.msgprint({
					title: __("Lot Closed for Cleanout"),
					message: __("Lot {0} is Closed for cleanout. Inward is blocked.", [res.lot_name]),
					indicator: "red",
				});
				return;
			}
			if (res.action === "WARN_ITEM_MISMATCH" || res.action === "WARN_MEDICINE_IN_GRAIN") {
				frappe.confirm(
					__(
						"<b>Lot Item Mismatch Warning</b><br><br>" +
							"Target Lot already contains <b>{0}</b>, while current inward item is <b>{1}</b>.<br><br>" +
							"Do you want to proceed with this Target Lot?",
						[res.existing_item_name, res.transfer_item_name]
					),
					() => {},
					() => {
						frm.set_value("custom_target_lot", "");
					}
				);
			}
		},
	});
}
