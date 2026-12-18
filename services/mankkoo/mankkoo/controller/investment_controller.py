from apiflask import APIBlueprint, Schema, abort
from apiflask.fields import Boolean, Dict, Float, Integer, List, Nested, String

import mankkoo.views as views
from mankkoo.investment import calculation, investment_db
from mankkoo.investment.investment import create_investment_event_entry

investment_endpoints = APIBlueprint("investment_endpoints", __name__, tag="Investments")


class InvestmentIndicators(Schema):
    totalInvestments = Float()
    lastYearTotalResultsValue = Float()
    lastYearTotalResultsPercentage = Float()
    resultsVsInflation = Float()


@investment_endpoints.route("/indicators")
@investment_endpoints.output(InvestmentIndicators, status_code=200)
@investment_endpoints.doc(
    summary="Investment Indicators",
    description="Key investment performance metrics including total investments, yearly results, and inflation comparison",
)
def investment_indicators():
    indicators = views.load_view(views.investment_indicators_key)
    if indicators is None:
        return {"result": "Failure", "details": "Indicators not available"}, 404
    return indicators


class WalletsResponse(Schema):
    wallets = List(String())


@investment_endpoints.route("/wallets")
@investment_endpoints.output(WalletsResponse, status_code=200)
@investment_endpoints.doc(
    summary="Available Wallets",
    description="List of all unique wallets assigned to any stream",
)
def get_wallets():
    wallets = investment_db.load_wallets()
    return {"wallets": wallets}


class InvestmentsQuery(Schema):
    active = Boolean(
        required=False,
        metadata={
            "description": "Filter by active/inactive investments. 'true' or 'false'."
        },
    )
    wallet = String(required=False, metadata={"description": "Filter by wallet label."})


class InvestmentStreamResponse(Schema):
    id = String()
    name = String()
    investmentType = String()
    subtype = String()
    balance = Float()
    deposited = Float(allow_none=True)
    profit = Float(allow_none=True)
    profitPercentage = Float(allow_none=True)
    units = Float(
        allow_none=True,
        metadata={
            "description": "Units held, weight in grams for gold; null for a savings account"
        },
    )


@investment_endpoints.route("")
@investment_endpoints.input(InvestmentsQuery, location="query")
@investment_endpoints.output(InvestmentStreamResponse(many=True), status_code=200)
@investment_endpoints.doc(
    summary="All Investments",
    description=(
        "Fetch all investments (streams of type investment, stocks, or account with accountType=savings). "
        "Supports filtering by active/inactive and wallet."
    ),
)
def get_all_investments(query_data):
    active = query_data.get("active")
    wallet = query_data.get("wallet")
    try:
        return investment_db.load_investments(active=active, wallet=wallet)
    except calculation.UnknownEventType as error:
        abort(422, message=str(error))


class WalletProfitQuery(Schema):
    wallet = String(required=True, metadata={"description": "Wallet label."})


class ProfitSchema(Schema):
    deposited = Float()
    value = Float()
    profit = Float()
    profitPercentage = Float(
        allow_none=True,
        metadata={
            "description": "Profit divided by Deposited, missing when Deposited is zero or negative."
        },
    )


class WalletProfitResponse(Schema):
    closed = Nested(ProfitSchema(), allow_none=True)
    total = Nested(ProfitSchema())


@investment_endpoints.get("/profit")
@investment_endpoints.input(WalletProfitQuery, location="query")
@investment_endpoints.output(WalletProfitResponse, status_code=200)
@investment_endpoints.doc(
    summary="Wallet Profit",
    description=(
        "Profit of all closed investments of a wallet (missing when it has none) and of the whole wallet. "
        "Calculated from the events when asked for. Savings accounts are not counted."
    ),
)
def get_wallet_profit(query_data):
    try:
        return investment_db.load_wallet_profit(query_data["wallet"])
    except calculation.UnknownEventType as error:
        abort(422, message=str(error))


class TimeWeightedReturnResponse(Schema):
    overall = Float(
        allow_none=True,
        metadata={
            "description": "Without investments excluded from Wealth; missing when nothing was ever held."
        },
    )
    wallets = Dict(
        keys=String(),
        values=Float(allow_none=True),
        metadata={"description": "Return of each wallet, with every investment in it."},
    )


@investment_endpoints.get("/twr")
@investment_endpoints.output(TimeWeightedReturnResponse, status_code=200)
@investment_endpoints.doc(
    summary="Time-weighted Return",
    description=(
        "Time-weighted return over all history, as a share (0.1 is 10%), not annualised: "
        "overall and per wallet. The effect of when money was added or taken out is removed. "
        "Calculated from the events when asked for. Savings accounts are not counted."
    ),
)
def get_time_weighted_return():
    try:
        return investment_db.load_time_weighted_returns()
    except calculation.UnknownEventType as error:
        abort(422, message=str(error))


class InvestmentTransaction(Schema):
    occuredAt = String()
    eventType = String()
    unitsCount = Float(allow_none=True)
    pricePerUnit = Float(allow_none=True)
    totalValue = Float(allow_none=True)
    balance = Float(allow_none=True)
    comment = String(allow_none=True)


