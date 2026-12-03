frappe.ui.form.on("Sales Order", {
	refresh(frm) {
		const can_override =
			frappe.user.has_role("Sales Manager") || frappe.user.has_role("System Manager");
		const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
		if (grid) {
			grid.update_docfield_property("rate", "read_only", can_override ? 0 : 1);
		}
	},

	custom_bag_size_option(frm) {
		if (["50", "60", "75"].includes(frm.doc.custom_bag_size_option)) {
			frm.set_value("custom_bag_size_kg", flt(frm.doc.custom_bag_size_option));
		}
	},
});

frappe.ui.form.on("Sales Order Item", {
	item_code(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.item_code) {
			return;
		}
		frappe.call({
			method: "cust_paf_erp.selling.sales_hooks.get_active_price_sheet",
			args: {
				item_code: row.item_code,
				transaction_date: frm.doc.transaction_date,
			},
			callback(r) {
				if (r.message) {
					frappe.model.set_value(cdt, cdn, "custom_feed_price_sheet_ref", r.message.name);
					frappe.model.set_value(cdt, cdn, "rate", flt(r.message.selling_price_per_kg));
				}
			},
		});
	},
});
