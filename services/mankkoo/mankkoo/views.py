import json
from calendar import monthrange
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Callable, Hashable, Iterable

import mankkoo.database as db
from mankkoo.base_logger import log
from mankkoo.investment import investment_db
from mankkoo.investment.investment_db import InvestmentStream

main_indicators_key = "main-indicators"
current_savings_distribution_key = "current-savings-distribution"
total_history_per_day_key = "total-history-per-day"

investment_indicators_key = "investment-indicators"
investment_types_distribution_key = "investment-types-distribution"
investment_wallets_distribution_key = "investment-wallets-distribution"
investment_types_distribution_per_wallet_key = (
    "investment-types-distribution-per-wallet"
)

monthly_income_key = "monthly-income"

investment_deposited_vs_value_key = "investment-deposited-vs-value"
investment_deposited_vs_value_per_wallet_key = (
    "investment-deposited-vs-value-per-wallet"
)
investment_deposited_vs_value_history_key = "investment-deposited-vs-value-history"
investment_deposited_vs_value_history_per_wallet_key = (
    "investment-deposited-vs-value-history-per-wallet"
)
investment_deposited_vs_value_history_by_type_per_wallet_key = (
    "investment-deposited-vs-value-history-by-type-per-wallet"
)

# name of the row that gathers the money without a wallet label
NO_WALLET = "No wallet"


def load_view(view_name):
    log.info(f"Loading '{view_name}' view...")
    query = """
    SELECT
        content
    FROM
        views
    WHERE name = %s;
    """

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (view_name,))
            result = cur.fetchone()
            if result is None:
                return None
            else:
                (view,) = result

    return view


def update_views(oldest_occured_event_date: date):
    log.info(f"Updating views... (input: {oldest_occured_event_date})")
    investments = investment_db.load_investment_streams()
    __main_indicators(investments)
    __current_total_savings_distribution(investments)
    __total_history_per_day(oldest_occured_event_date, investments)
    __investment_indicators(investments)
    __investment_types_distribution(investments)
    __investment_wallets_distribution(investments)
    __investment_types_distribution_per_wallet(investments)
    __monthly_income(investments)
    __investment_deposited_vs_value(investments)
    __investment_deposited_vs_value_per_wallet(investments)
    __investment_deposited_vs_value_history(investments)
    __investment_deposited_vs_value_history_per_wallet(investments)
    __investment_deposited_vs_value_history_by_type_per_wallet(investments)


def __with_events(
    investments: list[InvestmentStream],
    stream_type: str | None = None,
    active_only: bool = True,
    wealth_only: bool = True,
) -> list[InvestmentStream]:
    """Investment streams that have at least one event and pass the filters."""
    return [
        s
        for s in investments
        if s.events
        and (stream_type is None or s.type == stream_type)
        and (s.active or not active_only)
        and (s.in_wealth or not wealth_only)
    ]


# The helpers below treat a missing value the way SQL treats NULL


def __sum(values: Iterable[Decimal | None]) -> Decimal | None:
    present = [v for v in values if v is not None]
    return sum(present, Decimal(0)) if present else None


def __round(value: Decimal | None, places: int = 2) -> Decimal | None:
    return (
        None
        if value is None
        else value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    )


def __share(total: Decimal | None, whole: Decimal | None) -> Decimal | None:
    if total is None:
        return None
    # no share can be taken of a whole worth zero, so each part of it has none
    return __round(total / whole, 4) if whole else Decimal(0)


def __largest_first(total: Decimal | None) -> tuple:
    return (0, 0) if total is None else (1, -total)


def __totals_by(
    streams: list[InvestmentStream], key: Callable[[InvestmentStream], Hashable]
) -> list[tuple]:
    values = defaultdict(list)
    for stream in streams:
        values[key(stream)].append(stream.current.current_value)
    return [(group, __sum(group_values)) for group, group_values in values.items()]


def __total_with_investments(
    balances: list[Decimal | None],
    investments: list[InvestmentStream],
    active_stocks_only: bool,
) -> Decimal | None:
    """Sum of the balances and the Current values of the investments and stocks in Wealth."""
    streams = __with_events(investments, "investment") + __with_events(
        investments, "stocks", active_only=active_stocks_only
    )
    return __sum([*balances, *(s.current.current_value for s in streams)])


