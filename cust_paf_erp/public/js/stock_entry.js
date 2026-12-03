frappe.ui.form.on("Stock Entry", {
	onload_post_render(frm) {
		hide_warehouse_columns_in_stock_entry(frm);
	},
	refresh(frm) {
		hide_warehouse_columns_in_stock_entry(frm);
	},
	stock_entry_type(frm) {
		hide_warehouse_columns_in_stock_entry(frm);
	},
});

function hide_warehouse_columns_in_stock_entry(frm) {
	setTimeout(() => {
		const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
		if (!grid) {
			return;
		}
		grid.update_docfield_property("s_warehouse", "in_list_view", 0);
		grid.update_docfield_property("t_warehouse", "in_list_view", 0);
		grid.set_column_disp(["s_warehouse", "t_warehouse"], false);
		grid.visible_columns = null;
		grid.setup_visible_columns();
		grid.reset_grid();
	}, 250);
}

frappe.ui.form.on("Stock Entry Detail", {
	custom_exact_net_dosed_kg(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (flt(row.custom_exact_net_dosed_kg) > 0) {
			frappe.model.set_value(cdt, cdn, "qty", flt(row.custom_exact_net_dosed_kg));
		}
	},

	item_code(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.item_code || row.custom_is_direct_consumption) {
			return;
		}
		if (row.custom_source_lot) {
			check_lot_compatibility(frm, cdt, cdn, row.custom_source_lot, row.item_code, true);
		}
		if (row.custom_target_lot) {
			check_lot_compatibility(frm, cdt, cdn, row.custom_target_lot, row.item_code, false);
		}
	},

	custom_source_lot(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.custom_source_lot || row.custom_is_direct_consumption) {
			return;
		}
		frappe.db.get_value("Feed Lot Master", row.custom_source_lot, "warehouse").then((r) => {
			if (r.message && r.message.warehouse) {
				frappe.model.set_value(cdt, cdn, "s_warehouse", r.message.warehouse);
			}
		});
		if (row.item_code) {
			check_lot_compatibility(frm, cdt, cdn, row.custom_source_lot, row.item_code, true);
		}
	},

	custom_target_lot(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.custom_target_lot || row.custom_is_direct_consumption) {
			return;
		}
		frappe.db.get_value("Feed Lot Master", row.custom_target_lot, "warehouse").then((r) => {
			if (r.message && r.message.warehouse) {
				frappe.model.set_value(cdt, cdn, "t_warehouse", r.message.warehouse);
			}
		});
		if (row.item_code) {
			check_lot_compatibility(frm, cdt, cdn, row.custom_target_lot, row.item_code, false);
		}
	},
});

function check_lot_compatibility(frm, cdt, cdn, lot_name, item_code, is_source) {
	frappe.call({
		method: "cust_paf_erp.stock.lot_engine.check_lot_transfer_compatibility",
		args: {
			lot_name,
			transfer_item_code: item_code,
			is_source,
		},
		callback(r) {
			const res = r.message || {};
			if (!res.action) {
				return;
			}

			if (res.action === "BLOCK_CLOSED_LOT") {
				frappe.model.set_value(cdt, cdn, "custom_target_lot", "");
				frappe.msgprint({
					title: __("Lot Closed for Cleanout"),
					message: __("Lot {0} is Closed for cleanout. Inward transfers are blocked.", [res.lot_name]),
					indicator: "red",
				});
				return;
			}

			if (res.action === "WARN_UNFILLED_EMERGENCY") {
				const dialog = new frappe.ui.Dialog({
					title: __("Lot Not Marked as Filled"),
					fields: [
						{
							fieldtype: "HTML",
							fieldname: "msg",
							options: `<p>${__(
								"Lot <b>{0}</b> is currently in <b>{1}</b> state and not yet marked as Filled.<br><br>Confirm emergency movement?",
								[res.lot_name, res.status]
							)}</p>`,
						},
					],
					primary_action_label: __("Confirm Movement"),
					secondary_action_label: __("Cancel Transfer"),
					primary_action() {
						frappe.model.set_value(cdt, cdn, "custom_is_emergency_movement", 1);
						frappe.show_alert({
							message: __("Emergency Movement Confirmed & Logged"),
							indicator: "orange",
						});
						dialog.hide();
					},
					secondary_action() {
						frappe.model.set_value(cdt, cdn, "custom_source_lot", "");
						frappe.model.set_value(cdt, cdn, "custom_is_emergency_movement", 0);
						dialog.hide();
					},
				});
				dialog.show();
				return;
			}

			if (res.action === "WARN_MEDICINE_IN_GRAIN") {
				const dialog = new frappe.ui.Dialog({
					title: __("Production Materials Present"),
					fields: [
						{
							fieldtype: "HTML",
							fieldname: "msg",
							options: `<p>${__(
								"Target lot currently holds production material (<b>{0}</b>). Moving medicine (<b>{1}</b>) risks cross-contamination.<br><br>Confirm & Override?",
								[res.existing_item_name, res.transfer_item_name]
							)}</p>`,
						},
					],
					primary_action_label: __("Confirm & Override"),
					secondary_action_label: __("Cancel Transfer"),
					primary_action() {
						frappe.model.set_value(cdt, cdn, "custom_override_logged", 1);
						frappe.show_alert({
							message: __("Supervisor Contamination Override Logged"),
							indicator: "orange",
						});
						dialog.hide();
					},
					secondary_action() {
						frappe.model.set_value(cdt, cdn, "custom_target_lot", "");
						dialog.hide();
					},
				});
				dialog.show();
				return;
			}

			if (res.action === "WARN_ITEM_MISMATCH") {
				frappe.confirm(
					__(
						"<b>Item Mismatch Warning</b><br><br>Target lot already holds <b>{0}</b>, while incoming item is <b>{1}</b>. Continue?",
						[res.existing_item_name, res.transfer_item_name]
					),
					() => {
						frappe.model.set_value(cdt, cdn, "custom_override_logged", 1);
					},
					() => {
						frappe.model.set_value(cdt, cdn, "custom_target_lot", "");
					}
				);
			}
		},
	});
}
