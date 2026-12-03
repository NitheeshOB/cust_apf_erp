from frappe.tests.utils import FrappeTestCase

from cust_paf_erp.api.dashboard import get_paf_dashboard_data


class TestDashboard(FrappeTestCase):
	def test_dashboard_data_structure(self):
		data = get_paf_dashboard_data()
		self.assertIn("po_summary", data)
		self.assertIn("Pending Approval", data["po_summary"])
		self.assertIn("Approved", data["po_summary"])
		self.assertIn("lots", data)
		self.assertIsInstance(data["lots"], list)
		self.assertIn("shortage_plans", data)
