const HIDDEN_PO_LIST_ACTIONS = new Set([
	"Purchase Invoice",
	"Close",
	"Reopen",
	"Assign To",
	"Clear Assignment",
	"Apply Assignment Rule",
	"Add Tags",
]);

const erpnext_po_list = frappe.listview_settings["Purchase Order"] || {};
const erpnext_po_onload = erpnext_po_list.onload;

frappe.listview_settings["Purchase Order"] = Object.assign({}, erpnext_po_list, {
	onload(listview) {
		if (erpnext_po_onload) {
			erpnext_po_onload(listview);
		}
		setTimeout(() => hide_po_list_actions(listview), 50);
	},

	refresh(listview) {
		setTimeout(() => hide_po_list_actions(listview), 50);
	},
});

function hide_po_list_actions(listview) {
	if (!listview.page || !listview.page.actions) {
		return;
	}
	listview.page.actions.find("li").each(function () {
		const label = $(this).text().trim();
		if (HIDDEN_PO_LIST_ACTIONS.has(label)) {
			$(this).hide();
		}
	});
}
