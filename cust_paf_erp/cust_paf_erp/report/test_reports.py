from frappe.tests.utils import FrappeTestCase

from cust_paf_erp.cust_paf_erp.report.lot_capacity_dashboard.lot_capacity_dashboard import (
	execute as run_lot_capacity,
)
from cust_paf_erp.cust_paf_erp.report.lot_consumption_ledger.lot_consumption_ledger import (
	execute as run_lot_consumption,
)
from cust_paf_erp.cust_paf_erp.report.lot_variance_report.lot_variance_report import (
	execute as run_lot_variance,
)
from cust_paf_erp.cust_paf_erp.report.po_return_and_rejection_log.po_return_and_rejection_log import (
	execute as run_po_return_log,
)
from cust_paf_erp.cust_paf_erp.report.price_comparison_report.price_comparison_report import (
	execute as run_price_comparison,
)


class TestReports(FrappeTestCase):
	def test_all_script_reports_execute(self):
		for runner in (
			run_lot_capacity,
			run_lot_consumption,
			run_lot_variance,
			run_price_comparison,
			run_po_return_log,
		):
			cols, data = runner({})
			self.assertTrue(len(cols) > 0)
			self.assertIsInstance(data, list)
