frappe.ui.form.on("Feed Lot Master", {
	refresh(frm) {
		if (frm.is_new()) {
			return;
		}
		render_lot_status_banner(frm);
		add_lot_lifecycle_buttons(frm);
		render_lot_history(frm);
	},
});

function render_lot_status_banner(frm) {
	const status = frm.doc.fill_status;
	if (status === "Closed") {
		frm.dashboard.set_headline_alert(
			__("Closed for Cleanout — inward deliveries are blocked until re-opened."),
			"red"
		);
	} else if (status === "Filled") {
		frm.dashboard.set_headline_alert(
			__("Lot Marked Filled on {0}. Ready for controlled milling consumption.", [
				frappe.datetime.str_to_user(frm.doc.filled_date || frappe.datetime.get_today()),
			]),
			"green"
		);
	} else if (status === "Filling") {
		frm.dashboard.set_headline_alert(
			__("Lot is currently Filling ({0} kg / {1} kg). Partial receipts allowed.", [
				flt(frm.doc.current_stock_kg).toLocaleString(),
				flt(frm.doc.total_capacity_kg).toLocaleString(),
			]),
			"blue"
		);
	}
}

function add_lot_lifecycle_buttons(frm) {
	const status = frm.doc.fill_status;

	if (status !== "Closed") {
		frm.add_custom_button(__("Add Stock"), () => open_add_stock_dialog(frm));
	}

	if (flt(frm.doc.current_stock_kg) > 0) {
		frm.add_custom_button(__("Move Stock"), () => open_move_stock_dialog(frm));
	}

	if (status === "Filling") {
		const $btn = frm.add_custom_button(__("Mark as Filled"), () => {
			frappe.confirm(
				__("Mark Lot {0} as Filled and lock its filled date?", [frm.doc.lot_name]),
				() => {
					frm.call("mark_as_filled").then(() => {
						frappe.show_alert({ message: __("Lot marked as Filled"), indicator: "green" });
						frm.reload_doc();
					});
				}
			);
		});
		$btn.removeClass("btn-default btn-secondary").addClass("btn-primary");
	}

	if (status === "Filled") {
		frm.add_custom_button(__("Re-open for Filling"), () => {
			frappe.confirm(
				__("Re-open Lot {0} to accept more inward receipts?", [frm.doc.lot_name]),
				() => {
					frm.call("reopen_for_filling").then(() => {
						frappe.show_alert({ message: __("Lot re-opened for Filling"), indicator: "blue" });
						frm.reload_doc();
					});
				}
			);
		});
	}

	if (status !== "Closed" && flt(frm.doc.current_stock_kg) === 0) {
		frm.add_custom_button(
			__("Close for Cleanout"),
			() => {
				frappe.confirm(
					__("Close Lot {0} for cleaning/sanitization? Inward receipts will be blocked.", [
						frm.doc.lot_name,
					]),
					() => {
						frm.call("close_for_cleanout").then(() => {
							frappe.show_alert({ message: __("Lot closed for cleanout"), indicator: "orange" });
							frm.reload_doc();
						});
					}
				);
			},
			__("Actions")
		);
	}

	if (status === "Closed") {
		frm.add_custom_button(__("Re-open after Sanitization"), () => {
			frm.call("reopen_after_sanitization").then(() => {
				frappe.show_alert({ message: __("Lot re-opened as Empty"), indicator: "green" });
				frm.reload_doc();
			});
		}).addClass("btn-primary");
	}
}

function render_lot_history(frm) {
	const $wrap = frm.fields_dict.lot_history_html && frm.fields_dict.lot_history_html.$wrapper;
	if (!$wrap) {
		return;
	}
	frm.call("get_lot_stock_history").then((r) => {
		const rows = r.message || [];
		if (!rows.length) {
			$wrap.html(`<div class="text-muted small py-2">${__("No IN/OUT stock movements recorded for this lot yet.")}</div>`);
			return;
		}

		const body = rows
			.map((row) => {
				const is_in = row.direction === "IN";
				const badge = `<span class="indicator-pill ${is_in ? "green" : "red"}">${row.direction}</span>`;
				const qty_str = `${is_in ? "+" : "-"}${flt(row.qty_kg).toLocaleString()} kg`;
				const slug = frappe.router.slug(row.ref_doctype);
				return `
					<tr>
						<td>${frappe.datetime.str_to_user(row.posting_date)}</td>
						<td>${badge}</td>
						<td><a href="/desk/${slug}/${encodeURIComponent(row.ref_name)}">${frappe.utils.escape_html(row.ref_name)}</a></td>
						<td>${frappe.utils.escape_html(row.item_name || row.item_code)}</td>
						<td class="text-right"><b>${qty_str}</b></td>
						<td>${frappe.utils.escape_html(row.details || "")}</td>
					</tr>
				`;
			})
			.join("");

		$wrap.html(`
			<table class="table table-bordered table-sm mt-2" style="font-size:12px;">
				<thead>
					<tr>
						<th>${__("Date")}</th>
						<th>${__("In / Out")}</th>
						<th>${__("Document")}</th>
						<th>${__("Item")}</th>
						<th class="text-right">${__("Qty (kg)")}</th>
						<th>${__("Details")}</th>
					</tr>
				</thead>
				<tbody>${body}</tbody>
			</table>
		`);
	});
}