@investment_endpoints.route("/transactions/<string:investment_id>")
@investment_endpoints.output(InvestmentTransaction(many=True), status_code=200)
@investment_endpoints.doc(
    summary="Investment Transactions",
    description="List all transactions for a given investment UUID, ordered by version desc.",
)
def get_investment_transactions(investment_id):
    try:
        return investment_db.load_investment_transactions(investment_id)
    except calculation.UnknownEventType as error:
        abort(422, message=str(error))


# ============================================================================
# POST /api/investments/events - Create Investment Event
# ============================================================================


class InvestmentEventRequest(Schema):
    streamId = String(
        required=True, metadata={"description": "UUID of the investment stream"}
    )
    eventType = String(
        required=True,
        metadata={"description": "Event type: 'buy', 'sell', or 'price_update'"},
    )
    occuredAt = String(
        required=True, metadata={"description": "Date when event occurred (ISO format)"}
    )
    units = Float(
        required=False,
        metadata={
            "description": "Number of units, weight in grams for gold (required for buy/sell)"
        },
    )
    totalValue = Float(
        required=False,
        metadata={
            "description": "Total money paid or received in PLN (required for buy/sell)"
        },
    )
    pricePerUnit = Float(
        required=False,
        metadata={
            "description": "New price per unit, per gram for gold, in PLN (required for price_update)"
        },
    )
    counterparty = String(
        required=False,
        metadata={
            "description": "Seller of a gold purchase or buyer of a gold sale (optional, gold only)"
        },
    )
    goldSource = String(
        required=False,
        metadata={"description": "Where the gold comes from (optional, gold only)"},
    )
    comment = String(
        required=False, load_default="", metadata={"description": "Optional comment"}
    )


class InvestmentEventResponse(Schema):
    result = String()
    eventId = String()
    streamVersion = Integer()
    details = String(required=False)


@investment_endpoints.route("/events", methods=["POST"])
@investment_endpoints.input(InvestmentEventRequest)
@investment_endpoints.output(InvestmentEventResponse, status_code=201)
@investment_endpoints.doc(
    summary="Create Investment Event",
    description=(
        "Create a new investment event (buy, sell, or price update) for a stream. "
        "A price update is entered as a price per unit and its value is worked out from the units held."
    ),
)
def create_investment_event(json_data):
    return create_investment_event_entry(json_data)


# ============================================================================
# GET /api/investments/deposited-vs-value - Deposited vs Value views
# ============================================================================


class DepositedVsValueItemSchema(Schema):
    type = String()
    deposited = Float()
    value = Float()


class DepositedVsValuePerWalletItemSchema(Schema):
    wallet = String()
    deposited = Float()
    value = Float()


class DepositedVsValueSeriesSchema(Schema):
    deposited = List(Float())
    value = List(Float())


class DepositedVsValueHistorySchema(Schema):
    dates = List(String())
    types = Dict(keys=String(), values=Nested(DepositedVsValueSeriesSchema()))


class DepositedVsValueHistoryPerWalletSchema(Schema):
    dates = List(String())
    wallets = Dict(keys=String(), values=Nested(DepositedVsValueSeriesSchema()))


@investment_endpoints.get("/deposited-vs-value")
@investment_endpoints.output(DepositedVsValueItemSchema(many=True), status_code=200)
@investment_endpoints.doc(
    summary="Deposited vs Value by Type",
    description="Current deposited amount vs market value for each investment subtype",
)
def get_deposited_vs_value():
    result = views.load_view(views.investment_deposited_vs_value_key)
    return result if result is not None else []


@investment_endpoints.get("/deposited-vs-value/per-wallet")
@investment_endpoints.output(
    DepositedVsValuePerWalletItemSchema(many=True), status_code=200
)
@investment_endpoints.doc(
    summary="Deposited vs Value by Wallet",
    description="Current deposited amount vs market value grouped by wallet label",
)
def get_deposited_vs_value_per_wallet():
    result = views.load_view(views.investment_deposited_vs_value_per_wallet_key)
    return result if result is not None else []


@investment_endpoints.get("/deposited-vs-value/history")
@investment_endpoints.output(DepositedVsValueHistorySchema(), status_code=200)
@investment_endpoints.doc(
    summary="Deposited vs Value History by Type",
    description="Monthly time-series of deposited amount vs market value per investment subtype",
)
def get_deposited_vs_value_history():
    result = views.load_view(views.investment_deposited_vs_value_history_key)
    return result if result is not None else {"dates": [], "types": {}}


@investment_endpoints.get("/deposited-vs-value/history/per-wallet")
@investment_endpoints.output(DepositedVsValueHistoryPerWalletSchema(), status_code=200)
@investment_endpoints.doc(
    summary="Deposited vs Value History by Wallet",
    description="Monthly time-series of deposited amount vs market value per wallet",
)
def get_deposited_vs_value_history_per_wallet():
    result = views.load_view(views.investment_deposited_vs_value_history_per_wallet_key)
    return result if result is not None else {"dates": [], "wallets": {}}


@investment_endpoints.get("/deposited-vs-value/history/by-type-per-wallet")
@investment_endpoints.doc(
    summary="Deposited vs Value History by Type per Wallet",
    description="Monthly time-series broken down by investment type within each wallet",
)
def get_deposited_vs_value_history_by_type_per_wallet():
    result = views.load_view(
        views.investment_deposited_vs_value_history_by_type_per_wallet_key
    )
    return result if result is not None else {"dates": [], "wallets": {}}
