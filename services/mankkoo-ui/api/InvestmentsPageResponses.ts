export interface InvetsmentsIndicatorsResponse {
    totalInvestments: number;
    lastYearTotalResultsValue: number;
    lastYearTotalResultsPercentage: number;
    resultsVsInflation: number;
}

export interface InvestmentTypeDistributionItem {
    percentage: number;
    total: number;
    type: string;
}

export interface InvestmentTypesDistributionResponse {
    data: InvestmentTypeDistributionItem[];
    viewName: string;
}

export interface WalletDistributionItem {
    percentage: number;
    total: number;
    wallet: string | null;
}

export interface WalletsDistributionResponse {
    data: WalletDistributionItem[];
    viewName: string;
}

export interface InvestmentTypesDistributionPerWalletItem {
    percentage: number;
    total: number;
    wallet: string;
    type: string;
}

export interface InvestmentTypesDistributionPerWalletsResponse {
    data: InvestmentTypesDistributionPerWalletItem[];
    viewName: string;
}

export interface WalletsResponse {
    wallets: string[];
}

export interface InvestmentStreamResponse {
    id: string;
    name: string;
    investmentType: string;
    subtype: string;
    balance: number;
    // missing for a savings account, which is listed without Profit
    deposited: number | null;
    profit: number | null;
    // Profit divided by Deposited, missing when Deposited is zero or negative
    profitPercentage: number | null;
    units: number | null;     // units held, weight in grams for gold; null for a savings account
}

export interface ProfitFigures {
    deposited: number;
    value: number;
    profit: number;
    profitPercentage: number | null;
}

export interface WalletProfitResponse {
    // sums the closed investments of the wallet, missing when it has none
    closed: ProfitFigures | null;
    // every investment of the wallet, open and closed; savings accounts are not counted
    total: ProfitFigures;
}

export interface TimeWeightedReturnResponse {
    // share over all history, not annualised; missing without investments excluded from Wealth or when nothing was held
    overall: number | null;
    // every investment of the wallet, including those excluded from Wealth
    wallets: Record<string, number | null>;
}

export interface InvestmentTransaction {
    occuredAt: string;
    eventType: string;
    unitsCount: number | null;
    pricePerUnit: number | null;
    totalValue: number | null;
    balance: number | null;
    comment?: string | null;
}

export interface CreateInvestmentEventRequest {
    streamId: string;
    eventType: "buy" | "sell" | "price_update";
    occuredAt: string;        // ISO 8601 date string (YYYY-MM-DD)
    units?: number;           // Required for buy/sell (weight in grams for gold)
    totalValue?: number;      // Required for buy/sell
    pricePerUnit?: number;    // Required for price_update (per gram for gold); the value is worked out from the units held
    counterparty?: string;    // Gold only, optional: seller of a purchase or buyer of a sale
    goldSource?: string;      // Gold only, optional
    comment?: string;
}

export interface CreateInvestmentEventResponse {
    result: "Success" | "Failure";
    eventId?: string;
    streamVersion?: number;
    details?: string;         // Error message if result === "Failure"
}

export interface DepositedVsValueItem {
    type: string;
    deposited: number;
    value: number;
}

export interface DepositedVsValuePerWalletItem {
    wallet: string | null;
    deposited: number;
    value: number;
}

export interface DepositedVsValueSeries {
    deposited: number[];
    value: number[];
}

export interface DepositedVsValueHistory {
    dates: string[];
    types: Record<string, DepositedVsValueSeries>;
}

export interface DepositedVsValueHistoryPerWallet {
    dates: string[];
    wallets: Record<string, DepositedVsValueSeries>;
}

export interface DepositedVsValueHistoryByTypePerWallet {
    dates: string[];
    wallets: Record<string, Record<string, DepositedVsValueSeries>>;
}
