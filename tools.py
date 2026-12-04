import os
import calendar
from datetime import datetime, timedelta, date as Date

import matplotlib
matplotlib.use("Agg")  # рисовать в файл, без открытия окна (важно на Mac)
import matplotlib.pyplot as plt

import database
import security

# Папка для графиков (она в .gitignore)
CHARTS_DIR = os.getenv("CHARTS_DIR", "charts")
# Фирменные цвета категорий (те же, что на сайте)
CATEGORY_COLORS = {
    "food": "#0B1F44", "groceries": "#C9A227", "cafe": "#D9922B",
    "transport": "#2A9D8F", "education": "#4D5E86", "entertainment": "#8B1E2D",
    "clothes": "#7687B2", "health": "#5A8F7B", "communication": "#B08D57",
    "other": "#9A8F7A",
}
CHART_BG = "#F5EFE4"     # светлый беж, как карточки сайта
CHART_TEXT = "#0B1F44"   # Night Sky
# Фиксированный список категорий, чтобы графики были аккуратными
CATEGORIES = [
    "food", "groceries", "cafe", "transport", "education",
    "entertainment", "clothes", "health", "communication", "other",
]

# С какого процента лимита предупреждать
LIMIT_WARNING_PERCENT = 80


# ---------- Вспомогательные функции ----------

def _payday_in_month(year, month, payday):
    """День зарплаты в конкретном месяце (если в месяце нет 31-го, берём последний день)."""
    last_day = calendar.monthrange(year, month)[1]
    return Date(year, month, min(payday, last_day))


def pay_period(payday):
    """Начало текущего периода (последняя зарплата) и дата следующей зарплаты."""
    today = Date.today()
    this_month = _payday_in_month(today.year, today.month, payday)

    if today >= this_month:
        start = this_month
        y, m = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        next_payday = _payday_in_month(y, m, payday)
    else:
        next_payday = this_month
        y, m = (today.year - 1, 12) if today.month == 1 else (today.year, today.month - 1)
        start = _payday_in_month(y, m, payday)

    return start, next_payday


def _first_of_next_month(d):
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return Date(y, m, 1)


def current_period(user_id, budget):
    """Начало периода и дата следующих денег.
    1) если человек сам указал период — берём его;
    2) иначе старый план с днём зарплаты;
    3) иначе календарный месяц."""
    today = Date.today()
    period = database.get_period(user_id)
    if period:
        start = Date.fromisoformat(period["start_date"])
        if period["next_date"]:
            end = Date.fromisoformat(period["next_date"])
        else:
            end = _first_of_next_month(today)
        return start, end
    if budget:
        return pay_period(budget["payday"])
    return Date(today.year, today.month, 1), _first_of_next_month(today)

def normalize_card(card):
    """Единый вид названия карты: ' birbank ' → 'BIRBANK'."""
    return card.strip().upper()

CASH_NAMES = {"CASH", "НАЛИЧНЫЕ", "НАЛИЧКА", "NAĞD", "NAĞD PUL", "NAGD"}


def ensure_card(user_id, card):
    """Приводит название к единому виду, наличные → CASH, и добавляет карту в список."""
    if security.looks_like_card_number(card):
        raise ValueError("Never send card numbers. Use a card name like 'Birbank'.")
    card = normalize_card(card)
    if card in CASH_NAMES:
        card = "CASH"
    database.add_card(user_id, card, kind="cash" if card == "CASH" else "card")
    return card


def display_card(name):
    """Красивое название для показа: 'BIRBANK MOYA' → 'Birbank moya'."""
    return "Cash" if name == "CASH" else name.capitalize()

def check_limits(user_id, category, card=None):
    """После траты проверяет лимиты этого месяца. Возвращает предупреждения."""
    today = Date.today()
    start = today.replace(day=1).isoformat()
    warnings = []

    for lim in database.get_limits(user_id):
        if lim["scope"] == "category" and lim["target"] == category:
            spent = database.get_spent(user_id, start, today.isoformat(), category=category)
        elif lim["scope"] == "card" and card and lim["target"] == card:
            spent = database.get_spent(user_id, start, today.isoformat(), card=card)
        else:
            continue

        percent = round(spent / lim["amount"] * 100)
        if percent >= LIMIT_WARNING_PERCENT:
            warnings.append({
                "scope": lim["scope"], "target": lim["target"],
                "limit": lim["amount"], "spent": round(spent, 2), "percent": percent,
            })
    return warnings

