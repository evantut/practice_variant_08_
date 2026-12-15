"""Операції з довідником, читання й запис квитанцій."""
import sqlite3

from models import Material, Payout, Receipt, RuleError, State, Supplier, clean_name, search_key


class Catalog:
    def __init__(self, db: sqlite3.Connection):
        self.db = db

    def find(self, text: str = "") -> list[Material]:
        rows = self.db.execute(
            "SELECT id, name, rate FROM materials WHERE instr(name_key, ?) ORDER BY name_key",
            (search_key(text),))
        return [Material(*row) for row in rows]

    def get(self, number: int) -> Material:
        row = self.db.execute("SELECT id, name, rate FROM materials WHERE id = ?", (number,)).fetchone()
        if row is None:
            raise RuleError("Такого виду сировини немає.")
        return Material(*row)

    def save(self, name: str, rate: int, number: int | None = None) -> Material:
        item = Material(number or 0, clean_name(name), rate)
        fields = (item.name, search_key(item.name), item.rate)
        try:
            if number is None:
                cursor = self.db.execute(
                    "INSERT INTO materials(name, name_key, rate) VALUES (?, ?, ?)", fields)
                return Material(cursor.lastrowid, item.name, rate)
            cursor = self.db.execute(
                "UPDATE materials SET name=?, name_key=?, rate=? WHERE id=?", (*fields, number))
            if not cursor.rowcount:
                raise RuleError("Такого виду сировини немає.")
            return item
        except sqlite3.IntegrityError as exc:
            raise RuleError("Вид із такою назвою вже існує.") from exc

    def remove(self, number: int) -> None:
        try:
            if not self.db.execute("DELETE FROM materials WHERE id=?", (number,)).rowcount:
                raise RuleError("Такого виду сировини немає.")
        except sqlite3.IntegrityError as exc:
            raise RuleError("Вид використовується у квитанціях. Видалення заборонено.") from exc


class Ledger:
    SELECT = """SELECT r.*, s.code FROM receipts r
                JOIN suppliers s ON s.id = r.supplier_id"""

    def __init__(self, db: sqlite3.Connection):
        self.db = db

    def supplier(self, raw_code: str) -> Supplier:
        code = Supplier.normalize(raw_code)
        row = self.db.execute("SELECT id FROM suppliers WHERE code=?", (code,)).fetchone()
        if row:
            return Supplier(row["id"], code)
        cursor = self.db.execute("INSERT INTO suppliers(code) VALUES (?)", (code,))
        return Supplier(cursor.lastrowid, code)

    @staticmethod
    def unpack(row: sqlite3.Row) -> Receipt:
        return Receipt(row["id"], Supplier(row["supplier_id"], row["code"]),
                       Material(row["material_id"], row["label"], row["rate"]),
                       row["gross"], row["tare"], row["created"], State[row["state"]])

    def get(self, number: int) -> Receipt:
        row = self.db.execute(self.SELECT + " WHERE r.id=?", (number,)).fetchone()
        if row is None:
            raise RuleError("Квитанцію не знайдено.")
        return self.unpack(row)

    def put(self, receipt: Receipt) -> Receipt:
        m = receipt.material
        fields = (m.id, m.name, m.rate, receipt.gross, receipt.tare)
        if receipt.id == 0:
            cursor = self.db.execute(
                """INSERT INTO receipts(material_id, label, rate, gross, tare, supplier_id, created, state)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'DRAFT')""",
                (*fields, receipt.supplier.id, receipt.created))
            return self.get(cursor.lastrowid)
        self.db.execute(
            "UPDATE receipts SET material_id=?, label=?, rate=?, gross=?, tare=? WHERE id=?",
            (*fields, receipt.id))
        return receipt

    def payment(self, number: int) -> Payout | None:
        row = self.db.execute(
            "SELECT receipt_id, amount, paid_at FROM payouts WHERE receipt_id=?", (number,)).fetchone()
        return Payout(*row) if row else None

    def record(self, payout: Payout) -> None:
        self.db.execute("INSERT INTO payouts(receipt_id, amount, paid_at) VALUES (?, ?, ?)",
                        (payout.receipt_id, payout.amount, payout.paid_at))

    def mark(self, number: int, state: State) -> None:
        self.db.execute("UPDATE receipts SET state=? WHERE id=?", (state.name, number))

    def delete(self, number: int) -> None:
        self.db.execute("DELETE FROM receipts WHERE id=?", (number,))
