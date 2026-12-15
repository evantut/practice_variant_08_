"""Українське консольне меню. Запуск із папки проєкту: python main.py."""
import argparse
from pathlib import Path
import shutil
import sqlite3

from models import Receipt, RuleError, State, money, units, weight
from reports import Summary
from services import Station

ROOT = Path(__file__).resolve().parent


def read(label: str, default: str = "") -> str:
    prompt = f"{label} [{default}]" if default else label
    answer = input(prompt + ": ").strip()
    if answer == "/":
        raise RuleError("Дію перервано.")
    return answer or default


def number(label: str, default: str = "") -> int:
    text = read(label, default)
    if not (text.isascii() and text.isdigit() and len(text) <= 18 and int(text) > 0):
        raise RuleError("Введіть додатний цілий номер, до 18 цифр.")
    return int(text)


def yes(label: str) -> bool:
    return read(label + " (так або Enter для відмови)").casefold() in {"так", "т"}


def list_materials(app: Station, query: str = "") -> bool:
    rows = app.catalog.find(query)
    if not rows:
        print("Видів не знайдено.")
        return False
    print(f"{'№':<6}{'Вид сировини':<40}  {'Тариф за кг':>16}")
    for m in rows:
        print(f"{m.id:<6}{m.name:<40}  {money(m.rate):>16}")
    return True


def catalog(app: Station) -> None:
    print("\nДОВІДНИК СИРОВИНИ")
    list_materials(app)
    print("1  Додати    2  Змінити    3  Видалити    4  Знайти    0  Назад")
    action = read("Дія")
    if action == "0":
        return
    if action == "4":
        list_materials(app, read("Частина назви"))
        return
    if action == "1":
        m = app.catalog.save(read("Назва"), units(read("Тариф, грн/кг"), 2))
    elif action == "2":
        old = app.catalog.get(number("Номер виду"))
        name = read("Назва", old.name)
        rate = units(read("Тариф, грн/кг", money(old.rate).split()[0]), 2)
        m = app.catalog.save(name, rate, old.id)
    elif action == "3":
        old = app.catalog.get(number("Номер виду"))
        if yes(f"Видалити «{old.name}»?"):
            app.catalog.remove(old.id)
            print("Вид видалено.")
        return
    else:
        raise RuleError("Оберіть дію з довідника.")
    print(f"Збережено вид №{m.id}. {m.name}, {money(m.rate)}/кг.")


def show(app: Station, r: Receipt) -> None:
    print(f"\nКВИТАНЦІЯ №{r.id}    {r.state.value}    {r.created}")
    print(f"Здавальник {r.supplier.code}    {r.material.name}    {money(r.material.rate)}/кг")
    print(f"Брутто {weight(r.gross)}    Тара {weight(r.tare)}    Нетто {weight(r.net)}")
    if r.state == State.PAID:
        payment = app.payment(r.id)
        print(f"Виплачено {money(payment.amount)}    {payment.paid_at}")
    elif r.state == State.VOID:
        print("Виплату скасовано. Квитанцію виключено з підсумків.")
    else:
        label = "Попередня сума" if r.state == State.DRAFT else "До виплати"
        print(f"{label} {money(r.amount)}")


def new_receipt(app: Station) -> None:
    if not list_materials(app):
        print("Спочатку додайте вид у довіднику (пункт 1).")
        return
    code = read("Код здавальника, наприклад К-01")
    kind = number("Номер виду")
    gross = units(read("Брутто, кг"), 3)
    tare = units(read("Тара, кг", "0"), 3)
    draft = app.weigh(code, kind, gross, tare)
    show(app, draft)
    if yes("Підтвердити приймання?"):
        show(app, app.accept(draft.id))
    else:
        print("Чернетку збережено. Щоб продовжити, відкрийте пункт 3.")


