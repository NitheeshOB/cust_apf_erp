import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate


class FeedFormulaMaster(Document):
	def validate(self):
		self.validate_dates()
		self.compute_total_rate()

	def validate_dates(self):
		if self.valid_from and self.valid_to and getdate(self.valid_from) > getdate(self.valid_to):
			frappe.throw(_("From Date cannot be after To Date."))

	def compute_total_rate(self):
		total = 0.0
		for row in self.items or []:
			if flt(row.rate) < 0:
				frappe.throw(_("Row #{0}: Rate cannot be negative.").format(row.idx))
			total += flt(row.rate)
		self.total_rate = flt(total, 2)