def list_limits(user_id):
    """Все лимиты пользователя."""
    return {"limits": database.get_limits(user_id)}


def request_remove_limit(user_id, scope, target):
    """🔐 НЕ удаляет лимит! Только создаёт запрос, который должен подтвердить человек."""
    if scope == "card":
        target = normalize_card(target)

    existing = [l for l in database.get_limits(user_id)
                if l["scope"] == scope and l["target"] == target]
    if not existing:
        return {"error": "No such limit", "current_limits": database.get_limits(user_id)}

    return {
        "status": "confirmation_required",
        "message": "The limit is NOT removed yet. The user must press the Confirm button.",
        "confirmation": {
            "action": "remove_limit", "scope": scope,
            "target": target, "amount": existing[0]["amount"],
        },
    }
# ---------- «Qoruyur»: защита ----------

def check_scam(user_id, text):
    """Гибрид: правила в коде + объяснение модели. Правила задают минимальный риск."""
    result = security.analyze_scam(text)
    return {
        "rule_risk": result["rule_risk"],
        "red_flags": result["red_flags"],
        "risk_banner": security.RISK_BANNERS.get(result["rule_risk"]),
        "instructions": (
            "Explain the red flags simply, in the user's language. "
            "Your risk level must NOT be lower than rule_risk; you may raise it if you see other signs. "
            "Advise: do not click links, never share CVV/PIN/SMS codes, "
            "call the bank using the number on the back of the card."
        ),
    }
# ---------- «Sayır»: учёт ----------

def add_expense(user_id, amount, category, description=None, date=None,
                currency="AZN", card=None):
    """Сохраняет одну трату и проверяет лимиты."""
    if amount <= 0:
        return {"error": "Amount must be positive"}
    if category not in CATEGORIES:
        category = "other"

    # 🔐 Номера карт никогда не сохраняем
    if card:
        if security.looks_like_card_number(card):
            return {"error": "card_number_rejected",
                    "message": "Never send card numbers. Use a card name like 'Birbank'."}
        card = ensure_card(user_id, card)
    if description and security.looks_like_card_number(description):
        description = "[hidden]"

    expense_id = database.add_expense(
        user_id=user_id, amount=amount, category=category,
        description=description, date=date, currency=currency, card=card,
    )
    return {
        "status": "saved", "id": expense_id, "amount": amount,
        "category": category, "currency": currency, "card": card,
        "limit_warnings": check_limits(user_id, category, card),
    }

# ---------- Карты, доходы, переводы, период ----------

def add_card(user_id, name, kind="card"):
    """Добавляет карту или кошелёк (только название, без номера)."""
    if security.looks_like_card_number(name):
        return {"error": "card_number_rejected",
                "message": "Never send card numbers. Use a card name like 'Birbank'."}
    if kind not in ("card", "cash"):
        kind = "card"
    name = normalize_card(name)
    if name in CASH_NAMES:
        name, kind = "CASH", "cash"
    database.add_card(user_id, name, kind)
    return {"saved": True, "card": name, "kind": kind}


def add_income(user_id, amount, card=None, note=None, date=None):
    """Записывает пришедшие деньги: стипендия, зарплата, от родителей..."""
    if amount <= 0:
        return {"error": "Amount must be positive"}
    if card:
        card = ensure_card(user_id, card)
    income_id = database.add_income(user_id, amount, card=card, note=note, date=date)
    return {"saved": True, "income_id": income_id, "amount": amount, "card": card}


def add_transfer(user_id, amount, from_card, to_card="CASH"):
    """Перевод между своими картами или снятие наличных. Это не расход."""
    if amount <= 0:
        return {"error": "Amount must be positive"}
    from_card, to_card = ensure_card(user_id, from_card), ensure_card(user_id, to_card)
    if from_card == to_card:
        return {"error": "from_card and to_card must be different"}

    transfer_id = database.add_transfer(user_id, amount, from_card, to_card)
    return {"saved": True, "transfer_id": transfer_id, "amount": amount,
            "from_card": from_card, "to_card": to_card}


