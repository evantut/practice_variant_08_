# Матеріали за планом 20 робочих днів

Це карта матеріалів за загальною інструкцією. Вона не є щоденником відвідування чи підтвердженням подання завдань. Для кожного дня слід звіряти додаткові вимоги конкретного завдання у Google Classroom.

| День | Завдання | Що відкрити або показати |
|---|---|---|
| 1 | Предметна область, структура і Git | [README](../README.md), [опис предметної області](requirements.md) |
| 2 | Вимоги та користувацькі історії | [F01–F12 і правила](requirements.md) |
| 3 | Варіанти використання | [Use Case](use-case.png), [сценарії UC1–UC5](scenarios.md) |
| 4 | Класи та зв’язки | [Class](class-diagram.png), [ER](er-diagram.png), [схема БД](database.md) |
| 5 | Каркас програми та меню | [main.py](../main.py), функції main і run |
| 6 | Моделі предметної області | [models.py](../models.py), Material, Supplier, Receipt, Payout |
| 7 | Збереження й перегляд | [database.py](../database.py), [storage.py](../storage.py), [приклад SQLite](../data/example.db) |
| 8 | Зміна і видалення | Catalog.save, Catalog.remove, Station.revise та Station.discard |
| 9 | Початок приймання | Station.weigh, Receipt.net і Receipt.amount |
| 10 | Підтвердження, виплата, скасування | [services.py](../services.py), [Sequence](sequence-diagram.png) |
| 11 | Стани | [State Machine](state-diagram.png), MOVES і Receipt.check_move |
| 12 | Валідація та помилки | units, clean_name, RuleError і обробка помилок бази в main.py |
| 13 | Пошук, сортування і фільтри | [reports.py](../reports.py), пункти 4 і 5 меню |
| 14 | Патерн проєктування | [Обґрунтування Facade](design-pattern.md) |
| 15 | Рефакторинг та інтеграція | Спільні функції calculate, search_key і writing, запуск із --demo |
| 16 | План і сценарії перевірки | [План](test-plan.md), [тест-кейси](test-cases.md) |
| 17 | Перевірка через меню | [Протокол](manual-test-results.md), [вивід консолі](console-log.txt) |
| 18 | Автоматизовані тести | [tests](../tests), [результати](unittest.txt) |
| 19 | Виправлення та звіт | [Дефект D01](defects.md), [звіт](report.md) і README |
| 20 | Демонстрація і захист | [Сценарій захисту](defense.md), запуск і повторне відкриття бази |
