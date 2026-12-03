frappe.ui.form.on("Feed Production Plan", {
	setup(frm) {
		frm.set_query("formula", () => ({
			filters: { docstatus: 1 },
		}));
	},

	refresh(frm) {
		highlight_shortage_rows(frm);
		if (frm.is_new()) {
			return;
		}
		render_plan_banner(frm);
		add_plan_actions(frm);
	},
});

function render_plan_banner(frm) {
	if (frm.doc.stock_status === "Stock Shortage Detected") {
		frm.dashboard.set_headline_alert(
			__("Stock Shortage Detected across active Feed Lots — review shortage rows below."),
			"red"
		);
	} else if (frm.doc.stock_status === "Sufficient Stock") {
		frm.dashboard.set_headline_alert(__("Sufficient Stock verified across active Feed Lots."), "green");
	}
}

function add_plan_actions(frm) {
	if (frm.doc.docstatus !== 2) {
		frm.add_custom_button(__("Check Stock Availability"), () => {
			frm.call("check_stock_availability").then((r) => {
				const status = r.message;
				frappe.show_alert({
					message: __("Stock Status: {0}", [status]),
					indicator: status === "Sufficient Stock" ? "green" : "red",
				});
				frm.reload_doc();
			});
		});
	}

	if (frm.doc.docstatus === 1 && frm.doc.stock_status === "Sufficient Stock" && !frm.doc.work_orders_generated) {
		frm.add_custom_button(__("Generate Work Orders"), () => {
			frappe.confirm(
				__("Generate {0} Work Order(s) of 1,000 kg each?", [frm.doc.planned_tonnage]),
				() => {
					frm.call("generate_work_orders").then((r) => {
						const wos = r.message || [];
						frappe.msgprint({
							title: __("Work Orders Created"),
							message: __("Created {0} Work Order(s): {1}", [wos.length, wos.join(", ")]),
							indicator: "green",
						});
						frm.reload_doc();
					});
				}
			);
		}).addClass("btn-primary");
	}
}

function highlight_shortage_rows(frm) {
	const grid = frm.fields_dict.items && frm.fields_dict.items.grid;
	if (!grid) {
		return;
	}
	(grid.grid_rows || []).forEach((grid_row) => {
		const row = grid_row.doc;
		if (row && flt(row.shortage_qty_kg) > 0) {
			grid_row.row.css("background-color", "#fff1f0");
		} else if (row) {
			grid_row.row.css("background-color", "");
		}
	});
}