def set_period(user_id, start_date, next_date=None):
    """С какой даты считать бюджет и когда примерно придут следующие деньги."""
    try:
        start = Date.fromisoformat(start_date)
        nxt = Date.fromisoformat(next_date) if next_date else None
    except ValueError:
        return {"error": "Dates must be in YYYY-MM-DD format"}
    if nxt and nxt <= start:
        return {"error": "next_date must be after start_date"}
    database.set_period(user_id, start.isoformat(), nxt.isoformat() if nxt else None)
    return {"saved": True, "start_date": start.isoformat(),
            "next_date": nxt.isoformat() if nxt else None}

def get_summary(user_id, period="month", category=None):
    """Итоги трат по категориям за период."""
    today = datetime.now().date()
    if period == "today":
        start = today
    elif period == "week":
        start = today - timedelta(days=today.weekday())  # понедельник этой недели
    elif period == "month":
        start = today.replace(day=1)
    else:  # "all"
        start = Date(2000, 1, 1)

    rows = database.get_summary(
        user_id=user_id, start_date=start.isoformat(),
        end_date=today.isoformat(), category=category,
    )
    grand_total = round(sum(r["total"] for r in rows), 2)
    return {"period": period, "from": start.isoformat(), "to": today.isoformat(),
            "total": grand_total, "by_category": rows}


def make_chart(user_id, period="month"):
    """Рисует график-бублик трат по категориям в фирменных цветах Fintra."""
    summary = get_summary(user_id, period)
    rows = summary["by_category"]
    if not rows:
        return {"status": "empty", "message": "No expenses for this period"}

    labels = [r["category"] for r in rows]
    values = [r["total"] for r in rows]
    colors = [CATEGORY_COLORS.get(r["category"], CATEGORY_COLORS["other"]) for r in rows]

    os.makedirs(CHARTS_DIR, exist_ok=True)
    path = os.path.join(CHARTS_DIR, f"{user_id}_{period}.png")

    fig, ax = plt.subplots(figsize=(6, 6), facecolor=CHART_BG)
    wedges, texts, autotexts = ax.pie(
        values,
        labels=labels,
        colors=colors,
        autopct="%1.0f%%",
        startangle=90,
        counterclock=False,
        pctdistance=0.79,
        wedgeprops={"width": 0.42, "edgecolor": CHART_BG, "linewidth": 3},
        textprops={"color": CHART_TEXT, "fontsize": 11},
    )
    for t in autotexts:              # проценты на секторах
        t.set_color("white")
        t.set_fontweight("bold")

    # Сумма в центре бублика
    ax.text(0, 0, f"{summary['total']:.2f}\nAZN", ha="center", va="center",
            fontsize=20, fontweight="bold", color=CHART_TEXT)
    ax.set_title(f"Fintra · {period}", color=CHART_TEXT, fontsize=14, fontweight="bold")

    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor=CHART_BG)
    plt.close(fig)

    return {"status": "created", "chart_path": path, "total": summary["total"]}


# ---------- «Planlayır»: планирование ----------

def plan_budget(user_id, income, payday, savings_percent, obligations=None):
    """План: доход − обязательные платежи − накопления = деньги на жизнь."""
    obligations = obligations or []
    payday = int(payday)

    # Проверка входных данных
    if income <= 0:
        return {"error": "Income must be positive"}
    if not 1 <= payday <= 31:
        return {"error": "Payday must be a day of month between 1 and 31"}
    if not 0 <= savings_percent <= 90:
        return {"error": "Savings percent must be between 0 and 90"}

    obligations_total = round(sum(o["amount"] for o in obligations), 2)
    if obligations_total > income:
        return {"error": "Obligations are bigger than income",
                "income": income, "obligations_total": obligations_total}

    free = income - obligations_total
    savings = round(free * savings_percent / 100, 2)
    spendable = round(free - savings, 2)

    database.save_budget(user_id, income, payday, savings_percent, obligations)
    allowance = get_daily_allowance(user_id)

    return {
        "status": "saved", "income": income,
        "obligations_total": obligations_total, "savings": savings,
        "spendable_per_month": spendable,
        "daily_allowance": allowance.get("daily_allowance"),
        "days_until_payday": allowance.get("days_until_payday"),
        "next_step": "You may suggest optional category limits. Set them only if the user agrees.",
    }


