# Time-weighted return covers all history and is not annualised

Time-weighted return is the growth of one zloty held from the first purchase to today, with the history cut at every purchase and sale so that the timing of money added or taken out has no effect. It is shown as a share over the whole history, matching the all time Profit beside it, and not as a yearly rate. It is calculated by the investment calculation module (ADR 0001), overall and per wallet.

## Considered Options

- Annualise it: rejected for now, because a yearly rate hides that most investments are held for months and needs a rule for periods shorter than a year. It can be derived later from the same figure and the length of the history.
- Let the owner pick the period: rejected for now, because it needs a date range in the interface and the per-period figures must stay consistent with Profit, which has no period yet.

## Consequences

- Events dated the same day are taken in version order, so a price update stored after a purchase of the same day counts as made after it.
- A period that starts with nothing held has no return and is skipped, so an investment sold out and bought again continues the chain.