def __load_savings_balances(wealth_only: bool) -> list[tuple]:
    """(wallet, balance) of active savings accounts."""
    wealth_filter = (
        "AND (s.labels->>'include_in_wealth' IS NULL OR s.labels->>'include_in_wealth' = 'true')"
        if wealth_only
        else ""
    )
    query = f"""
    SELECT s.labels->>'wallet', SUM((e.data->>'balance')::numeric)
    FROM events e
    JOIN streams s ON e.stream_id = s.id AND e.version = s.version AND e.removed_at IS NULL
    WHERE s.type = 'account'
      AND s.subtype = 'savings'
      AND s.active = true
      {wealth_filter}
    GROUP BY 1;
    """
    return __fetch_all(query)


def __fetch_all(query: str) -> list[tuple]:
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query)
            return cur.fetchall()


def __main_indicators(investments: list[InvestmentStream]) -> None:
    log.info(f"Updating '{main_indicators_key}' view...")
    current_total_savings = __load_current_total_savings(investments)
    monthly_income_data = __load_monthly_income(investments)
    last_month_income = (
        monthly_income_data["total"][-1] if monthly_income_data["total"] else None
    )

    view_content = {
        "savings": current_total_savings,
        "netWorth": None,
        "lastMonthIncome": last_month_income,
        "lastMonthSpending": None,
    }
    __store_view(main_indicators_key, view_content)
    log.info(f"The '{main_indicators_key}' view was updated")


def __load_current_total_savings(investments: list[InvestmentStream]) -> Decimal | int:
    log.info("Loading current total savings value...")
    query = """
    WITH
    account_latest_version AS (
        SELECT
            id,
            version,
            name,
            subtype
        FROM streams
        WHERE type = 'account'
        AND active = true
        AND (labels->>'include_in_wealth' IS NULL OR labels->>'include_in_wealth' = 'true')
    ),

    accounts_balance AS (
        SELECT
            SUM((data->>'balance')::numeric) AS total,
            l.subtype as type
        FROM
            events e
        JOIN
            account_latest_version l ON e.stream_id = l.id AND l.version = e.version AND e.removed_at IS NULL
        GROUP BY
            l.subtype
        ),

    retirement_latest_version AS (
        SELECT
            id,
            version,
            name,
            subtype
        FROM
            streams
        WHERE
            type = 'retirement'
        AND
            active = true
        AND (labels->>'include_in_wealth' IS NULL OR labels->>'include_in_wealth' = 'true')
    ),

    retirement_balance AS (
        SELECT
            SUM((data->>'balance')::numeric) AS total,
             'retirement' as type
        FROM
            events e
        JOIN
            retirement_latest_version l ON e.stream_id = l.id AND l.version = e.version AND e.removed_at IS NULL
    )

    SELECT total FROM accounts_balance
        UNION ALL
    SELECT total FROM retirement_balance;
    """

    balances = [total for (total,) in __fetch_all(query)]
    result = __total_with_investments(balances, investments, active_stocks_only=False)
    if result is None:
        log.warning("Total savings calculation returned None, defaulting to 0")
    return 0 if result is None else result


def __current_total_savings_distribution(investments: list[InvestmentStream]):
    log.info(f"Updating '{current_savings_distribution_key}' view...")
    view_content = __load_current_total_savings_distribution(investments)

    __store_view(current_savings_distribution_key, view_content)
    log.info(f"The '{current_savings_distribution_key}' view was updated")