def get_daily_allowance(user_id):
    """Сколько можно потратить сегодня: всего и по каждой карте."""
    budget = database.get_budget(user_id)
    start, next_money = current_period(user_id, budget)
    today = Date.today()

    income = database.get_income_total(user_id, start.isoformat(), today.isoformat())
    if income == 0 and budget is None:
        return {"status": "no_income",
                "message": "No income recorded yet. Ask the user how much money they "
                           "received and on which card, or for their monthly plan."}

    # Новый режим — записанные доходы; старый — доход из плана
    base = income if income > 0 else budget["income"]
    obligations_total = sum(o["amount"] for o in budget["obligations"]) if budget else 0
    savings_percent = budget["savings_percent"] if budget else 0

    free = base - obligations_total
    spendable = free - max(free, 0) * savings_percent / 100
    spent = database.get_spent(user_id, start.isoformat(), today.isoformat())

    days_left = max((next_money - today).days, 1)
    remaining = round(spendable - spent, 2)
    daily = round(max(remaining, 0) / days_left, 2)

    # Остаток по каждой карте за период
    cards = []
    for card in database.get_cards(user_id):
        name = card["name"]
        c_income = database.get_income_total(user_id, start.isoformat(), today.isoformat(), card=name)
        c_transfers = database.get_transfer_balance(user_id, name, start.isoformat(), today.isoformat())
        c_spent = database.get_spent(user_id, start.isoformat(), today.isoformat(), card=name)
        cards.append({"name": display_card(name), "kind": card["kind"],
                      "balance": round(c_income + c_transfers - c_spent, 2),
                      "spent": round(c_spent, 2)})

    return {
        "mode": "incomes" if income > 0 else "plan",
        "daily_allowance": daily, "remaining_until_payday": remaining,
        "spent_since_payday": round(spent, 2), "days_until_payday": days_left,
        "next_payday": next_money.isoformat(), "period_start": start.isoformat(),
        "income_in_period": round(income, 2),
        "next_date_passed": next_money <= today,
        "cards": cards,
    }


def set_limit(user_id, scope, target, amount):
    """Лимит на категорию или карту (на календарный месяц)."""
    if scope not in ("category", "card"):
        return {"error": "Scope must be 'category' or 'card'"}
    if amount <= 0:
        return {"error": "Limit must be positive"}

    if scope == "category":
        if target not in CATEGORIES:
            return {"error": f"Unknown category. Use one of: {', '.join(CATEGORIES)}"}
    else:
        # 🔐 Лимит ставим на НАЗВАНИЕ карты, номер не принимаем
        if security.looks_like_card_number(target):
            return {"error": "card_number_rejected",
                    "message": "Never send card numbers. Use a card name like 'Birbank'."}
        target = normalize_card(target)

    database.set_limit(user_id, scope, target, amount)
    return {"status": "saved", "scope": scope, "target": target, "amount": amount}


# ---------- Описания для модели (что она «видит») ----------

