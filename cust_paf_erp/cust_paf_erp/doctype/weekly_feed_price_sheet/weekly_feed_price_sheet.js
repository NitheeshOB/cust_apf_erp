frappe.ui.form.on("Weekly Feed Price Sheet", {
	refresh(frm) {
		if (!frm.is_new() && frm.doc.docstatus === 0) {
			frm.add_custom_button(__("Option B Rate Calculator"), () => {
				open_option_b_dialog(frm);
			});
		}
	},
});

function open_option_b_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Option B Cost Adjustment Calculator"),
		fields: [
			{
				label: __("Gross Pool Rate (per kg)"),
				fieldname: "gross_pool_rate",
				fieldtype: "Currency",
				default: flt(frm.doc.raw_material_cost_per_ton) / 1000.0,
				reqd: 1,
			},
			{
				label: __("Total Batch Qty (kg)"),
				fieldname: "total_batch_qty",
				fieldtype: "Float",
				default: 1000,
				reqd: 1,
			},
			{
				label: __("New Item Qty (kg)"),
				fieldname: "new_item_qty",
				fieldtype: "Float",
				reqd: 1,
			},
			{
				label: __("New Item Rate (per kg)"),
				fieldname: "new_item_rate",
				fieldtype: "Currency",
				reqd: 1,
			},
		],
		primary_action_label: __("Calculate Adjusted Rate"),
		primary_action(values) {
			frappe.call({
				method: "cust_paf_erp.cust_paf_erp.doctype.weekly_feed_price_sheet.weekly_feed_price_sheet.calculate_adjusted_cp_option_b",
				args: values,
				callback(r) {
					if (r.message) {
						frappe.msgprint({
							title: __("Adjusted Moving Average Rate"),
							message: __(
								"Net Value Pool: <b>{0}</b><br>Remaining Qty: <b>{1} kg</b><br>Adjusted Rate: <b>{2} / kg</b>",
								[
									r.message.net_value_pool,
									r.message.remaining_qty,
									r.message.adjusted_moving_average_rate,
								]
							),
							indicator: "green",
						});
						dialog.hide();
					}
				},
			});
		},
	});
	dialog.show();
}
