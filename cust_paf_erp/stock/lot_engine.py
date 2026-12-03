import frappe
from frappe import _
from frappe.utils import add_days, date_diff, flt, getdate, now_datetime, nowdate

DEFAULT_SHELF_LIFE_DAYS = 90


class LotEngine:
	"""Manages silo/lot stock accumulation, capacity, status, and item-wise weighted expiry."""

	@staticmethod
	def apply_inward(lot_name, item_code, qty_kg, posting_date=None, moisture_pct=None):
		qty = flt(qty_kg)
		if qty <= 0:
			return

		lot = frappe.get_doc("Feed Lot Master", lot_name)
		if lot.fill_status == "Closed":
			frappe.throw(_("Lot {0} is Closed for cleanout. Inward movement is blocked.").format(lot_name))

		new_total = flt(lot.current_stock_kg) + qty
		if flt(lot.total_capacity_kg) > 0 and new_total > flt(lot.total_capacity_kg) + 0.001:
			frappe.throw(
				_("Lot {0} capacity ({1} kg) exceeded. Available space is {2} kg, incoming is {3} kg.").format(
					lot_name, flt(lot.total_capacity_kg), flt(lot.available_space_kg), qty
				)
			)

		post_date = getdate(posting_date or nowdate())
		if not lot.filling_start_date:
			lot.filling_start_date = post_date

		# Weighted average moisture across inward deliveries
		if moisture_pct is not None and flt(moisture_pct) > 0 and new_total > 0:
			old_stock = flt(lot.current_stock_kg)
			old_moisture = flt(lot.avg_moisture_percentage)
			lot.avg_moisture_percentage = flt(
				((old_stock * old_moisture) + (qty * flt(moisture_pct))) / new_total, 2
			)

		item_doc = frappe.get_cached_doc("Item", item_code)
		shelf_life = int(flt(item_doc.get("custom_default_shelf_life_days")) or DEFAULT_SHELF_LIFE_DAYS)
		inward_expiry = add_days(post_date, shelf_life)

		existing_row = next((r for r in lot.items_in_stock if r.item_code == item_code), None)
		if existing_row:
			old_qty = flt(existing_row.current_qty_kg)
			combined_qty = old_qty + qty
			old_expiry = getdate(existing_row.item_avg_expiry_date or inward_expiry)
			delta_days = date_diff(getdate(inward_expiry), old_expiry)
			weighted_shift = round((delta_days * qty) / combined_qty)
			existing_row.current_qty_kg = combined_qty
			if not existing_row.get("started_on"):
				existing_row.started_on = post_date
			existing_row.item_avg_expiry_date = add_days(old_expiry, weighted_shift)
		else:
			lot.append(
				"items_in_stock",
				{
					"item_code": item_code,
					"item_name": item_doc.item_name,
					"current_qty_kg": qty,
					"started_on": post_date,
					"default_shelf_life_days": shelf_life,
					"item_avg_expiry_date": inward_expiry,
				},
			)

		if flt(lot.total_capacity_kg) > 0 and new_total >= flt(lot.total_capacity_kg) - 0.001:
			lot.fill_status = "Filled"
			lot.filled_date = lot.filled_date or post_date
		elif lot.fill_status in ("Empty", "In-Consumption"):
			lot.fill_status = "Filling"

		lot.save(ignore_permissions=True)

	@staticmethod
	def apply_outward(lot_name, item_code, qty_kg):
		qty = flt(qty_kg)
		if qty <= 0:
			return

		lot = frappe.get_doc("Feed Lot Master", lot_name)
		target_row = next((r for r in lot.items_in_stock if r.item_code == item_code), None)
		if not target_row or flt(target_row.current_qty_kg) + 0.001 < qty:
			available = flt(target_row.current_qty_kg) if target_row else 0.0
			frappe.throw(
				_("Insufficient stock of {0} in Lot {1}. Available: {2} kg, Requested: {3} kg.").format(
					item_code, lot_name, available, qty
				)
			)

		remaining = flt(target_row.current_qty_kg) - qty
		if remaining <= 0.001:
			lot.remove(target_row)
		else:
			target_row.current_qty_kg = remaining

		new_total = sum(flt(r.current_qty_kg) for r in lot.items_in_stock)
		if new_total <= 0.001:
			lot.fill_status = "Empty"
			lot.filling_start_date = None
			lot.filled_date = None
		elif lot.fill_status == "Filled":
			lot.fill_status = "In-Consumption"

		lot.save(ignore_permissions=True)


def sync_inward_to_lot(doc, method=None):
	"""Update Feed Lot Master when a Purchase Receipt is submitted or cancelled."""
	if doc.get("custom_direct_to_consumption") or not doc.get("custom_target_lot"):
		return

	lot_name = doc.custom_target_lot
	is_cancel = method == "on_cancel" or doc.docstatus == 2
	moisture = doc.get("custom_moisture_percentage")

	for item in doc.items or []:
		qty = flt(item.stock_qty) or flt(item.qty)
		if qty <= 0:
			continue
		if is_cancel:
			LotEngine.apply_outward(lot_name, item.item_code, qty)
		else:
			LotEngine.apply_inward(lot_name, item.item_code, qty, doc.posting_date, moisture)