def __load_current_total_savings_distribution(
    investments: list[InvestmentStream],
) -> list[dict]:
    log.info("Loading current savings distribution by type...")
    query = """
    WITH
    account_latest_version AS (
        SELECT
            id,
            version,
            name,
            subtype
        FROM streams
        WHERE type = 'account'
        AND subtype != 'cash'
        AND active = true
        AND (labels->>'include_in_wealth' IS NULL OR labels->>'include_in_wealth' = 'true')
    ),

    accounts_balance AS (
        SELECT
            SUM((data->>'balance')::numeric) AS total,
            CASE
                WHEN l.subtype = 'checking' THEN 'Checking Accounts'
                WHEN l.subtype = 'savings' THEN 'Savings Accounts'
            ELSE l.subtype
            END AS type
        FROM
            events e
        JOIN
            account_latest_version l ON e.stream_id = l.id AND l.version = e.version AND e.removed_at IS NULL
        GROUP BY
            l.subtype
        ),

    retirement_latest_version AS (
        SELECT
            id,
            version,
            name,
            subtype
        FROM
            streams
        WHERE
            type = 'retirement'
        AND
            active = true
        AND (labels->>'include_in_wealth' IS NULL OR labels->>'include_in_wealth' = 'true')
    ),

    retirement_balance AS (
        SELECT
            SUM((data->>'balance')::numeric) AS total,
             'Retirement' as type
        FROM
            events e
        JOIN
            retirement_latest_version l ON e.stream_id = l.id AND l.version = e.version AND e.removed_at IS NULL
    )

    SELECT type, total FROM accounts_balance
        UNION
    SELECT type, total FROM retirement_balance;
    """

    rows = __fetch_all(query)
    # stocks include inactive streams here, unlike investments
    rows.append(
        (
            "Investments",
            __sum(
                s.current.current_value
                for s in __with_events(investments, "investment")
            ),
        )
    )
    rows.append(
        (
            "Stocks & ETFs",
            __sum(
                s.current.current_value
                for s in __with_events(investments, "stocks", active_only=False)
            ),
        )
    )

    order = [
        "Checking Accounts",
        "Savings Accounts",
        "Investments",
        "Stocks & ETFs",
        "Retirement",
    ]
    rows.sort(key=lambda row: order.index(row[0]) if row[0] in order else len(order))
    # a kind of savings with nothing to sum is not listed, unlike one worth zero
    rows = [(type, total) for type, total in rows if total is not None]
    whole = __sum(total for _, total in rows)
    return [
        {"type": type, "total": total, "percentage": __share(total, whole)}
        for type, total in rows
    ]


def __total_history_per_day(
    oldest_occured_event_date: date, investments: list[InvestmentStream]
):
    log.info(f"Updating '{total_history_per_day_key}' view...")
    view_content = __load_total_history_per_day(oldest_occured_event_date, investments)

    __store_view(total_history_per_day_key, view_content)
    log.info(f"The '{total_history_per_day_key}' view was updated")


def __value_on(streams: list[InvestmentStream], day: date) -> Decimal:
    positions = (s.position_on(day) for s in streams)
    return sum((p.current_value for p in positions if p), Decimal(0))


def __load_total_history_per_day(
    oldest_occured_event_date: date, investments: list[InvestmentStream]
) -> dict[str, list]:
    log.info("Loading total history per day starting from oldest occured event date...")
    # balances of all streams but investments, which are added below
    query = """
    WITH date_range AS (
    SELECT
        (SELECT MIN(occured_at) FROM events WHERE removed_at IS NULL) AS from_date,  -- Start date (earliest event date)
        (SELECT MAX(occured_at) FROM events WHERE removed_at IS NULL) AS till_date -- End date (latest event date)
    ),

    date_series AS (
    SELECT
    generate_series(
            date_range.from_date,
            date_range.till_date,
            '1 day'::interval
    )::date AS occured_at
    FROM date_range
    ),

    other_streams AS (
    SELECT id FROM streams
    WHERE type NOT IN ('investment', 'stocks')
      AND (labels->>'include_in_wealth' IS NULL OR labels->>'include_in_wealth' = 'true')
    ),

    all_account_balances_per_day AS (
    SELECT d.occured_at, s.id AS stream_id,
       COALESCE((
            SELECT events.data ->> 'balance'
            FROM events
            WHERE events.stream_id = s.id
              AND events.removed_at IS NULL
              AND events.occured_at <= d.occured_at
            ORDER BY events.version DESC
            LIMIT 1
        )::numeric, 0) AS balance
    FROM date_series d
    LEFT JOIN other_streams s ON true
    )

     SELECT
        occured_at,
        SUM(balance) as balance,
        COUNT(stream_id) as streams
    FROM
        all_account_balances_per_day
    GROUP BY
        occured_at
    ORDER BY
        occured_at DESC;
    """

    wealth_investments = [s for s in investments if s.in_wealth]
    result: dict[str, list] = {"date": [], "total": []}
    for day, balance, other_stream_count in __fetch_all(query):
        if other_stream_count or wealth_investments:
            result["date"].append(day.strftime("%Y-%m-%d"))
            result["total"].append(balance + __value_on(wealth_investments, day))
    return result


