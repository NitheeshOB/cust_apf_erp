frappe.ui.form.on("Feed Formula Master", {
	refresh(frm) {
		inject_formula_grid_styles();
		left_align_rate_column(frm);
		frm.trigger("update_total_rate");
	},

	update_total_rate(frm) {
		const total = (frm.doc.items || []).reduce((acc, row) => acc + flt(row.rate), 0);
		frm.set_value("total_rate", flt(total, 2));
		left_align_rate_column(frm);
	},
});

function left_align_rate_column(frm) {
	const $wrap = frm.fields_dict.items && frm.fields_dict.items.$wrapper;
	if ($wrap) {
		$wrap.find('[data-fieldname="rate"]').removeClass("text-right").css("text-align", "left");
	}
}

function inject_formula_grid_styles() {
	if (document.getElementById("paf-formula-grid-styles")) {
		return;
	}
	$("head").append(`
		<style id="paf-formula-grid-styles">
			[data-fieldname="items"] [data-fieldname="rate"],
			[data-fieldname="items"] [data-fieldname="rate"] .static-area,
			[data-fieldname="items"] [data-fieldname="rate"] .control-value,
			[data-fieldname="items"] [data-fieldname="rate"] input {
				text-align: left !important;
				justify-content: flex-start !important;
			}
		</style>
	`);
}

frappe.ui.form.on("Feed Formula Item", {
	item_code(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (!row.item_code) {
			return;
		}
		frappe.db.get_value("Item", row.item_code, "valuation_rate").then((r) => {
			if (r.message && flt(r.message.valuation_rate) > 0 && !flt(row.rate)) {
				frappe.model.set_value(cdt, cdn, "rate", flt(r.message.valuation_rate));
			}
			frm.trigger("update_total_rate");
		});
	},
	rate(frm) {
		frm.trigger("update_total_rate");
	},
	items_remove(frm) {
		frm.trigger("update_total_rate");
	},
});