def before_validate_stock_entry_lots(doc, method=None):
	"""Auto-populate s_warehouse and t_warehouse from Source/Target Lot before ERPNext validates."""
	for row in doc.items or []:
		if row.get("custom_source_lot") and not row.get("s_warehouse"):
			wh = frappe.db.get_value("Feed Lot Master", row.custom_source_lot, "warehouse")
			if wh:
				row.s_warehouse = wh
		if row.get("custom_target_lot") and not row.get("t_warehouse"):
			wh = frappe.db.get_value("Feed Lot Master", row.custom_target_lot, "warehouse")
			if wh:
				row.t_warehouse = wh


def validate_stock_entry_lots(doc, method=None):
	"""Validate Stock Entry lot rules (Closed block, emergency audit fields)."""
	for row in doc.items or []:
		if row.get("custom_is_direct_consumption"):
			continue

		if row.get("custom_target_lot"):
			fill_status = frappe.db.get_value("Feed Lot Master", row.custom_target_lot, "fill_status")
			if fill_status == "Closed":
				frappe.throw(
					_("Row #{0}: Target Lot {1} is Closed for cleanout.").format(
						row.idx, row.custom_target_lot
					)
				)

		if row.get("custom_source_lot"):
			fill_status = frappe.db.get_value("Feed Lot Master", row.custom_source_lot, "fill_status")
			if fill_status == "Filling" and not row.get("custom_is_emergency_movement"):
				frappe.throw(
					_(
						"Row #{0}: Source Lot {1} is not yet marked as Filled. "
						"Confirm Emergency Movement before proceeding."
					).format(row.idx, row.custom_source_lot)
				)

		if row.get("custom_is_emergency_movement") and not row.get("custom_emergency_moved_by"):
			roles = [r for r in frappe.get_roles() if r not in ("All", "Guest")]
			row.custom_emergency_moved_by = frappe.session.user
			row.custom_emergency_moved_role = ", ".join(roles[:3])
			row.custom_emergency_moved_on = now_datetime()


def sync_stock_entry_to_lot(doc, method=None):
	"""Update Source and Target Feed Lot Master records on Stock Entry submit/cancel."""
	is_cancel = method == "on_cancel" or doc.docstatus == 2

	for row in doc.items or []:
		if row.get("custom_is_direct_consumption"):
			continue

		qty = flt(row.transfer_qty) or flt(row.qty)
		if qty <= 0:
			continue

		source_lot = row.get("custom_source_lot")
		target_lot = row.get("custom_target_lot")

		if not is_cancel:
			if source_lot:
				LotEngine.apply_outward(source_lot, row.item_code, qty)
			if target_lot:
				LotEngine.apply_inward(target_lot, row.item_code, qty, doc.posting_date)
		else:
			if target_lot:
				LotEngine.apply_outward(target_lot, row.item_code, qty)
			if source_lot:
				LotEngine.apply_inward(source_lot, row.item_code, qty, doc.posting_date)


@frappe.whitelist()
def check_lot_transfer_compatibility(lot_name, transfer_item_code, is_source=False):
	"""Evaluate lot contamination, item mismatch, and unfilled emergency movement warnings."""
	if not lot_name or not transfer_item_code:
		return {}

	lot = frappe.get_doc("Feed Lot Master", lot_name)
	item = frappe.get_cached_doc("Item", transfer_item_code)
	is_source_flag = frappe.utils.sbool(is_source)

	if is_source_flag:
		if lot.fill_status == "Filling":
			return {
				"action": "WARN_UNFILLED_EMERGENCY",
				"lot_name": lot.lot_name,
				"status": lot.fill_status,
			}
		return {}

	if lot.fill_status == "Closed":
		return {
			"action": "BLOCK_CLOSED_LOT",
			"lot_name": lot.lot_name,
		}

	if lot.fill_status == "Empty" or not lot.items_in_stock:
		return {}

	existing_items = [row.item_code for row in lot.items_in_stock]
	is_medicine = item.get("custom_ingredient_classification") == "Medicine"
	is_med_store = lot.storage_type == "Medicine Store"

	if is_medicine and not is_med_store:
		return {
			"action": "WARN_MEDICINE_IN_GRAIN",
			"existing_item_name": lot.items_in_stock[0].item_name,
			"transfer_item_name": item.item_name,
		}

	if not is_med_store and transfer_item_code not in existing_items:
		return {
			"action": "WARN_ITEM_MISMATCH",
			"existing_item_name": lot.items_in_stock[0].item_name,
			"transfer_item_name": item.item_name,
		}

	return {}
