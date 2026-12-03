frappe.ui.form.on("Delivery Note Item", {
	custom_gross_dispatch_weight_kg(frm, cdt, cdn) {
		compute_dn_exact_net(cdt, cdn);
	},
	custom_bag_count(frm, cdt, cdn) {
		compute_dn_exact_net(cdt, cdn);
	},
	custom_empty_bag_tare_kg(frm, cdt, cdn) {
		compute_dn_exact_net(cdt, cdn);
	},
});

function compute_dn_exact_net(cdt, cdn) {
	const row = locals[cdt][cdn];
	const gross = flt(row.custom_gross_dispatch_weight_kg);
	const bags = flt(row.custom_bag_count);
	const tare = flt(row.custom_empty_bag_tare_kg) || 0.12;

	if (gross > 0 && bags > 0) {
		const total_tare = bags * tare;
		const exact_net = Math.max(0, gross - total_tare);
		frappe.model.set_value(cdt, cdn, "qty", exact_net);
		frappe.model.set_value(cdt, cdn, "custom_exact_net_billed_weight_kg", exact_net);
		frappe.show_alert({
			message: __("Billed Net Feed: {0} kg ({1} bags @ {2} kg tare ignored)", [
				exact_net.toFixed(2),
				bags,
				tare,
			]),
			indicator: "green",
		});
	}
}
