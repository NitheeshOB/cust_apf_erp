import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder.functions import Avg
from frappe.utils import add_days, flt, getdate, nowdate

WEEKDAYS = {
	"Monday": 0,
	"Tuesday": 1,
	"Wednesday": 2,
	"Thursday": 3,
	"Friday": 4,
	"Saturday": 5,
	"Sunday": 6,
}


class WeeklyFeedPriceSheet(Document):
	def validate(self):
		self.apply_settings_defaults()
		self.validate_window()
		self.compute_cost_and_selling_prices()

	def apply_settings_defaults(self):
		settings = _get_settings()
		if self.consumption_expenditure_pct is None:
			self.consumption_expenditure_pct = flt(settings.get("consumption_overhead_pct", 1.5))
		if self.labour_charge_per_ton is None:
			self.labour_charge_per_ton = flt(settings.get("default_labour_charge_per_ton", 0.0))
		if self.margin_percentage is None:
			self.margin_percentage = flt(settings.get("default_selling_margin_pct", 8.0))
		if not flt(self.bag_size_kg):
			self.bag_size_kg = flt(settings.get("default_bag_size_kg", 60.0)) or 60.0

		if not self.effective_from:
			start_day = settings.get("rate_effective_start_day", "Friday")
			self.effective_from = _next_or_current_weekday(nowdate(), start_day)
		if not self.effective_to:
			self.effective_to = add_days(self.effective_from, 6)

	def validate_window(self):
		if self.effective_from and self.effective_to and getdate(self.effective_from) > getdate(self.effective_to):
			frappe.throw(_("Effective From date cannot be after Effective To date."))

	def compute_cost_and_selling_prices(self):
		formula = frappe.get_doc("Feed Formula Master", self.formula_ref)
		if formula.docstatus != 1:
			frappe.throw(_("Feed Formula {0} must be Submitted.").format(self.formula_ref))

		if formula.get("finished_item"):
			self.finished_item = formula.finished_item
		rate_map = _get_moving_average_rates([r.item_code for r in formula.items])

		raw_cost = sum(
			(flt(r.get("qty_kg")) * flt(rate_map.get(r.item_code, 0.0)))
			if flt(r.get("qty_kg")) > 0
			else flt(r.get("rate"))
			for r in formula.items
		)
		self.raw_material_cost_per_ton = flt(raw_cost, 2)

		overhead_amt = raw_cost * (flt(self.consumption_expenditure_pct) / 100.0)
		self.consumption_expenditure_amt = flt(overhead_amt, 2)

		total_cost = raw_cost + overhead_amt + flt(self.labour_charge_per_ton)
		self.total_cost_price_per_ton = flt(total_cost, 2)

		selling_ton = total_cost * (1.0 + flt(self.margin_percentage) / 100.0)
		self.selling_price_per_ton = flt(selling_ton, 2)
		self.selling_price_per_kg = flt(selling_ton / 1000.0, 4)

		bag_size = flt(self.bag_size_kg) or 60.0
		self.selling_price_per_bag = flt((selling_ton / 1000.0) * bag_size, 2)

		legacy_rate = flt(self.legacy_software_rate_per_ton)
		if legacy_rate > 0:
			self.variance_vs_legacy_pct = flt(((selling_ton - legacy_rate) / legacy_rate) * 100.0, 2)
		else:
			self.variance_vs_legacy_pct = 0.0


@frappe.whitelist()
def calculate_adjusted_cp_option_b(gross_pool_rate, total_batch_qty, new_item_qty, new_item_rate):
	"""Option B cost adjustment when adding a fixed-price item into a formula pool."""
	gross_rate = flt(gross_pool_rate)
	total_qty = flt(total_batch_qty)
	item_qty = flt(new_item_qty)
	item_rate = flt(new_item_rate)

	gross_total_value = total_qty * gross_rate
	new_item_amount = item_qty * item_rate
	net_value_pool = gross_total_value - new_item_amount
	remaining_qty = total_qty - item_qty

	if remaining_qty <= 0:
		frappe.throw(_("Remaining quantity must be greater than zero to calculate adjusted moving average."))

	return {
		"gross_total_value": flt(gross_total_value, 2),
		"new_item_amount": flt(new_item_amount, 2),
		"net_value_pool": flt(net_value_pool, 2),
		"remaining_qty": flt(remaining_qty, 4),
		"adjusted_moving_average_rate": flt(net_value_pool / remaining_qty, 4),
	}


def auto_generate_weekly_price_sheet():
	"""Weekly scheduler: generate Draft Weekly Feed Price Sheets when enabled in Settings."""
	settings = _get_settings()
	if not settings.get("auto_generate_price_sheets"):
		return

	today_date = nowdate()
	formulas = frappe.get_all(
		"Feed Formula Master",
		filters={"docstatus": 1, "valid_from": ["<=", today_date], "valid_to": [">=", today_date]},
		fields=["name", "formula_name"],
	)
	for f in formulas:
		existing = frappe.db.exists(
			"Weekly Feed Price Sheet",
			{"formula_ref": f.name, "effective_from": [">=", today_date], "docstatus": ["<", 2]},
		)
		if existing:
			continue
		sheet = frappe.get_doc(
			{
				"doctype": "Weekly Feed Price Sheet",
				"sheet_title": f"{f.formula_name} - {today_date}",
				"formula_ref": f.name,
			}
		)
		sheet.insert(ignore_permissions=True)


def _get_moving_average_rates(item_codes):
	"""Fetch weighted/average valuation rates from Bin and fallback to Item.valuation_rate."""
	if not item_codes:
		return {}

	bin_tbl = frappe.qb.DocType("Bin")
	bin_rows = (
		frappe.qb.from_(bin_tbl)
		.select(bin_tbl.item_code, Avg(bin_tbl.valuation_rate).as_("avg_rate"))
		.where((bin_tbl.item_code.isin(item_codes)) & (bin_tbl.valuation_rate > 0))
		.groupby(bin_tbl.item_code)
	).run(as_dict=True)
	rate_map = {r["item_code"]: flt(r["avg_rate"]) for r in bin_rows}

	missing = [c for c in item_codes if not rate_map.get(c)]
	if missing:
		item_rows = frappe.get_all(
			"Item",
			filters={"name": ["in", missing]},
			fields=["name", "valuation_rate"],
		)
		for r in item_rows:
			rate_map[r["name"]] = flt(r["valuation_rate"])

	return rate_map


def _get_settings():
	if frappe.db.exists("DocType", "Feed Milling Settings"):
		return frappe.get_cached_doc("Feed Milling Settings").as_dict()
	return {}


def _next_or_current_weekday(ref_date, weekday_name):
	dt = getdate(ref_date)
	target = WEEKDAYS.get(weekday_name, 4)
	days_ahead = (target - dt.weekday()) % 7
	return add_days(dt, days_ahead)
