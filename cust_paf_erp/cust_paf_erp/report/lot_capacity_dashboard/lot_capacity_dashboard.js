frappe.query_reports["Lot Capacity Dashboard"] = {
	filters: [
		{
			fieldname: "fill_status",
			label: __("Fill Status"),
			fieldtype: "Select",
			options: "\nEmpty\nFilling\nFilled\nIn-Consumption\nClosed",
		},
		{
			fieldname: "storage_type",
			label: __("Storage Type"),
			fieldtype: "Select",
			options: "\nSilo\nFlat Bay\nLiquid Tank\nMedicine Store",
		},
	],
};
