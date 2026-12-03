frappe.listview_settings["Feed Lot Master"] = {
	add_fields: ["fill_status", "storage_type", "current_stock_kg", "total_capacity_kg"],
	refresh(listview) {
		listview.page.set_primary_action(__("Add New Lot"), () => frappe.new_doc("Feed Lot Master"));
	},
	get_indicator(doc) {
		const map = {
			Empty: ["Empty", "gray", "fill_status,=,Empty"],
			Filling: ["Filling", "blue", "fill_status,=,Filling"],
			Filled: ["Filled", "green", "fill_status,=,Filled"],
			"In-Consumption": ["In-Consumption", "orange", "fill_status,=,In-Consumption"],
			Closed: ["Closed", "red", "fill_status,=,Closed"],
		};
		return map[doc.fill_status] || ["Empty", "gray", "fill_status,=,Empty"];
	},
};
