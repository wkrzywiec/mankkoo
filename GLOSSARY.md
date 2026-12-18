# Mankkoo

Personal finance tracking: what the owner holds, what it is worth, and how much it has earned.

## Language

### Investments

**Deposited**:
The net money put into an investment: everything paid in, including any starting amount and fees, minus everything received back from sales after fees and tax. It can be zero or negative.
_Avoid_: Cost basis, invested amount

**Current value**:
What the part of an investment still held is worth now. A sale does not change the price of the units that remain, and a purchase adds the money paid until the next Price update.
_Avoid_: Balance (for investments)

**Profit**:
Current value minus Deposited, including profit already taken through sales.
_Avoid_: Gain, results

**Time-weighted return (TWR)**:
How much one zloty held in the investments has grown over all their history, with the history cut at every purchase and sale so that when money was added or taken out does not matter. A share, not annualised. Overall it leaves out investments excluded from Wealth; for a Wallet it covers every investment in it, Closed investments too.
_Avoid_: Return, yield

**Sale**:
Units leaving an investment in exchange for money. A bond maturity is a sale.
_Avoid_: Redemption

**Price update**:
A new price per unit (per unit of weight for gold) for an investment, with no money paid or received and no change in the units held.
_Avoid_: Valuation

**Interest**:
Money a savings account earns, recorded once for a period of one or more months.

**Closed investment**:
An investment the owner no longer holds. Its Profit still counts.

**Wallet**:
A named group of investments whose figures are read together. Its Profit covers every investment in it, including Closed investments and those excluded from Wealth.

### Totals

**Wealth**:
What the owner holds in total. An investment can be excluded from Wealth and still have its own Profit.

### Streams

**Removed event**:
An event taken out of a stream because it was added by mistake or is invalid. Removing an event removes every later event of its stream too, so no balance needs recalculating. It disappears everywhere in the app, but its row stays in the database.
_Avoid_: Deleted event, undone event
