"""Предметна модель. Маса зберігається у грамах, гроші в копійках."""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import re
from unicodedata import normalize


class RuleError(ValueError):
    """Порушено правило обліку або формат введення."""


def units(text: str, places: int) -> int:
    """Розібрати десятковий запис без перетворення на float."""
    value = text.strip().replace(",", ".")
    if not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1," + str(places) + r"})?", value):
        raise RuleError(f"Введіть невід'ємне число, до {places} знаків після коми.")
    whole, _, fraction = value.partition(".")
    return int(whole + fraction.ljust(places, "0"))


def money(kop: int) -> str:
    return f"{kop // 100},{kop % 100:02d} грн"


def weight(grams: int) -> str:
    return f"{grams // 1000},{grams % 1000:03d} кг"


def now() -> str:
    return datetime.now().isoformat(sep=" ", timespec="seconds")


def search_key(text: str) -> str:
    """Узгодити складений і розкладений записи літер, регістр та пробіли."""
    return normalize("NFC", " ".join(text.split())).casefold()


def clean_name(name: str) -> str:
    result = normalize("NFC", " ".join(name.split()))
    if not (1 <= len(result) <= 40 and result.isprintable()):
        raise RuleError("Назва повинна містити від 1 до 40 видимих символів.")
    return result


@dataclass(frozen=True)
class Material:
    id: int
    name: str
    rate: int

    def __post_init__(self):
        if type(self.rate) is not int or not 1 <= self.rate <= 10_000_000:
            raise RuleError("Ціна за кг має бути від 0,01 до 100 000,00 грн.")

    def quote(self, grams: int) -> int:
        return calculate(grams, self.rate)


def calculate(grams: int, rate: int) -> int:
    """Спільна формула для квитанції та SQL. Пів копійки округлюємо вгору."""
    return (grams * rate + 500) // 1000


@dataclass(frozen=True)
class Supplier:
    id: int
    code: str

    @staticmethod
    def normalize(code: str) -> str:
        value = normalize("NFC", code.strip()).upper()
        if not (2 <= len(value) <= 20 and value.replace("-", "").isalnum()):
            raise RuleError("Код має містити 2–20 літер, цифр або дефісів і хоча б одну літеру чи цифру.")
        return value


class State(Enum):
    DRAFT = "Чернетка"
    ACCEPTED = "Прийнято"
    PAID = "Виплачено"
    VOID = "Скасовано"


MOVES = {
    State.DRAFT: {State.ACCEPTED, State.VOID},
    State.ACCEPTED: {State.PAID, State.VOID},
    State.PAID: set(),
    State.VOID: set(),
}


@dataclass(frozen=True)
class Receipt:
    id: int
    supplier: Supplier
    material: Material  # назва і тариф на момент оформлення
    gross: int
    tare: int
    created: str
    state: State = State.DRAFT

    def __post_init__(self):
        if type(self.gross) is not int or not 1 <= self.gross <= 10_000_000:
            raise RuleError("Брутто має бути від 0,001 до 10 000 кг.")
        if type(self.tare) is not int or not 0 <= self.tare < self.gross:
            raise RuleError("Тара має бути невід'ємною і меншою за брутто.")
        if self.amount == 0:
            raise RuleError("Після округлення сума менша за 1 копійку.")

    @property
    def net(self) -> int:
        return self.gross - self.tare

    @property
    def amount(self) -> int:
        return self.material.quote(self.net)

    def check_move(self, target: State) -> None:
        if target not in MOVES[self.state]:
            raise RuleError(f"Перехід «{self.state.value}» → «{target.value}» заборонено.")

    def require_draft(self) -> None:
        if self.state != State.DRAFT:
            raise RuleError("Змінити або видалити можна лише чернетку.")


@dataclass(frozen=True)
class Payout:
    receipt_id: int
    amount: int
    paid_at: str

    @classmethod
    def from_receipt(cls, receipt: Receipt) -> "Payout":
        return cls(receipt.id, receipt.amount, now())
