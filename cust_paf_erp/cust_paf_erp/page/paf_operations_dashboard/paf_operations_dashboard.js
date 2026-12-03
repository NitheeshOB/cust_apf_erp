frappe.pages["paf-operations-dashboard"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("PAF Operations Dashboard"),
		single_column: true,
	});

	page.set_primary_action(__("Refresh"), () => load_dashboard(page), "refresh");
	page.add_inner_button(__("New Purchase Order"), () => frappe.new_doc("Purchase Order"));
	page.add_inner_button(__("New Feed Lot"), () => frappe.new_doc("Feed Lot Master"));

	inject_dashboard_styles();
	page.$body = $('<div class="paf-dashboard-root"></div>').appendTo(page.main);
	page.lot_filter = "All";
	load_dashboard(page);
};

frappe.pages["paf-operations-dashboard"].on_page_show = function (wrapper) {
	if (wrapper.page) {
		load_dashboard(wrapper.page);
	}
};

function inject_dashboard_styles() {
	if (document.getElementById("paf-dashboard-styles")) {
		return;
	}
	$("head").append(`
		<style id="paf-dashboard-styles">
			.paf-dashboard-root {
				padding: 18px 24px 32px;
				max-width: 1400px;
			}
			.paf-section-header {
				display: flex;
				justify-content: space-between;
				align-items: center;
				margin-bottom: 12px;
				flex-wrap: wrap;
				gap: 8px;
			}
			.paf-section-title {
				font-size: 14px;
				font-weight: 600;
				color: var(--heading-color);
				margin: 0;
			}
			.paf-po-grid {
				display: grid;
				grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
				gap: 12px;
				margin-bottom: 24px;
			}
			.paf-kpi-card {
				background: var(--card-bg);
				border: 1px solid var(--border-color);
				border-top: 3px solid var(--accent-color, var(--primary));
				border-radius: var(--border-radius-md);
				padding: 14px 16px;
				cursor: pointer;
				transition: transform 0.12s ease, box-shadow 0.12s ease;
			}
			.paf-kpi-card:hover {
				transform: translateY(-2px);
				box-shadow: var(--shadow-sm);
			}
			.paf-kpi-label {
				font-size: 12px;
				font-weight: 500;
				color: var(--text-muted);
			}
			.paf-kpi-value {
				font-size: 26px;
				font-weight: 700;
				line-height: 1.2;
				margin: 6px 0 4px;
			}
			.paf-kpi-sub {
				font-size: 11px;
				color: var(--text-light);
			}
			.paf-filter-pills {
				display: flex;
				gap: 6px;
				flex-wrap: wrap;
			}
			.paf-pill-btn {
				border: 1px solid var(--border-color);
				background: var(--control-bg);
				color: var(--text-color);
				border-radius: 999px;
				padding: 3px 11px;
				font-size: 12px;
				cursor: pointer;
			}
			.paf-pill-btn.active {
				background: var(--primary);
				color: #fff;
				border-color: var(--primary);
			}
			.paf-lot-grid {
				display: grid;
				grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
				gap: 16px;
			}
			.paf-lot-card {
				background: var(--card-bg);
				border: 1px solid var(--border-color);
				border-radius: var(--border-radius-md);
				padding: 16px;
			}
			.paf-empty-state {
				background: var(--card-bg);
				border: 1px dashed var(--border-color);
				border-radius: var(--border-radius-md);
				padding: 36px 20px;
				text-align: center;
			}
		</style>
	`);
}

function load_dashboard(page) {
	frappe.call({
		method: "cust_paf_erp.api.dashboard.get_paf_dashboard_data",
		callback(r) {
			if (!r.message) {
				return;
			}
			page.dashboard_data = r.message;
			render_dashboard(page);
		},
	});
}