def __load_monthly_income(investments: list[InvestmentStream]) -> dict[str, list]:
    log.info("Loading monthly income (last-day minus first-day balance per month)...")
    # the change of all streams but investments, which are added below
    query = """
    WITH
    other_streams AS (
        SELECT id FROM streams
        WHERE type NOT IN ('investment', 'stocks')
          AND (labels->>'include_in_wealth' IS NULL OR labels->>'include_in_wealth' = 'true')
    ),

    month_series AS (
        SELECT generate_series(
            date_trunc('month', (SELECT MIN(occured_at) FROM events WHERE removed_at IS NULL)),
            date_trunc('month', now()) - interval '1 month',
            '1 month'::interval
        )::date AS month_start
    )

    SELECT
        ms.month_start,
        SUM(
            COALESCE((
                SELECT (e.data->>'balance')::numeric
                FROM events e
                WHERE e.stream_id = s.id
                  AND e.removed_at IS NULL
                  AND e.occured_at <= (ms.month_start + interval '1 month - 1 day')::date
                ORDER BY e.version DESC
                LIMIT 1
            ), 0)
            -
            COALESCE((
                SELECT (e.data->>'balance')::numeric
                FROM events e
                WHERE e.stream_id = s.id
                  AND e.removed_at IS NULL
                  AND e.occured_at <= ms.month_start
                ORDER BY e.version DESC
                LIMIT 1
            ), 0)
        ) AS income,
        COUNT(s.id) AS streams
    FROM month_series ms
    LEFT JOIN other_streams s ON true
    GROUP BY ms.month_start
    ORDER BY ms.month_start ASC;
    """

    wealth_investments = [s for s in investments if s.in_wealth]
    result: dict[str, list] = {"date": [], "total": []}
    for month_start, income, other_stream_count in __fetch_all(query):
        if other_stream_count or wealth_investments:
            change = __value_on(
                wealth_investments, __last_day(month_start)
            ) - __value_on(wealth_investments, month_start)
            result["date"].append(month_start.strftime("%Y-%m"))
            result["total"].append(income + change)
    return result


def __last_day(month_start: date) -> date:
    return month_start.replace(day=monthrange(month_start.year, month_start.month)[1])


def __monthly_income(investments: list[InvestmentStream]) -> None:
    log.info(f"Updating '{monthly_income_key}' view...")
    view_content = __load_monthly_income(investments)
    __store_view(monthly_income_key, view_content)
    log.info(f"The '{monthly_income_key}' view was updated")


def __investment_indicators(investments: list[InvestmentStream]) -> None:
    log.info(f"Updating '{investment_indicators_key}' view...")
    savings = __sum(balance for _, balance in __load_savings_balances(wealth_only=True))
    result = __total_with_investments([savings], investments, active_stocks_only=True)

    view_content = {
        "totalInvestments": 0 if result is None else result,
        "lastYearTotalResultsValue": 0,
        "lastYearTotalResultsPercentage": 0,
        "resultsVsInflation": 0,
    }
    __store_view(investment_indicators_key, view_content)
    log.info(f"The '{investment_indicators_key}' view was updated")


def __type_name(subtype: str) -> str:
    return (
        subtype if subtype == "Savings Accounts" else subtype.replace("_", " ").title()
    )


def __investment_types_distribution(investments: list[InvestmentStream]):
    log.info(f"Updating '{investment_types_distribution_key}' view...")
    view_content = __load_investment_types_distribution(investments)
    __store_view(investment_types_distribution_key, view_content)
    log.info(f"The '{investment_types_distribution_key}' view was updated")


def __load_investment_types_distribution(
    investments: list[InvestmentStream],
) -> list[dict]:
    log.info(
        "Loading investment types distribution by type (including savings accounts)..."
    )
    # a subtype used by both stream types gets a row for each
    rows = __totals_by(__with_events(investments, "investment"), lambda s: s.subtype)
    rows += __totals_by(__with_events(investments, "stocks"), lambda s: s.subtype)
    savings = __load_savings_balances(wealth_only=True)
    if savings:
        rows.append(("Savings Accounts", __sum(balance for _, balance in savings)))

    whole = __sum(total for _, total in rows)
    rows.sort(key=lambda row: __largest_first(row[1]))
    return [
        {
            "type": __type_name(subtype),
            "total": total,
            "percentage": __share(total, whole),
        }
        for subtype, total in rows
    ]