TOOL_DECLARATIONS = [
    {
        "name": "add_expense",
        "description": (
            "Save one expense of the user. Call it once per expense. "
            "If the user mentions several expenses, call it several times. "
            "If the result has limit_warnings, warn the user."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "amount": {"type": "number", "description": "Amount spent, positive number"},
                "category": {"type": "string", "enum": CATEGORIES},
                "description": {"type": "string", "description": "Short description, e.g. 'coffee'"},
                "date": {"type": "string", "description": "Date in YYYY-MM-DD. Omit for today."},
                "currency": {"type": "string", "description": "AZN by default, or USD, EUR"},
                "card": {"type": "string",
                         "description": "Optional card NAME the user paid with, e.g. 'Birbank'. Never a card number."},
            },
            "required": ["amount", "category"],
        },
    },
    {
        "name": "get_summary",
        "description": "Get the user's spending totals by category for a period.",
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "period": {"type": "string", "enum": ["today", "week", "month", "all"]},
                "category": {"type": "string", "enum": CATEGORIES,
                             "description": "Optional: only this category"},
            },
            "required": ["period"],
        },
    },
    {
        "name": "make_chart",
        "description": (
            "Create a donut chart of the user's spending by category for a period. "
            "The image is sent to the user automatically."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "period": {"type": "string", "enum": ["today", "week", "month", "all"]},
            },
            "required": ["period"],
        },
    },
    {
        "name": "plan_budget",
        "description": (
            "Create or update the user's monthly budget plan. "
            "Call it ONLY after you know the income, the payday and the obligations, "
            "AND after the user has answered how much they want to save."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "income": {"type": "number", "description": "Monthly income"},
                "payday": {"type": "integer", "description": "Day of month when income arrives, 1-31"},
                "savings_percent": {"type": "number",
                                    "description": "Percent of free money to save, chosen by the user (0 is allowed)"},
                "obligations": {
                    "type": "array",
                    "description": "Fixed monthly payments: rent, loans, utilities...",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "amount": {"type": "number"},
                        },
                        "required": ["name", "amount"],
                    },
                },
            },
            "required": ["income", "payday", "savings_percent"],
        },
    },
    {
        "name": "get_daily_allowance",
        "description": (
            "How much the user can spend today until the next money arrives, "
            "plus the balance of each card and cash. Show the total first, then per card."
        ),
        "parameters_json_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "set_limit",
        "description": (
            "Set a monthly spending limit on a category or on a card. "
            "Call it only when the user explicitly agrees to the limit."
        ),

        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "scope": {"type": "string", "enum": ["category", "card"]},
                "target": {"type": "string",
                           "description": "Category name from the list, or card NAME like 'Birbank'"},
                "amount": {"type": "number", "description": "Monthly limit"},
            },
            "required": ["scope", "target", "amount"],
        },
    },
    {
        "name": "list_limits",
        "description": "Show all spending limits of the user.",
        "parameters_json_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "request_remove_limit",
        "description": (
            "Ask to remove a limit. This does NOT remove it: the user must confirm "
            "with a button. Tell the user to press the button."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "scope": {"type": "string", "enum": ["category", "card"]},
                "target": {"type": "string", "description": "Category name or card NAME"},
            },
            "required": ["scope", "target"],
        },
    },
    {
        "name": "check_scam",
        "description": (
            "Check a suspicious SMS, message, call description or link for fraud. "
            "Use it when the user forwards or pastes such a message or asks if something is a scam. "
            "Pass the full text."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "The full suspicious text"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "add_income",
        "description": (
            "Save money the user RECEIVED: scholarship, salary, money from parents, "
            "side job, gift. Use it when the user says money came in or was sent to them. "
            "Not for expenses. Ask which card if the user has several cards and did not say."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "amount": {"type": "number"},
                "card": {"type": "string", "description": "Card or wallet NAME, e.g. 'Birbank stipendiya' or 'Cash'"},
                "note": {"type": "string", "description": "Short source, e.g. 'scholarship', 'parents'"},
                "date": {"type": "string", "description": "YYYY-MM-DD, only if not today"},
            },
            "required": ["amount"],
        },
    },
    {
        "name": "add_card",
        "description": "Add a card or wallet by NAME only. Never ask for or store a card number.",
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "kind": {"type": "string", "enum": ["card", "cash"]},
            },
            "required": ["name"],
        },
    },
    {
        "name": "add_transfer",
        "description": (
            "Move money between the user's own cards, or withdraw cash from a card "
            "(then to_card is 'Cash'). This is NOT an expense and NOT income."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "amount": {"type": "number"},
                "from_card": {"type": "string"},
                "to_card": {"type": "string", "description": "Default 'Cash'"},
            },
            "required": ["amount", "from_card"],
        },
    },
    {
        "name": "set_period",
        "description": (
            "Set from which date to count the budget and, if known, when the next money "
            "is expected. Use when the user says e.g. 'count from Dec 1' or "
            "'scholarship comes around the 25th'."
        ),
        "parameters_json_schema": {
            "type": "object",
            "properties": {
                "start_date": {"type": "string", "description": "YYYY-MM-DD"},
                "next_date": {"type": "string", "description": "YYYY-MM-DD, optional"},
            },
            "required": ["start_date"],
        },
    },
]


# ---------- Запуск инструмента по имени ----------

TOOL_FUNCTIONS = {
    "add_expense": add_expense,
    "get_summary": get_summary,
    "make_chart": make_chart,
    "plan_budget": plan_budget,
    "get_daily_allowance": get_daily_allowance,
    "set_limit": set_limit,
    "list_limits": list_limits,
    "request_remove_limit": request_remove_limit,
    "check_scam": check_scam,
    "add_income": add_income,
    "add_card": add_card,
    "add_transfer": add_transfer,
    "set_period": set_period,
}


def execute_tool(name, args, user_id):
    """Выполняет инструмент, который выбрала модель. user_id подставляет код, не модель."""
    func = TOOL_FUNCTIONS.get(name)
    if func is None:
        return {"error": f"Unknown tool: {name}"}
    try:
        return func(user_id=user_id, **args)
    except Exception as e:
        return {"error": str(e)}