function render_dashboard(page) {
	const $root = page.$body;
	const data = page.dashboard_data || {};
	$root.empty();

	const po = data.po_summary || {};
	const all_lots = data.lots || [];
	const shortages = data.shortage_plans || [];

	// 1. Purchase Order Governance
	$root.append(`
		<div class="paf-section-header">
			<h5 class="paf-section-title">${__("Purchase Order Governance")}</h5>
		</div>
	`);
	const $poGrid = $('<div class="paf-po-grid"></div>').appendTo($root);

	const poCards = [
		{ label: __("Need Approval"), status: "Pending Approval", count: po["Pending Approval"] || 0, color: "#f59e0b" },
		{ label: __("Approved"), status: "Approved", count: po["Approved"] || 0, color: "#16a34a" },
		{ label: __("Draft"), status: "Draft", count: po["Draft"] || 0, color: "#64748b" },
		{ label: __("Completed"), status: "Completed", count: po["Completed"] || 0, color: "#2563eb" },
		{ label: __("Returned"), status: "Returned", count: po["Returned"] || 0, color: "#dc2626" },
		{ label: __("Cancelled"), status: "Cancelled", count: po["Cancelled"] || 0, color: "#991b1b" },
	];

	poCards.forEach((c) => {
		const $card = $(`
			<div class="paf-kpi-card" style="--accent-color:${c.color};">
				<div class="paf-kpi-label">${c.label}</div>
				<div class="paf-kpi-value" style="color:${c.color};">${c.count}</div>
				<div class="paf-kpi-sub">${__("View list")} →</div>
			</div>
		`);
		$card.on("click", () => {
			frappe.set_route("List", "Purchase Order", { custom_admin_approval_status: c.status });
		});
		$poGrid.append($card);
	});

	// 2. Production Shortage Alerts
	if (shortages.length > 0) {
		$root.append(`
			<div class="paf-section-header">
				<h5 class="paf-section-title text-danger">${__("Production Stock Shortages")}</h5>
			</div>
		`);
		const $alertList = $('<div class="mb-4"></div>').appendTo($root);
		shortages.forEach((p) => {
			$alertList.append(`
				<div class="alert alert-danger d-flex justify-content-between align-items-center mb-2">
					<span><b>${frappe.utils.escape_html(p.plan_title)}</b> (${p.planned_tonnage}T — ${frappe.utils.escape_html(p.formula)})</span>
					<a class="btn btn-xs btn-default" href="/desk/feed-production-plan/${encodeURIComponent(p.name)}">${__("View Plan")}</a>
				</div>
			`);
		});
	}

	// 3. Silos & Lots Section Header + Filter Pills
	const $lotHeader = $(`
		<div class="paf-section-header">
			<h5 class="paf-section-title">${__("Silos & Lots — Stock, Products & Remaining Capacity")}</h5>
			<div class="paf-filter-pills"></div>
		</div>
	`).appendTo($root);

	const statuses = ["All", "Filling", "Filled", "In-Consumption", "Empty", "Closed"];
	statuses.forEach((st) => {
		const $pill = $(
			`<button class="paf-pill-btn ${page.lot_filter === st ? "active" : ""}">${__(st)}</button>`
		);
		$pill.on("click", () => {
			page.lot_filter = st;
			render_dashboard(page);
		});
		$lotHeader.find(".paf-filter-pills").append($pill);
	});

	const lots =
		page.lot_filter === "All"
			? all_lots
			: all_lots.filter((l) => l.fill_status === page.lot_filter);

	if (all_lots.length === 0) {
		const $empty = $(`
			<div class="paf-empty-state">
				<div class="text-muted mb-2" style="font-size:14px; font-weight:500;">${__(
					"No Feed Lots Configured Yet"
				)}</div>
				<div class="text-muted small mb-3">${__(
					"Create silos, flat bays, or medicine stores in Feed Lot Master to track stock, products, and remaining capacity."
				)}</div>
				<button class="btn btn-primary btn-sm">${__("+ Create Feed Lot")}</button>
			</div>
		`);
		$empty.find("button").on("click", () => frappe.new_doc("Feed Lot Master"));
		$root.append($empty);
		return;
	}

	if (lots.length === 0) {
		$root.append(`<div class="text-muted small">${__("No lots match the selected filter.")}</div>`);
		return;
	}

	const $lotGrid = $('<div class="paf-lot-grid"></div>').appendTo($root);
	lots.forEach((lot) => {
		const badgeColor =
			lot.fill_status === "Filled"
				? "green"
				: lot.fill_status === "Filling"
				? "blue"
				: lot.fill_status === "Closed"
				? "red"
				: lot.fill_status === "In-Consumption"
				? "orange"
				: "gray";

		let itemsHtml = `<div class="text-muted small mt-3">${__("Empty — no items stored")}</div>`;
		if (lot.items && lot.items.length > 0) {
			const rows = lot.items
				.map((it) => {
					const remBadge =
						it.remaining_days === null
							? "-"
							: `<span class="indicator-pill ${
									it.remaining_days <= 7 ? "red" : it.remaining_days <= 15 ? "orange" : "green"
							  }">${it.remaining_days}d</span>`;
					return `
						<tr>
							<td>${frappe.utils.escape_html(it.item_name || it.item_code)}</td>
							<td class="text-right">${flt(it.current_qty_kg).toLocaleString()} kg</td>
							<td>${it.item_avg_expiry_date || "-"}</td>
							<td class="text-right">${remBadge}</td>
						</tr>
					`;
				})
				.join("");

			itemsHtml = `
				<table class="table table-bordered table-sm mt-3 mb-0" style="font-size:12px;">
					<thead>
						<tr>
							<th>${__("Product")}</th>
							<th class="text-right">${__("Qty")}</th>
							<th>${__("Avg Expiry")}</th>
							<th class="text-right">${__("Left")}</th>
						</tr>
					</thead>
					<tbody>${rows}</tbody>
				</table>
			`;
		}

		$lotGrid.append(`
			<div class="paf-lot-card">
				<div class="d-flex justify-content-between align-items-start">
					<div>
						<a href="/desk/feed-lot-master/${encodeURIComponent(lot.name)}" style="font-size:15px; font-weight:600;">
							${frappe.utils.escape_html(lot.lot_name)}
						</a>
						<div class="text-muted small">${frappe.utils.escape_html(lot.storage_type)} · ${frappe.utils.escape_html(lot.warehouse || "")}</div>
					</div>
					<span class="indicator-pill ${badgeColor}">${frappe.utils.escape_html(lot.fill_status)}</span>
				</div>

				<div class="mt-3">
					<div class="d-flex justify-content-between small mb-1">
						<span>${__("Filled")}: <b>${flt(lot.current_stock_kg).toLocaleString()} kg</b> (${lot.fill_pct}%)</span>
						<span>${__("Remaining")}: <b>${flt(lot.available_space_kg).toLocaleString()} kg</b> / ${flt(lot.total_capacity_kg).toLocaleString()} kg</span>
					</div>
					<div class="progress" style="height:8px;">
						<div class="progress-bar" role="progressbar" style="width:${Math.min(100, lot.fill_pct)}%;"></div>
					</div>
				</div>

				${itemsHtml}
			</div>
		`);
	});
}
