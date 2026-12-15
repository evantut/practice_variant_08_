"""Фасад прикладних операцій пункту приймання."""
from dataclasses import replace

from database import open_db, writing
from models import Payout, Receipt, State, now
from storage import Catalog, Ledger
from reports import Reports


class Station:
    def __init__(self, path: str):
        self.db = open_db(path)
        self.catalog = Catalog(self.db)
        self._ledger = Ledger(self.db)
        self.reports = Reports(self.db)

    def close(self) -> None:
        self.db.close()

    def get(self, number: int) -> Receipt:
        return self._ledger.get(number)

    def payment(self, number: int) -> Payout | None:
        return self._ledger.payment(number)

    def weigh(self, code: str, material_id: int, gross: int, tare: int = 0) -> Receipt:
        with writing(self.db):
            material = self.catalog.get(material_id)
            supplier = self._ledger.supplier(code)
            draft = Receipt(0, supplier, material, gross, tare, now())
            return self._ledger.put(draft)

    def revise(self, number: int, material_id: int, gross: int, tare: int) -> Receipt:
        with writing(self.db):
            draft = self.get(number)
            draft.require_draft()
            material = draft.material
            if material.id != material_id:
                material = self.catalog.get(material_id)
            return self._ledger.put(replace(draft, material=material, gross=gross, tare=tare))

    def discard(self, number: int) -> None:
        with writing(self.db):
            self.get(number).require_draft()
            self._ledger.delete(number)

    def _move(self, number: int, target: State) -> Receipt:
        with writing(self.db):
            receipt = self.get(number)
            receipt.check_move(target)
            self._ledger.mark(number, target)
            return replace(receipt, state=target)

    def accept(self, number: int) -> Receipt:
        return self._move(number, State.ACCEPTED)

    def cancel(self, number: int) -> Receipt:
        return self._move(number, State.VOID)

    def pay(self, number: int) -> Payout:
        """Видача коштів та новий стан фіксуються разом."""
        with writing(self.db):
            receipt = self.get(number)
            receipt.check_move(State.PAID)
            payout = Payout.from_receipt(receipt)
            self._ledger.record(payout)
            self._ledger.mark(number, State.PAID)
            return payout
