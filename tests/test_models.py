import unittest
from dataclasses import replace

from models import Material, Receipt, RuleError, State, Supplier, money, units, weight
from reports import bounds


class ModelTests(unittest.TestCase):
    def setUp(self):
        self.row = Receipt(1, Supplier(1, "К-01"), Material(1, "Картон", 450),
                           13250, 750, "2026-01-01 09:00:00")

    def test_exact_input(self):
        self.assertEqual(units(" 13,25 ", 3), 13250)
        self.assertEqual(units("4.5", 2), 450)
        self.assertEqual(units("0", 3), 0)

    def test_formatting(self):
        self.assertEqual(weight(1005), "1,005 кг")
        self.assertEqual(money(5), "0,05 грн")

    def test_malformed_numbers(self):
        for text in ["1e6", ".5", "nan", "∞", "-5", "4,005", "", "2,3.4", "1" * 5000]:
            with self.subTest(text=text[:12]), self.assertRaises(RuleError):
                units(text, 2)

    def test_tare_and_amount(self):
        self.assertEqual((self.row.net, self.row.amount), (12500, 5625))

    def test_half_cent_up(self):
        m = Material(1, "Папір", 500)
        self.assertEqual(m.quote(1), 1)
        self.assertEqual(m.quote(3), 2)
        self.assertEqual(Material(2, "Скло", 499).quote(1), 0)

    def test_zero_result_rejected(self):
        with self.assertRaises(RuleError):
            replace(self.row, gross=1, tare=0)

    def test_limits(self):
        m = Material(3, "Алюміній", 10_000_000)
        self.assertEqual(replace(self.row, material=m, gross=10_000_000, tare=0).amount,
                         100_000_000_000)
        self.assertEqual(replace(self.row, material=m, gross=1, tare=0).amount, 10_000)

    def test_bad_rate(self):
        for rate in (0, -1, 10_000_001, 0.1, True):
            with self.subTest(rate=rate), self.assertRaises(RuleError):
                Material(1, "Картон", rate)

    def test_bad_weighing(self):
        for gross, tare in [(0, 0), (1, 1), (10, 11), (7, -1), (10000001, 0), (2.5, 0)]:
            with self.subTest(gross=gross, tare=tare), self.assertRaises(RuleError):
                replace(self.row, gross=gross, tare=tare)

    def test_supplier_codes(self):
        self.assertEqual(Supplier.normalize(" к-02 "), "К-02")
        for code in ("х", "а б", "---", "1" * 21):
            with self.subTest(code=code), self.assertRaises(RuleError):
                Supplier.normalize(code)

    def test_all_state_pairs(self):
        allowed = {("DRAFT", "ACCEPTED"), ("DRAFT", "VOID"),
                   ("ACCEPTED", "PAID"), ("ACCEPTED", "VOID")}
        for source in State:
            for dest in State:
                with self.subTest(source=source, dest=dest):
                    row = replace(self.row, state=source)
                    if (source.name, dest.name) in allowed:
                        row.check_move(dest)
                    else:
                        with self.assertRaises(RuleError):
                            row.check_move(dest)

    def test_date_validation(self):
        self.assertEqual(bounds("2024-02-29", "2024-02-29")[1], "2024-02-29 23:59:59")
        for pair in [("2026-02-29", ""), ("20260401", ""), ("2026-12-01", "2026-01-01")]:
            with self.assertRaises(RuleError):
                bounds(*pair)
