import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import date_diff, flt, nowdate


class FeedLotMaster(Document):
	def validate(self):
		if flt(self.total_capacity_kg) <= 0:
			frappe.throw(_("Total Capacity (kg) must be greater than zero."))

		self.current_stock_kg = sum(flt(row.current_qty_kg) for row in (self.items_in_stock or []))
		self.available_space_kg = flt(self.total_capacity_kg) - flt(self.current_stock_kg)
		self.refresh_remaining_days()

	def refresh_remaining_days(self):
		today_str = nowdate()
		for row in self.items_in_stock or []:
			if row.item_avg_expiry_date:
				row.remaining_days = date_diff(row.item_avg_expiry_date, today_str)

	@frappe.whitelist()
	def mark_as_filled(self):
		"""Manually mark a Filling lot as Filled and start shelf-life tracking."""
		if self.fill_status != "Filling":
			frappe.throw(_("Only a lot with Fill Status 'Filling' can be marked as Filled."))
		self.fill_status = "Filled"
		self.filled_date = nowdate()
		self.save()
		return self.fill_status

	@frappe.whitelist()
	def reopen_for_filling(self):
		"""Re-open a Filled lot to accept additional inward receipts."""
		if self.fill_status != "Filled":
			frappe.throw(_("Only a lot with Fill Status 'Filled' can be re-opened for filling."))
		self.fill_status = "Filling"
		self.filled_date = None
		self.save()
		return self.fill_status

	@frappe.whitelist()
	def close_for_cleanout(self):
		"""Close an empty lot for cleaning and sanitization."""
		if flt(self.current_stock_kg) > 0:
			frappe.throw(_("Cannot close Lot {0} for cleanout while stock ({1} kg) remains.").format(
				self.name, flt(self.current_stock_kg)
			))
		self.fill_status = "Closed"
		self.save()
		return self.fill_status

	@frappe.whitelist()
	def reopen_after_sanitization(self):
		"""Re-open a Closed lot back to Empty after sanitization."""
		if self.fill_status != "Closed":
			frappe.throw(_("Only a Closed lot can be re-opened after sanitization."))
		self.fill_status = "Empty"
		self.filling_start_date = None
		self.filled_date = None
		self.save()
		return self.fill_status

	@frappe.whitelist()
	def get_lot_stock_history(self):
		return get_lot_history(self.name)


@frappe.whitelist()
def add_stock_to_lot(lot_name, item_code, qty_kg, posting_date=None, moisture_pct=None):
	"""Create and submit a background Material Receipt Stock Entry into this lot."""
	qty = flt(qty_kg)
	if qty <= 0:
		frappe.throw(_("Qty (kg) must be greater than zero."))

	lot = frappe.get_doc("Feed Lot Master", lot_name)
	if lot.fill_status == "Closed":
		frappe.throw(_("Lot {0} is Closed for cleanout.").format(lot_name))

	company = frappe.db.get_value("Warehouse", lot.warehouse, "company")
	val_rate = flt(frappe.db.get_value("Item", item_code, "valuation_rate"))

	se = frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"company": company,
			"posting_date": posting_date or nowdate(),
			"items": [
				{
					"item_code": item_code,
					"qty": qty,
					"t_warehouse": lot.warehouse,
					"custom_target_lot": lot.name,
					"basic_rate": val_rate,
					"allow_zero_valuation_rate": 1 if val_rate <= 0 else 0,
				}
			],
		}
	)
	se.insert(ignore_permissions=True)
	se.submit()

	if moisture_pct is not None and flt(moisture_pct) > 0:
		lot.reload()
		total_stock = flt(lot.current_stock_kg)
		if total_stock > 0:
			old_stock = max(0.0, total_stock - qty)
			old_m = flt(lot.avg_moisture_percentage)
			lot.db_set(
				"avg_moisture_percentage",
				flt(((old_stock * old_m) + (qty * flt(moisture_pct))) / total_stock, 2),
				update_modified=False,
			)

	return se.name


