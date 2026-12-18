# Event dates never go backwards within a stream

The version of an event is the only order of a stream's history, so an event dated before the latest event of its stream is refused. The same date is allowed. The check belongs in the database function that appends events, because every writer goes through it.

## Considered Options

- Allow late entries and order history by date: rejected, because there would be two orders to reason about, and figures saved with later events would silently become wrong.

## Consequences

- A forgotten purchase cannot be added once a later event exists in the same stream, unless the later events are removed first. Removed events are ignored by the check.
- A bank file containing operations older than the latest event is refused as a whole.
- Any existing event that breaks the order is corrected once, by a script. This is a deliberate exception to leaving stored events unchanged.
