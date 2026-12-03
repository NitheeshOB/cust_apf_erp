frappe.query_reports["Lot Consumption Ledger"] = {
	filters: [
		{fieldname: "lot", label: __("Lot"), fieldtype: "Link", options: "Feed Lot Master"},
		{fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item"},
		{fieldname: "from_date", label: __("From Date"), fieldtype: "Date"},
		{fieldname: "to_date", label: __("To Date"), fieldtype: "Date"},
		{fieldname: "work_order", label: __("Work Order"), fieldtype: "Link", options: "Work Order"},
	],
};