@frappe.whitelist()
def move_or_issue_lot_stock(
	lot_name, action, item_code, qty_kg, target_lot=None, posting_date=None, is_emergency=0
):
	"""Create and submit a background Material Issue or Material Transfer Stock Entry from this lot."""
	qty = flt(qty_kg)
	if qty <= 0:
		frappe.throw(_("Qty (kg) must be greater than zero."))

	src_lot = frappe.get_doc("Feed Lot Master", lot_name)
	company = frappe.db.get_value("Warehouse", src_lot.warehouse, "company")
	is_transfer = action == "Transfer to Another Lot"

	if is_transfer and not target_lot:
		frappe.throw(_("Target Lot is required for transfer."))
	if is_transfer and target_lot == lot_name:
		frappe.throw(_("Target Lot must be different from Source Lot."))

	t_warehouse = frappe.db.get_value("Feed Lot Master", target_lot, "warehouse") if is_transfer else None
	val_rate = flt(frappe.db.get_value("Item", item_code, "valuation_rate"))

	row = {
		"item_code": item_code,
		"qty": qty,
		"s_warehouse": src_lot.warehouse,
		"custom_source_lot": src_lot.name,
		"custom_is_emergency_movement": frappe.utils.cint(is_emergency),
		"allow_zero_valuation_rate": 1 if val_rate <= 0 else 0,
	}
	if is_transfer:
		row["t_warehouse"] = t_warehouse
		row["custom_target_lot"] = target_lot

	se = frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Transfer" if is_transfer else "Material Issue",
			"company": company,
			"posting_date": posting_date or nowdate(),
			"items": [row],
		}
	)
	se.insert(ignore_permissions=True)
	se.submit()
	return se.name