function open_add_stock_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Add Inward Stock to {0}", [frm.doc.lot_name]),
		fields: [
			{ label: __("Item"), fieldname: "item_code", fieldtype: "Link", options: "Item", reqd: 1 },
			{ label: __("Qty (kg)"), fieldname: "qty_kg", fieldtype: "Float", reqd: 1 },
			{
				label: __("Posting Date"),
				fieldname: "posting_date",
				fieldtype: "Date",
				default: frappe.datetime.get_today(),
				reqd: 1,
			},
			{ label: __("Moisture (%)"), fieldname: "moisture_pct", fieldtype: "Percent" },
		],
		primary_action_label: __("Add Stock"),
		primary_action(values) {
			frappe.call({
				method: "cust_paf_erp.stock.lot_engine.check_lot_transfer_compatibility",
				args: {
					lot_name: frm.doc.name,
					transfer_item_code: values.item_code,
					is_source: 0,
				},
				callback(r) {
					const res = r.message || {};
					const proceed = () => {
						frappe.call({
							method: "cust_paf_erp.cust_paf_erp.doctype.feed_lot_master.feed_lot_master.add_stock_to_lot",
							args: Object.assign({ lot_name: frm.doc.name }, values),
							freeze: true,
							callback(res_add) {
								if (!res_add.exc) {
									dialog.hide();
									frappe.show_alert({
										message: __("Stock added via {0}", [res_add.message]),
										indicator: "green",
									});
									frm.reload_doc();
								}
							},
						});
					};

					if (res.action === "WARN_ITEM_MISMATCH" || res.action === "WARN_MEDICINE_IN_GRAIN") {
						frappe.confirm(
							__(
								"<b>Lot Item Mismatch Warning</b><br><br>Lot already holds <b>{0}</b>, while incoming item is <b>{1}</b>. Add anyway?",
								[res.existing_item_name, res.transfer_item_name]
							),
							proceed
						);
					} else {
						proceed();
					}
				},
			});
		},
	});
	dialog.show();
}

function open_move_stock_dialog(frm) {
	const lot_items = (frm.doc.items_in_stock || []).map((r) => r.item_code);
	const dialog = new frappe.ui.Dialog({
		title: __("Move / Issue Stock from {0}", [frm.doc.lot_name]),
		fields: [
			{
				label: __("Action"),
				fieldname: "action",
				fieldtype: "Select",
				options: "Issue for Consumption\nTransfer to Another Lot",
				default: "Transfer to Another Lot",
				reqd: 1,
			},
			{
				label: __("Item"),
				fieldname: "item_code",
				fieldtype: "Link",
				options: "Item",
				default: lot_items[0] || "",
				get_query: () => ({ filters: { name: ["in", lot_items] } }),
				reqd: 1,
			},
			{ label: __("Qty (kg)"), fieldname: "qty_kg", fieldtype: "Float", reqd: 1 },
			{
				label: __("Target Lot"),
				fieldname: "target_lot",
				fieldtype: "Link",
				options: "Feed Lot Master",
				depends_on: "eval:doc.action=='Transfer to Another Lot'",
			},
			{
				label: __("Posting Date"),
				fieldname: "posting_date",
				fieldtype: "Date",
				default: frappe.datetime.get_today(),
				reqd: 1,
			},
		],
		primary_action_label: __("Submit Movement"),
		primary_action(values) {
			const execute_move = (is_emergency) => {
				frappe.call({
					method: "cust_paf_erp.cust_paf_erp.doctype.feed_lot_master.feed_lot_master.move_or_issue_lot_stock",
					args: Object.assign({ lot_name: frm.doc.name, is_emergency }, values),
					freeze: true,
					callback(res_move) {
						if (!res_move.exc) {
							dialog.hide();
							frappe.show_alert({
								message: __("Stock movement posted via {0}", [res_move.message]),
								indicator: "green",
							});
							frm.reload_doc();
						}
					},
				});
			};

			if (frm.doc.fill_status === "Filling") {
				const confirm_dlg = new frappe.ui.Dialog({
					title: __("Lot Not Marked as Filled"),
					fields: [
						{
							fieldtype: "HTML",
							fieldname: "msg",
							options: `<p>${__(
								"Lot <b>{0}</b> is still in <b>Filling</b> state. Confirm emergency movement?",
								[frm.doc.lot_name]
							)}</p>`,
						},
					],
					primary_action_label: __("Confirm Movement"),
					secondary_action_label: __("Cancel Transfer"),
					primary_action() {
						confirm_dlg.hide();
						execute_move(1);
					},
					secondary_action() {
						confirm_dlg.hide();
					},
				});
				confirm_dlg.show();
			} else {
				execute_move(0);
			}
		},
	});
	dialog.show();
}
