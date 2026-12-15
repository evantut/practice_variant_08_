import sqlite3
import unittest
from unittest.mock import patch

from models import RuleError, State
from reports import Summary
from services import Station


class StationTests(unittest.TestCase):
    def setUp(self):
        self.app = Station(":memory:")
        self.addCleanup(self.app.close)
        self.k = self.app.catalog.save("Картон", 450)
        self.g = self.app.catalog.save("Скло", 350)

    def draft(self):
        return self.app.weigh("К-01", self.k.id, 13250, 750)

    def totals(self):
        return Summary.total(self.app.reports.by_material())

    def test_catalog_crud(self):
        c = self.app.catalog
        m = c.save("  ПЕТ   пляшки ", 800)
        self.assertEqual(c.find("пЕт")[0].name, "ПЕТ пляшки")
        c.save("ПЕТ", 900, m.id)
        self.assertEqual(c.get(m.id).rate, 900)
        c.remove(m.id)
        with self.assertRaises(RuleError):
            c.get(m.id)

    def test_duplicate_and_invalid_names(self):
        for name in ("  кАРТон ", " ", "Х" * 41):
            with self.assertRaises(RuleError):
                self.app.catalog.save(name, 100)
        self.assertEqual(len(self.app.catalog.find()), 2)

    def test_unicode_search(self):
        m = self.app.catalog.save("Український папір", 625)
        r = self.app.weigh("К-01", m.id, 1000)
        query = "і\u0308нськ"
        self.assertEqual(self.app.catalog.find(query), [m])
        self.assertEqual(self.app.reports.journal(query), [r])

    def test_literal_search(self):
        m = self.app.catalog.save("Плівка 100%_А", 150)
        self.assertEqual(self.app.catalog.find("%_"), [m])
        self.assertEqual(self.app.reports.journal("' OR 1=1 --"), [])
        with self.assertRaises(RuleError):
            self.app.reports.journal(order="invalid")

    def test_same_supplier(self):
        a = self.draft()
        b = self.app.weigh("к-01", self.g.id, 3000)
        self.assertEqual(a.supplier.id, b.supplier.id)
        self.assertNotEqual(a.id, b.id)

    def test_failed_weighing_rolled_back(self):
        with self.assertRaises(RuleError):
            self.app.weigh("К-03", self.g.id, 500, 501)
        self.assertEqual(self.app.db.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0], 0)
        self.assertEqual(self.app.reports.journal(), [])

    def test_receipt_crud(self):
        a = self.draft()
        b = self.app.revise(a.id, self.g.id, 8000, 500)
        self.assertEqual(b.amount, 2625)
        self.assertEqual(self.app.get(a.id), b)
        self.app.discard(a.id)
        with self.assertRaises(RuleError):
            self.app.get(a.id)

    def test_old_rate_and_label_preserved(self):
        r = self.draft()
        self.app.catalog.save("Картон білий", 700, self.k.id)
        self.app.revise(r.id, self.k.id, 2000, 0)
        self.app.accept(r.id)
        self.assertEqual(self.app.get(r.id).material.name, "Картон")
        self.assertEqual(self.app.pay(r.id).amount, 900)
        self.assertEqual(self.draft().material.rate, 700)

    def test_referenced_material_is_protected(self):
        self.draft()
        with self.assertRaises(RuleError):
            self.app.catalog.remove(self.k.id)

    def test_missing_foreign_key(self):
        self.assertEqual(self.app.db.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.app.db.execute("INSERT INTO payouts VALUES (?, ?, ?)", (404, 10, "2026-03-01"))

    def test_unavailable_records(self):
        for action in (self.app.get, self.app.accept, self.app.pay, self.app.cancel):
            with self.assertRaises(RuleError):
                action(100)

    def test_pay_once(self):
        r = self.draft()
        with self.assertRaises(RuleError):
            self.app.pay(r.id)
        self.app.accept(r.id)
        first = self.app.pay(r.id)
        self.assertEqual(first.amount, 5625)
        self.assertEqual(self.app.payment(r.id), first)
        with self.assertRaises(RuleError):
            self.app.pay(r.id)
        self.assertEqual(self.totals().paid, 5625)

    def test_terminal_states(self):
        first = self.draft()
        self.app.cancel(first.id)
        second = self.draft()
        self.app.accept(second.id)
        self.app.pay(second.id)
        for r in (first, second):
            for action in (self.app.discard, self.app.cancel, self.app.accept, self.app.pay):
                with self.assertRaises(RuleError):
                    action(r.id)
            with self.assertRaises(RuleError):
                self.app.revise(r.id, self.g.id, 1000, 0)

    def test_atomic_payment_after_database_error(self):
        r = self.draft()
        self.app.accept(r.id)
        # Імітація збою другого запису після INSERT у payouts.
        self.app.db.execute("""
            CREATE TRIGGER reject_update BEFORE UPDATE OF state ON receipts
            BEGIN SELECT RAISE(ABORT, 'test failure'); END
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.app.pay(r.id)
        self.assertIsNone(self.app.payment(r.id))
        self.assertEqual(self.app.get(r.id).state, State.ACCEPTED)
        self.app.db.execute("DROP TRIGGER reject_update")
        self.assertEqual(self.app.pay(r.id).amount, 5625)

    def test_summary_exclusions(self):
        self.draft()
        self.app.cancel(self.draft().id)
        r = self.draft()
        self.app.accept(r.id)
        self.app.pay(r.id)
        g = self.app.weigh("К-01", self.g.id, 8000, 500)
        self.app.accept(g.id)
        total = self.totals()
        self.assertEqual((total.count, total.grams, total.due, total.paid, total.balance),
                         (2, 20000, 8250, 5625, 2625))
        self.app.cancel(g.id)
        self.assertEqual(self.totals().balance, 0)

    def test_journal_filters_and_sorting(self):
        big = self.draft()
        small = self.app.weigh("К-01", self.g.id, 500)
        self.app.accept(big.id)
        log = self.app.reports.journal
        self.assertEqual([r.id for r in log("к-01", order="amount")], [big.id, small.id])
        self.assertEqual(log("сКЛо", State.DRAFT), [small])
        self.assertEqual(log(order="weight")[0].id, big.id)
        self.assertEqual(log(state=State.PAID), [])

    def test_dates_are_inclusive(self):
        with patch("services.now", side_effect=["2026-02-01 00:00:00", "2026-02-01 23:59:59",
                                                "2026-02-02 00:00:00"]):
            for _ in range(3):
                self.app.accept(self.draft().id)
        start = end = "2026-02-01"
        self.assertEqual(len(self.app.reports.journal(start=start, end=end)), 2)
        self.assertEqual(self.app.reports.by_material(start, end)[0].due, 11250)
        self.assertEqual(self.app.reports.by_material("2026-02-03"), [])
