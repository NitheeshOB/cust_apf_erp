frappe.query_reports["Lot Variance Report"] = {
	filters: [
		{
			fieldname: "tier",
			label: __("Variance Tier"),
			fieldtype: "Select",
			options: "\nTier 1: Procurement\nTier 2: Milling\nTier 3: Dispatch",
		},
		{fieldname: "from_date", label: __("From Date"), fieldtype: "Date"},
		{fieldname: "to_date", label: __("To Date"), fieldtype: "Date"},
		{fieldname: "supplier", label: __("Supplier"), fieldtype: "Link", options: "Supplier"},
	],
};
