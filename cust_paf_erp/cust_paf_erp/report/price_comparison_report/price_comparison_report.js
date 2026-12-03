frappe.query_reports["Price Comparison Report"] = {
	filters: [
		{fieldname: "finished_item", label: __("Finished Feed"), fieldtype: "Link", options: "Item"},
		{fieldname: "from_date", label: __("From Date"), fieldtype: "Date"},
		{fieldname: "to_date", label: __("To Date"), fieldtype: "Date"},
	],
};
