import unittest

from orderdesk import archive


class MonthlyReportTest(unittest.TestCase):
    def setUp(self):
        self.orders = archive.build()
        self.report = archive.monthly(self.orders)

    def test_twelve_months(self):
        self.assertEqual(list(range(1, 13)), list(self.report))

    def test_totals_add_up(self):
        self.assertEqual(sum(t for _, t in self.orders), sum(self.report.values()))

    def test_every_month_has_sales(self):
        self.assertTrue(all(v > 0 for v in self.report.values()))

    def test_build_is_deterministic(self):
        self.assertEqual(self.orders[:100], archive.build()[:100])

    def test_months_are_in_range(self):
        self.assertTrue(all(1 <= m <= 12 for m, _ in self.orders[:1000]))

    def test_totals_are_below_limit(self):
        self.assertTrue(all(0 <= t < 500 for _, t in self.orders[:1000]))

    def test_archive_size(self):
        self.assertEqual(2_000_000, len(self.orders))

    def test_report_is_sorted(self):
        self.assertEqual(sorted(self.report), list(self.report))

    def test_empty_archive(self):
        self.assertEqual({}, archive.monthly([]))

    def test_single_order(self):
        self.assertEqual({3: 10}, archive.monthly([(3, 10)]))

    def test_same_month_adds(self):
        self.assertEqual({3: 15}, archive.monthly([(3, 10), (3, 5)]))

    def test_different_seed_differs(self):
        self.assertNotEqual(self.orders[:10], archive.build(count=10, seed=8))


if __name__ == "__main__":
    unittest.main()
