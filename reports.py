"""Журнал та зведення за датою створення квитанцій."""
from dataclasses import dataclass
from datetime import date
import sqlite3

from models import RuleError, State, Receipt, calculate, search_key
from storage import Ledger


def bounds(start: str, end: str) -> tuple[str, str]:
    for value in (start, end):
        if not value:
            continue
        try:
            if date.fromisoformat(value).isoformat() != value:
                raise ValueError
        except ValueError as exc:
            raise RuleError("Потрібна дійсна дата у форматі РРРР-ММ-ДД.") from exc
    if start and end and start > end:
        raise RuleError("Дата початку пізніша за дату завершення.")
    return (start or "0001-01-01") + " 00:00:00", (end or "9999-12-31") + " 23:59:59"


@dataclass(frozen=True)
class Summary:
    label: str
    count: int
    grams: int
    due: int
    paid: int

    @property
    def balance(self) -> int:
        return self.due - self.paid

    @classmethod
    def total(cls, rows: list["Summary"]) -> "Summary":
        return cls("Разом", sum(r.count for r in rows), sum(r.grams for r in rows),
                   sum(r.due for r in rows), sum(r.paid for r in rows))


class Reports:
    ORDERS = {"number": "r.id DESC", "weight": "(r.gross-r.tare) DESC",
              "amount": "quote(r.gross-r.tare, r.rate) DESC"}

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        db.create_function("quote", 2, calculate, deterministic=True)

    def journal(self, text: str = "", state: State | None = None, start: str = "",
                end: str = "", order: str = "number") -> list[Receipt]:
        if order not in self.ORDERS:
            raise RuleError("Оберіть сортування за номером, нетто або сумою.")
        query = search_key(text)
        code = state.name if state else None
        # До тексту SQL додається лише готовий фрагмент із закритого словника.
        sql = Ledger.SELECT + """
            WHERE r.created BETWEEN ? AND ? AND (? IS NULL OR r.state = ?)
              AND (instr(fold(r.label), ?) OR instr(fold(s.code), ?))
            ORDER BY """ + self.ORDERS[order] + ", r.id DESC"
        args = (*bounds(start, end), code, code, query, query)
        return [Ledger.unpack(row) for row in self.db.execute(sql, args)]

    def by_material(self, start: str = "", end: str = "") -> list[Summary]:
        rows = self.db.execute("""
            SELECT m.name, COUNT(*) AS quantity, SUM(r.gross-r.tare) AS grams,
                   SUM(quote(r.gross-r.tare, r.rate)) AS due, COALESCE(SUM(p.amount), 0)
            FROM receipts r
            JOIN materials m ON m.id = r.material_id
            LEFT JOIN payouts p ON p.receipt_id = r.id
            WHERE r.state IN ('ACCEPTED','PAID') AND r.created BETWEEN ? AND ?
            GROUP BY m.id, m.name ORDER BY grams DESC, m.name_key
        """, bounds(start, end))
        return [Summary(*row) for row in rows]
