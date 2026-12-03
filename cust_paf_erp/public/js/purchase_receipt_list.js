const erpnext_pr_list = frappe.listview_settings["Purchase Receipt"] || {};
const erpnext_pr_onload = erpnext_pr_list.onload;

frappe.listview_settings["Purchase Receipt"] = Object.assign({}, erpnext_pr_list, {
	onload(listview) {
		if (erpnext_pr_onload) {
			erpnext_pr_onload(listview);
		}
		listview.can_create = false;
	},

	refresh(listview) {
		listview.can_create = false;
		listview.page.clear_primary_action();
		listview.page.set_primary_action(__("Create from Approved PO"), () => {
			frappe.set_route("List", "Purchase Order", {
				custom_admin_approval_status: "Approved",
				docstatus: 1,
			});
		});
		listview.$result && listview.$result.find(".btn-new-doc").hide();
	},
});