def __investment_wallets_distribution(investments: list[InvestmentStream]):
    log.info(f"Updating '{investment_wallets_distribution_key}' view...")
    view_content = __load_investment_wallets_distribution(investments)
    __store_view(investment_wallets_distribution_key, view_content)
    log.info(f"The '{investment_wallets_distribution_key}' view was updated")


def __load_investment_wallets_distribution(
    investments: list[InvestmentStream],
) -> list[dict]:
    log.info(
        "Loading investment distribution by wallet (including savings accounts, merged by wallet)..."
    )
    per_source = __totals_by(
        __with_events(investments, wealth_only=False), lambda s: s.wallet
    )
    per_source += __load_savings_balances(wealth_only=False)

    totals = defaultdict(list)
    for wallet, total in per_source:
        totals[wallet or NO_WALLET].append(total)
    rows = [(wallet, __sum(values)) for wallet, values in totals.items()]

    whole = __sum(total for _, total in rows)
    rows.sort(key=lambda row: __largest_first(row[1]))
    return [
        {"wallet": wallet, "total": total, "percentage": __share(total, whole)}
        for wallet, total in rows
    ]


def __investment_types_distribution_per_wallet(investments: list[InvestmentStream]):
    log.info("Updating 'investment-types-distribution-per-wallet' view...")
    view_content = __load_investment_types_distribution_per_wallet(investments)
    __store_view("investment-types-distribution-per-wallet", view_content)
    log.info("The 'investment-types-distribution-per-wallet' view was updated")


def __load_investment_types_distribution_per_wallet(
    investments: list[InvestmentStream],
) -> list[dict]:
    log.info(
        "Loading investment type distribution per wallet (including savings accounts)..."
    )
    rows = []
    for stream_type in ["investment", "stocks"]:
        streams = __with_events(investments, stream_type, wealth_only=False)
        rows += [
            (wallet, subtype, total)
            for (wallet, subtype), total in __totals_by(
                streams, lambda s: (s.wallet, s.subtype)
            )
        ]
    rows += [
        (wallet, "Savings Accounts", total)
        for wallet, total in __load_savings_balances(wealth_only=False)
    ]
    rows = [row for row in rows if row[0] is not None]

    wallet_totals = {
        wallet: __sum(t for w, _, t in rows if w == wallet) for wallet, _, _ in rows
    }
    # wallets are ordered by the database, whose collation differs from Python's
    wallet_order = [
        wallet
        for (wallet,) in __fetch_all(
            "SELECT DISTINCT labels->>'wallet' FROM streams ORDER BY 1;"
        )
    ]
    rows.sort(key=lambda row: (wallet_order.index(row[0]), __largest_first(row[2])))
    return [
        {
            "wallet": wallet,
            "type": __type_name(subtype),
            "total": total,
            "percentage": __share(total, wallet_totals[wallet]),
        }
        for wallet, subtype, total in rows
    ]


def __deposited_and_value_by(
    investments: list[InvestmentStream],
    key: Callable[[InvestmentStream], Hashable],
    wealth_only: bool = True,
) -> list[tuple]:
    """(group, deposited, value) of investments, closed ones included, largest value first.

    `wealth_only=False` also counts the investments excluded from Wealth."""
    groups = defaultdict(list)
    for stream in __with_events(
        investments, active_only=False, wealth_only=wealth_only
    ):
        groups[key(stream)].append(stream.current)
    rows = [
        (
            group,
            __round(__sum(p.deposited for p in positions)),
            __round(__sum(p.current_value for p in positions)),
        )
        for group, positions in groups.items()
    ]
    return sorted(rows, key=lambda row: __largest_first(row[2]))


def __load_investment_deposited_vs_value(
    investments: list[InvestmentStream],
) -> list[dict]:
    log.info("Loading investment deposited vs value by type...")
    return [
        {
            "type": __type_name(subtype),
            "deposited": float(deposited or 0),
            "value": float(value or 0),
        }
        for subtype, deposited, value in __deposited_and_value_by(
            investments, lambda s: s.subtype
        )
    ]


def __investment_deposited_vs_value(investments: list[InvestmentStream]) -> None:
    log.info(f"Updating '{investment_deposited_vs_value_key}' view...")
    view_content = __load_investment_deposited_vs_value(investments)
    __store_view(investment_deposited_vs_value_key, view_content)
    log.info(f"The '{investment_deposited_vs_value_key}' view was updated")


