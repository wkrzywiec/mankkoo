import uuid
from datetime import datetime, timedelta, timezone

import mankkoo.data_for_test as dt
import mankkoo.event_store as es

opened_at = datetime(2021, 1, 1, tzinfo=timezone.utc)


def test_removing_a_version_removes_it_and_every_later_event():
    # GIVEN
    stream = __stream_with_events(4)

    # WHEN
    removed = es.remove_events_from(stream.id, 3)

    # THEN
    assert removed == 2
    assert [event.version for event in es.load(stream.id)] == [1, 2]
    assert es.get_stream_by_id(str(stream.id)).version == 2


def test_the_next_event_reuses_the_removed_version():
    # GIVEN
    stream = __stream_with_events(3)
    es.remove_events_from(stream.id, 2)

    # WHEN
    es.store(
        [
            dt.account_operation_event(
                stream.id, 50.0, 0.0, 2, opened_at + timedelta(days=5)
            )
        ]
    )

    # THEN
    assert [event.version for event in es.load(stream.id)] == [1, 2]
    assert es.load(stream.id)[1].data["amount"] == 50.0
    assert es.get_stream_by_id(str(stream.id)).version == 2


def test_removing_the_first_version_leaves_an_empty_stream():
    # GIVEN
    stream = __stream_with_events(3)

    # WHEN
    removed = es.remove_events_from(stream.id, 1)

    # THEN
    assert removed == 3
    assert es.load(stream.id) == []
    assert es.load_latest_event_id(str(stream.id)) is None
    assert es.get_stream_by_id(str(stream.id)).version == 0


def test_nothing_is_removed_for_a_version_that_does_not_exist():
    # GIVEN
    stream = __stream_with_events(2)

    # WHEN
    removed = es.remove_events_from(stream.id, 3)

    # THEN
    assert removed == 0
    assert [event.version for event in es.load(stream.id)] == [1, 2]
    assert es.get_stream_by_id(str(stream.id)).version == 2


def test_an_event_removed_earlier_is_not_removed_again():
    # GIVEN
    stream = __stream_with_events(3)
    es.remove_events_from(stream.id, 3)

    # WHEN
    removed = es.remove_events_from(stream.id, 3)

    # THEN
    assert removed == 0
    assert es.get_stream_by_id(str(stream.id)).version == 2


def __stream_with_events(count: int) -> es.Stream:
    """An account opened with 0 and `count - 1` deposits of 100 each, one per day."""
    stream = dt.any_account_stream()
    es.create([stream])
    events = [dt.account_opened_event(stream.id, occured_at=opened_at)]
    for version in range(2, count + 1):
        events.append(
            dt.account_operation_event(
                stream.id,
                100.0,
                100.0 * (version - 2),
                version,
                opened_at + timedelta(days=version - 1),
            )
        )
    es.store(events)
    return stream
