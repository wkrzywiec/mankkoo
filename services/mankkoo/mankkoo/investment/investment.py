"""Records an action from the investment form: checks the request and stores the event.

The rules deciding which event is stored live in `mankkoo.investment.calculation`.
"""

from datetime import datetime
from typing import Any, Dict, Tuple
from uuid import UUID

import mankkoo.event_store as es
from mankkoo.base_logger import log
from mankkoo.investment import calculation


def create_investment_event_entry(data: Dict[str, Any]) -> Tuple[Dict[str, Any], int]:
    try:
        stream_id = data.get("streamId")
        event_type = data.get("eventType")
        occured_at_str = data.get("occuredAt")
        units = data.get("units")
        total_value = __as_float(data.get("totalValue"))
        price_per_unit = __as_float(data.get("pricePerUnit"))
        comment = data.get("comment", "")

        if not stream_id:
            return __failure("Stream id is required")

        if not event_type:
            return __failure("Event type is required")

        if not occured_at_str:
            return __failure("Occured date is required")

        stream_id_str = str(stream_id)

        stream = es.get_stream_by_id(stream_id_str)
        if stream is None:
            return __failure("Stream not found", 404)

        if stream.type not in ["investment", "stocks"]:
            return __failure(
                f"Invalid stream type: {stream.type}. Must be investments or stocks"
            )

        events = es.load(UUID(stream_id_str))
        outcome = calculation.record(
            stream.subtype,
            events,
            str(event_type),
            __as_float(units),
            total_value,
            comment,
            price_per_unit=price_per_unit,
            counterparty=str(data.get("counterparty") or ""),
            gold_source=str(data.get("goldSource") or ""),
        )
        if isinstance(outcome, calculation.Refusal):
            log.info(
                f"Refused investment event for stream {stream_id}: {outcome.reason}"
            )
            return __failure(outcome.reason)

        next_version = stream.version + 1
        event = es.Event(
            stream_type=stream.type,
            stream_id=UUID(stream_id),
            event_type=outcome.event_type,
            data=outcome.data,
            occured_at=datetime.fromisoformat(str(occured_at_str)),
            version=next_version,
        )

        es.store([event])

        log.info(
            f"Created {outcome.event_type} event for stream {stream_id} with version {next_version}"
        )

        return {
            "result": "Success",
            "eventId": str(event.id),
            "streamVersion": next_version,
        }, 201

    except es.EventDatedBeforeLatest as ex:
        log.info(f"Refused investment event: {ex}")
        return __failure(str(ex))
    except ValueError as ex:
        log.error(f"Validation error: {ex}", exc_info=True)
        return __failure(str(ex))
    except Exception as ex:
        log.error(f"Failed to create investment event: {ex}", exc_info=True)
        return __failure(str(ex), 500)


def __as_float(value: Any) -> float | None:
    return None if value is None else float(value)


def __failure(details: str, status: int = 400) -> Tuple[Dict[str, Any], int]:
    return {"result": "Failure", "details": details}, status