def __load_investment_deposited_vs_value_per_wallet(
    investments: list[InvestmentStream],
) -> list[dict]:
    log.info("Loading investment deposited vs value by wallet...")
    return [
        {
            "wallet": wallet,
            "deposited": float(deposited or 0),
            "value": float(value or 0),
        }
        for wallet, deposited, value in __deposited_and_value_by(
            investments, lambda s: s.wallet or NO_WALLET, wealth_only=False
        )
    ]


def __investment_deposited_vs_value_per_wallet(
    investments: list[InvestmentStream],
) -> None:
    log.info(f"Updating '{investment_deposited_vs_value_per_wallet_key}' view...")
    view_content = __load_investment_deposited_vs_value_per_wallet(investments)
    __store_view(investment_deposited_vs_value_per_wallet_key, view_content)
    log.info(f"The '{investment_deposited_vs_value_per_wallet_key}' view was updated")


def __monthly_deposited_and_value(
    investments: list[InvestmentStream],
    key: Callable[[InvestmentStream], tuple],
    wealth_only: bool = True,
) -> list[tuple]:
    """(month, *group, deposited, value) at the end of every month that has an investment event.

    Closed investments are included, so what they earned stays in the history.
    `wealth_only=False` also counts the investments excluded from Wealth."""
    # a stream without events is listed with nothing in it
    streams = [s for s in investments if s.in_wealth or not wealth_only]
    months = sorted({event.month for s in streams for event in s.events})

    totals: dict = defaultdict(lambda: [Decimal(0), Decimal(0)])
    for month in months:
        for stream in streams:
            total = totals[(month, *key(stream))]
            position = stream.position_on(__last_day(month))
            if position:
                total[0] += position.deposited
                total[1] += position.current_value

    return [
        (*group, __round(deposited), __round(value))
        for group, (deposited, value) in totals.items()
    ]


def __load_investment_deposited_vs_value_history(
    investments: list[InvestmentStream],
) -> dict:
    log.info("Loading investment deposited vs value history by type...")
    rows = __monthly_deposited_and_value(investments, lambda s: (s.subtype,))

    all_months = sorted(set(r[0] for r in rows))
    all_subtypes = sorted(set(r[1] for r in rows))
    sparse = {(r[0], r[1]): (float(r[2] or 0), float(r[3] or 0)) for r in rows}

    dates = [m.strftime("%Y-%m") for m in all_months]
    types: dict = {}

    for subtype in all_subtypes:
        dep_list: list = []
        val_list: list = []
        prev_dep = 0.0
        prev_val = 0.0
        for m in all_months:
            dep, val = sparse.get((m, subtype), (prev_dep, prev_val))
            dep_list.append(dep)
            val_list.append(val)
            prev_dep = dep
            prev_val = val
        key = subtype.replace("_", " ").title()
        types[key] = {"deposited": dep_list, "value": val_list}

    if dates and types:
        type_keys = list(types.keys())
        total_dep = [
            sum(types[k]["deposited"][i] for k in type_keys) for i in range(len(dates))
        ]
        total_val = [
            sum(types[k]["value"][i] for k in type_keys) for i in range(len(dates))
        ]
        types["total"] = {"deposited": total_dep, "value": total_val}

    return {"dates": dates, "types": types}


def __investment_deposited_vs_value_history(
    investments: list[InvestmentStream],
) -> None:
    log.info(f"Updating '{investment_deposited_vs_value_history_key}' view...")
    view_content = __load_investment_deposited_vs_value_history(investments)
    __store_view(investment_deposited_vs_value_history_key, view_content)
    log.info(f"The '{investment_deposited_vs_value_history_key}' view was updated")