def manage(app: Station) -> None:
    key = number("Номер квитанції")
    r = app.get(key)
    show(app, r)
    if r.state in (State.VOID, State.PAID):
        return
    print("1  Виправити    2  Прийняти    3  Виплатити")
    print("4  Скасувати    5  Видалити чернетку    0  Назад")
    action = read("Дія")
    if action == "0":
        return
    if action == "1":
        r.require_draft()
        list_materials(app)
        kind = number("Номер виду", str(r.material.id))
        gross = units(read("Брутто, кг", weight(r.gross).split()[0]), 3)
        tare = units(read("Тара, кг", weight(r.tare).split()[0]), 3)
        show(app, app.revise(key, kind, gross, tare))
    elif action == "2":
        show(app, app.accept(key))
    elif action == "3":
        r.check_move(State.PAID)
        if yes(f"Зареєструвати видачу {money(r.amount)} за квитанцією №{key}?"):
            app.pay(key)
            show(app, app.get(key))
        else:
            print("Виплату не зареєстровано.")
    elif action == "4":
        if yes("Скасувати квитанцію без можливості відновлення?"):
            show(app, app.cancel(key))
    elif action == "5":
        r.require_draft()
        if yes("Видалити чернетку?"):
            app.discard(key)
            print("Чернетку видалено.")
    else:
        raise RuleError("Оберіть дію з меню квитанції.")


def period() -> tuple[str, str]:
    print("Період за датою створення. Enter пропускає межу.")
    return read("Від (РРРР-ММ-ДД)"), read("До (РРРР-ММ-ДД)")


def journal(app: Station) -> None:
    print("\nЖУРНАЛ    Enter залишає стандартні параметри.")
    query = read("Назва або код здавальника")
    states = {"0": None, "1": State.DRAFT, "2": State.ACCEPTED, "3": State.PAID, "4": State.VOID}
    status = read("0 усі, 1 чернетки, 2 прийняті, 3 оплачені, 4 скасовані", "0")
    order = read("За спаданням — 1 номер, 2 нетто, 3 сума", "1")
    sorts = {"1": "number", "2": "weight", "3": "amount"}
    if status not in states or order not in sorts:
        raise RuleError("Невідомий стан або порядок сортування.")
    start, end = period()
    rows = app.reports.journal(query, states[status], start, end, sorts[order])
    print(f"Знайдено квитанцій — {len(rows)}")
    for r in rows:
        print(f"№{r.id}  {r.created[:10]}  {r.state.value:<10}  {r.supplier.code}  {r.material.name}")
        print(f"    Нетто {weight(r.net)}    Сума за тарифом {money(r.amount)}")


def statistics(app: Station) -> None:
    rows = app.reports.by_material(*period())
    print("\nПІДСУМКИ    Прийняті й оплачені партії")
    for line in [*rows, Summary.total(rows)]:
        print(f"\n{line.label}    Квитанцій {line.count}    Нетто {weight(line.grams)}")
        print(f"Нараховано {money(line.due)}    Виплачено {money(line.paid)}")
        print(f"Залишок до виплати {money(line.balance)}")


def run(app: Station) -> None:
    actions = {"1": catalog, "2": new_receipt, "3": manage, "4": journal, "5": statistics}
    print("\nПУНКТ ПРИЙМАННЯ ВТОРСИРОВИНИ")
    print("Введіть /, щоб повернутися до меню. Завершені кроки зберігаються.")
    while True:
        print("\n1  Види й тарифи       2  Нове приймання       3  Квитанція")
        print("4  Журнал              5  Статистика           0  Вихід")
        try:
            key = read("Ваш вибір")
            if key == "0":
                return
            if key not in actions:
                raise RuleError("Оберіть пункт від 0 до 5.")
            actions[key](app)
        except RuleError as exc:
            print(f"Увага! {exc}")
        except sqlite3.Error as exc:
            print(f"Помилка SQLite. Перевірте доступ до бази. {exc}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Система обліку вторсировини")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--db", type=Path, help="Окремий файл SQLite")
    group.add_argument("--demo", action="store_true", help="Окрема база з навчальними даними")
    args = parser.parse_args()
    path = args.db or ROOT / "station.db"
    try:
        if args.demo:
            path = ROOT / "demo.db"
            if not path.exists():
                shutil.copyfile(ROOT / "data" / "example.db", path)
            print("Демонстраційний режим. Використано навчальні дані.")
        app = Station(str(path))
    except (sqlite3.Error, OSError) as exc:
        print(f"Не вдалося відкрити базу {path}. {exc}")
        return 1
    try:
        print(f"База даних — {path}")
        run(app)
    except (EOFError, KeyboardInterrupt):
        print()
    finally:
        app.close()
    print("Роботу завершено.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
