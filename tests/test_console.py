import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from models import RuleError
from services import Station

MAIN = Path(__file__).resolve().parents[1] / "main.py"


class ConsoleTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "sample.db"

    def launch(self, lines):
        return subprocess.run(
            [sys.executable, "-X", "utf8", "-B", str(MAIN), "--db", str(self.path)],
            input="\n".join(lines) + "\n", encoding="utf-8", capture_output=True, timeout=12)

    def test_restart_after_payment(self):
        create = self.launch(["1", "1", "Картон", "4.50", "2", "К-01", "1", "13,25", "0,75",
                              "так", "3", "1", "3", "так", "0"])
        self.assertEqual(create.returncode, 0, create.stderr)
        view = self.launch(["3", "1", "5", "", "", "0"])
        self.assertEqual(view.returncode, 0, view.stderr)
        self.assertIn("Виплачено 56,25 грн", view.stdout)
        self.assertIn("Нетто 12,500 кг", view.stdout)
        self.assertIn("Залишок до виплати 0,00 грн", view.stdout)

    def test_bad_input_and_exit(self):
        response = self.launch(["?", "3", "0", "1", "1", "/", "5", "", "", "0"])
        self.assertEqual(response.returncode, 0)
        self.assertEqual(response.stdout.count("Увага!"), 3)
        self.assertIn("Квитанцій 0", response.stdout)

    def test_corrupted_file_message(self):
        self.path.write_bytes(b"invalid file" * 100)
        response = self.launch(["0"])
        self.assertEqual(response.returncode, 1)
        self.assertIn("Не вдалося відкрити базу", response.stdout)
        self.assertNotIn("Traceback", response.stderr)

    def test_two_connections_cannot_pay_twice(self):
        a = Station(str(self.path))
        self.addCleanup(a.close)
        b = Station(str(self.path))
        self.addCleanup(b.close)
        r = a.weigh("Т-02", a.catalog.save("ПЕТ", 800).id, 1000)
        a.accept(r.id)
        self.assertEqual(b.get(r.id).amount, 800)
        a.pay(r.id)
        with self.assertRaises(RuleError):
            b.pay(r.id)
        self.assertEqual(b.reports.by_material()[0].paid, 800)
