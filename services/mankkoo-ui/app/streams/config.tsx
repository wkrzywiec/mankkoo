export const createStreamPossibleSubtypes: Record<string, string[]> = {
    "account": ["checking", "savings", "cash"],
    "investment": ["treasury_bonds", "deposit", "gold"],
    "stocks": ["ETF"],
    "retirement": ["retirement"],
    "real-estate": [ "" ]
}

export const createStreamRequiredMetadata: Record<string, string[]> = {
    "account": ["alias", "bankUrl", "importer", "accountNumber"],
    "investment": ["details"],
    "stocks": ["etfUrl", "ike", "ikze"],
    "retirement": ["alias", "bankUrl", "importer", "accountNumber"],
    "real-estate": [ "" ]
}

export const addEventRequiredProps: Record<string,  Record<string, string[]>> = {
    "account": {
        "MoneyWithdrawn": ["amount", "currency", "title"],
        "MoneyDeposited": ["amount", "currency", "title"],
    },
    // investment events are recorded in the investment form on the Investments page
    "investment": {},
    "stocks": {},
    "retirement": {
        "MoneyWithdrawn": ["amount", "currency", "title"],
        "MoneyDeposited": ["amount", "currency", "title"],
    },
    "real-estate": {}
}