@frappe.whitelist()
def get_lot_history(lot_name):
	"""Return chronological IN and OUT stock movements for a Feed Lot Master from Stock Ledger Entry."""
	if not lot_name:
		return []

	warehouse = frappe.db.get_value("Feed Lot Master", lot_name, "warehouse")
	if not warehouse:
		return []

	sle = frappe.qb.DocType("Stock Ledger Entry")
	sle_rows = (
		frappe.qb.from_(sle)
		.select(
			sle.posting_date,
			sle.posting_time,
			sle.voucher_type,
			sle.voucher_no,
			sle.item_code,
			sle.actual_qty,
		)
		.where((sle.warehouse == warehouse) & (sle.is_cancelled == 0))
		.orderby(sle.posting_date, order=frappe.qb.desc)
		.orderby(sle.posting_time, order=frappe.qb.desc)
	).run(as_dict=True)

	if not sle_rows:
		return []

	item_codes = list({r["item_code"] for r in sle_rows})
	item_names = dict(
		frappe.get_all("Item", filters={"name": ["in", item_codes]}, fields=["name", "item_name"], as_list=1)
	)

	pr_lots = {}
	pr_nos = [r["voucher_no"] for r in sle_rows if r["voucher_type"] == "Purchase Receipt"]
	if pr_nos:
		for d in frappe.get_all(
			"Purchase Receipt",
			filters={"name": ["in", pr_nos]},
			fields=["name", "custom_target_lot", "supplier"],
		):
			pr_lots[d.name] = d

	se_lots = {}
	se_nos = [r["voucher_no"] for r in sle_rows if r["voucher_type"] == "Stock Entry"]
	if se_nos:
		for d in frappe.get_all(
			"Stock Entry Detail",
			filters={"parent": ["in", se_nos]},
			fields=["parent", "item_code", "custom_source_lot", "custom_target_lot", "custom_is_emergency_movement"],
		):
			se_lots[(d.parent, d.item_code)] = d

	movements = []
	for r in sle_rows:
		qty = flt(r["actual_qty"], 2)
		if qty == 0:
			continue

		vtype = r["voucher_type"]
		vno = r["voucher_no"]
		details = vtype

		if vtype == "Purchase Receipt":
			pr_info = pr_lots.get(vno)
			if pr_info and pr_info.custom_target_lot and pr_info.custom_target_lot != lot_name:
				continue
			details = pr_info.supplier if pr_info and pr_info.supplier else "Purchase Inward"
		elif vtype == "Stock Entry":
			se_info = se_lots.get((vno, r["item_code"]))
			if se_info:
				if qty > 0 and se_info.custom_target_lot and se_info.custom_target_lot != lot_name:
					continue
				if qty < 0 and se_info.custom_source_lot and se_info.custom_source_lot != lot_name:
					continue
				se_type = frappe.db.get_value("Stock Entry", vno, "stock_entry_type") or "Stock Entry"
				tag = " (Emergency)" if se_info.custom_is_emergency_movement else ""
				details = f"{se_type}{tag}"

		movements.append(
			{
				"posting_date": str(r["posting_date"]),
				"posting_time": str(r["posting_time"] or ""),
				"direction": "IN" if qty > 0 else "OUT",
				"ref_doctype": vtype,
				"ref_name": vno,
				"item_code": r["item_code"],
				"item_name": item_names.get(r["item_code"], r["item_code"]),
				"qty_kg": abs(qty),
				"details": details,
			}
		)

	return movements

	@frappe.whitelist()
	def get_lot_stock_history(self):
		"""Return chronological IN and OUT stock movements for this lot."""
		history = []

		pr = frappe.qb.DocType("Purchase Receipt")
		pri = frappe.qb.DocType("Purchase Receipt Item")
		pr_rows = (
			frappe.qb.from_(pri)
			.inner_join(pr)
			.on(pr.name == pri.parent)
			.select(
				pr.posting_date,
				pr.name.as_("ref_name"),
				pr.supplier.as_("party"),
				pri.item_code,
				pri.item_name,
				pri.stock_qty.as_("qty_kg"),
			)
			.where(
				(pr.docstatus == 1)
				& (pr.custom_target_lot == self.name)
				& (pr.custom_direct_to_consumption == 0)
			)
		).run(as_dict=True)

		for r in pr_rows:
			history.append(
				{
					"posting_date": str(r["posting_date"]),
					"direction": "IN",
					"ref_doctype": "Purchase Receipt",
					"ref_name": r["ref_name"],
					"item_code": r["item_code"],
					"item_name": r["item_name"],
					"qty_kg": flt(r["qty_kg"], 2),
					"details": r["party"] or "Supplier Inward",
				}
			)

		se = frappe.qb.DocType("Stock Entry")
		sed = frappe.qb.DocType("Stock Entry Detail")
		se_rows = (
			frappe.qb.from_(sed)
			.inner_join(se)
			.on(se.name == sed.parent)
			.select(
				se.posting_date,
				se.name.as_("ref_name"),
				se.stock_entry_type,
				sed.item_code,
				sed.item_name,
				sed.transfer_qty.as_("qty_kg"),
				sed.custom_source_lot,
				sed.custom_target_lot,
				sed.custom_is_emergency_movement,
			)
			.where(
				(se.docstatus == 1)
				& (sed.custom_is_direct_consumption == 0)
				& ((sed.custom_source_lot == self.name) | (sed.custom_target_lot == self.name))
			)
		).run(as_dict=True)

		for r in se_rows:
			if r["custom_target_lot"] == self.name:
				history.append(
					{
						"posting_date": str(r["posting_date"]),
						"direction": "IN",
						"ref_doctype": "Stock Entry",
						"ref_name": r["ref_name"],
						"item_code": r["item_code"],
						"item_name": r["item_name"],
						"qty_kg": flt(r["qty_kg"], 2),
						"details": r["stock_entry_type"],
					}
				)
			if r["custom_source_lot"] == self.name:
				note = r["stock_entry_type"]
				if r["custom_is_emergency_movement"]:
					note = f"{note} (Emergency)"
				history.append(
					{
						"posting_date": str(r["posting_date"]),
						"direction": "OUT",
						"ref_doctype": "Stock Entry",
						"ref_name": r["ref_name"],
						"item_code": r["item_code"],
						"item_name": r["item_name"],
						"qty_kg": flt(r["qty_kg"], 2),
						"details": note,
					}
				)

		history.sort(key=lambda x: x["posting_date"], reverse=True)
		return history