def __load_investment_deposited_vs_value_history_per_wallet(
    investments: list[InvestmentStream],
) -> dict:
    log.info("Loading investment deposited vs value history by wallet...")
    rows = __monthly_deposited_and_value(
        investments, lambda s: (s.wallet,), wealth_only=False
    )

    all_months = sorted(set(r[0] for r in rows))
    all_wallets = sorted(set(r[1] for r in rows if r[1] is not None))
    sparse = {(r[0], r[1]): (float(r[2] or 0), float(r[3] or 0)) for r in rows}

    dates = [m.strftime("%Y-%m") for m in all_months]
    wallets: dict = {}

    for wallet in all_wallets:
        dep_list: list = []
        val_list: list = []
        prev_dep = 0.0
        prev_val = 0.0
        for m in all_months:
            dep, val = sparse.get((m, wallet), (prev_dep, prev_val))
            dep_list.append(dep)
            val_list.append(val)
            prev_dep = dep
            prev_val = val
        wallets[wallet] = {"deposited": dep_list, "value": val_list}

    if dates and wallets:
        wallet_keys = list(wallets.keys())
        total_dep = [
            sum(wallets[k]["deposited"][i] for k in wallet_keys)
            for i in range(len(dates))
        ]
        total_val = [
            sum(wallets[k]["value"][i] for k in wallet_keys) for i in range(len(dates))
        ]
        wallets["total"] = {"deposited": total_dep, "value": total_val}

    return {"dates": dates, "wallets": wallets}


def __investment_deposited_vs_value_history_per_wallet(
    investments: list[InvestmentStream],
) -> None:
    log.info(
        f"Updating '{investment_deposited_vs_value_history_per_wallet_key}' view..."
    )
    view_content = __load_investment_deposited_vs_value_history_per_wallet(investments)
    __store_view(investment_deposited_vs_value_history_per_wallet_key, view_content)
    log.info(
        f"The '{investment_deposited_vs_value_history_per_wallet_key}' view was updated"
    )


def __load_investment_deposited_vs_value_history_by_type_per_wallet(
    investments: list[InvestmentStream],
) -> dict:
    log.info("Loading investment deposited vs value history by type per wallet...")
    rows = __monthly_deposited_and_value(
        investments, lambda s: (s.wallet, s.subtype), wealth_only=False
    )

    # rows: (month_start, wallet, subtype, deposited, value)
    all_months = sorted(set(r[0] for r in rows))
    all_wallets = sorted(set(r[1] for r in rows if r[1] is not None))
    dates = [m.strftime("%Y-%m") for m in all_months]

    result: dict = {}
    for wallet in all_wallets:
        wallet_rows = [(r[0], r[2], r[3], r[4]) for r in rows if r[1] == wallet]
        subtypes = sorted(set(r[1] for r in wallet_rows))
        sparse = {
            (r[0], r[1]): (float(r[2] or 0), float(r[3] or 0)) for r in wallet_rows
        }

        types: dict = {}
        for subtype in subtypes:
            dep_list: list = []
            val_list: list = []
            prev_dep = 0.0
            prev_val = 0.0
            for m in all_months:
                dep, val = sparse.get((m, subtype), (prev_dep, prev_val))
                dep_list.append(dep)
                val_list.append(val)
                prev_dep = dep
                prev_val = val
            key = subtype.replace("_", " ").title()
            types[key] = {"deposited": dep_list, "value": val_list}

        if types:
            type_keys = list(types.keys())
            total_dep = [
                sum(types[k]["deposited"][i] for k in type_keys)
                for i in range(len(dates))
            ]
            total_val = [
                sum(types[k]["value"][i] for k in type_keys) for i in range(len(dates))
            ]
            types["total"] = {"deposited": total_dep, "value": total_val}

        result[wallet] = types

    return {"dates": dates, "wallets": result}


def __investment_deposited_vs_value_history_by_type_per_wallet(
    investments: list[InvestmentStream],
) -> None:
    log.info(
        f"Updating '{investment_deposited_vs_value_history_by_type_per_wallet_key}' view..."
    )
    view_content = __load_investment_deposited_vs_value_history_by_type_per_wallet(
        investments
    )
    __store_view(
        investment_deposited_vs_value_history_by_type_per_wallet_key, view_content
    )
    log.info(
        f"The '{investment_deposited_vs_value_history_by_type_per_wallet_key}' view was updated"
    )


class JSONEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return float(obj)
        return json.JSONEncoder.default(self, obj)


def __store_view(view_name: str, view_content):
    json_string = json.dumps(view_content, cls=JSONEncoder)

    insert_statement = """
    INSERT INTO
        views (name, content)
    VALUES
        (%s, %s::jsonb)
    ON CONFLICT
        (name)
    DO UPDATE
        SET content = %s::jsonb, updated_at = now();
    """
    db.execute(insert_statement, (view_name, json_string, json_string))
