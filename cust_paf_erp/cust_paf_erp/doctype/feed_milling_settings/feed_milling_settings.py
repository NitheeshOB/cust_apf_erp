import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class FeedMillingSettings(Document):
	def validate(self):
		non_negative_fields = (
			"consumption_overhead_pct",
			"default_labour_charge_per_ton",
			"default_selling_margin_pct",
			"default_allowed_weighbridge_variance_pct",
			"default_allowed_milling_variance_pct",
			"default_empty_bag_tare_kg",
			"default_bag_size_kg",
		)
		for fieldname in non_negative_fields:
			if flt(self.get(fieldname)) < 0:
				frappe.throw(
					_("{0} cannot be negative.").format(self.meta.get_label(fieldname))
				)
