import uuid
from datetime import datetime, timedelta, timezone

import pytest

import mankkoo.database as db
import mankkoo.event_store as es

stream_type = "account"
stream_id = uuid.uuid4()
occured_at = datetime.now(timezone.utc) - timedelta(days=10)

accountOpenedData = {
    "balance": 0.00,
    "number": "PL1234567890",
    "isActive": True,
    "openedAt": "2017-08-15 21:05:15.723336-07",
}

moneyDepositedData = {"amount": 100.00, "balance": 100.00}

moneyWithdrawnData = {"amount": 50.50, "balance": 49.50}

initEvent = es.Event(
    stream_type, stream_id, "AccountOpened", accountOpenedData, occured_at
)


def test_add_new_events():
    # given
    events = [
        initEvent,
        es.Event(
            stream_type,
            stream_id,
            "MoneyDeposited",
            moneyDepositedData,
            occured_at + timedelta(days=1),
            2,
        ),
        es.Event(
            stream_type,
            stream_id,
            "MoneyWithdrawn",
            moneyWithdrawnData,
            occured_at + timedelta(days=2),
            3,
        ),
    ]

    # when
    es.store(events)

    # then
    saved_events = __load_events(stream_id)
    assert len(saved_events) == 3
    assert events[0] == saved_events[0]


def test_event_is_not_stored_if_it_has_the_same_version_as_the_latest_event():
    # given
    es.store([initEvent])

    # when
    with pytest.raises(Exception):
        es.store(
            [
                es.Event(
                    stream_type,
                    stream_id,
                    "MoneyDeposited",
                    moneyDepositedData,
                    occured_at + timedelta(days=1),
                    1,
                )
            ]
        )

    # then
    saved_events = __load_events(stream_id)
    assert len(saved_events) == 1


def test_event_is_not_stored_if_it_has_the_same_version_as_one_of_events():
    # given
    events = [
        initEvent,
        es.Event(
            stream_type,
            stream_id,
            "MoneyDeposited",
            moneyDepositedData,
            occured_at + timedelta(days=1),
            2,
        ),
        es.Event(
            stream_type,
            stream_id,
            "MoneyWithdrawn",
            moneyWithdrawnData,
            occured_at + timedelta(days=2),
            3,
        ),
    ]

    es.store(events)

    # when
    with pytest.raises(Exception):
        es.store(
            [
                es.Event(
                    stream_type,
                    stream_id,
                    "MoneyDeposited",
                    moneyDepositedData,
                    occured_at + timedelta(days=1),
                    2,
                )
            ]
        )

    # then
    saved_events = __load_events(stream_id)
    assert len(saved_events) == 3


def test_event_is_not_stored_if_it_skips_couple_versions():
    # given
    es.store([initEvent])

    # when
    with pytest.raises(Exception):
        es.store(
            [
                es.Event(
                    stream_type,
                    stream_id,
                    "MoneyDeposited",
                    moneyDepositedData,
                    occured_at + timedelta(days=1),
                    8,
                )
            ]
        )

    # then
    saved_events = __load_events(stream_id)
    assert len(saved_events) == 1


@pytest.mark.parametrize(
    "type_of_stream", ["account", "investment", "stocks", "retirement"]
)
def test_event_dated_before_the_latest_event_is_refused_for_every_stream_type(
    type_of_stream,
):
    # given
    id_of_stream = uuid.uuid4()
    es.store([es.Event(type_of_stream, id_of_stream, "Opened", {}, occured_at)])

    # when
    with pytest.raises(es.EventDatedBeforeLatest) as refusal:
        es.store(
            [
                es.Event(
                    type_of_stream,
                    id_of_stream,
                    "Changed",
                    {},
                    occured_at - timedelta(days=1),
                    2,
                )
            ]
        )

    # then
    assert refusal.value.latest_date == occured_at.date()
    assert len(__load_events(id_of_stream)) == 1


def test_event_dated_the_same_as_the_latest_event_is_stored():
    # given
    es.store([initEvent])

    # when
    es.store(
        [
            es.Event(
                stream_type,
                stream_id,
                "MoneyDeposited",
                moneyDepositedData,
                occured_at,
                2,
            )
        ]
    )

    # then
    assert len(__load_events(stream_id)) == 2


def test_events_of_one_batch_must_not_go_backwards_and_none_of_them_is_stored():
    # given
    events = [
        initEvent,
        es.Event(
            stream_type,
            stream_id,
            "MoneyDeposited",
            moneyDepositedData,
            occured_at + timedelta(days=2),
            2,
        ),
        es.Event(
            stream_type,
            stream_id,
            "MoneyWithdrawn",
            moneyWithdrawnData,
            occured_at + timedelta(days=1),
            3,
        ),
    ]

    # when
    with pytest.raises(es.EventDatedBeforeLatest):
        es.store(events)

    # then
    assert __load_events(stream_id) == []


def test_load_events():
    # given
    events = [
        initEvent,
        es.Event(
            stream_type,
            stream_id,
            "MoneyDeposited",
            moneyDepositedData,
            occured_at + timedelta(days=1),
            2,
        ),
        es.Event(
            stream_type,
            stream_id,
            "MoneyWithdrawn",
            moneyWithdrawnData,
            occured_at + timedelta(days=2),
            3,
        ),
    ]

    es.store(events)

    # when
    saved_events = es.load(stream_id)

    # then
    assert len(saved_events) == 3
    assert events[0] == saved_events[0]


def test_udpate_streams_empty_metadata():
    # given
    es.store([initEvent])

    # when
    metadata = {"name": "bank", "number": 1234, "isActive": True}
    es.update_stream_metadata(stream_id, metadata)

    # then
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT metadata from streams WHERE id = '" + str(stream_id) + "'"
            )
            (stored_metadata,) = cur.fetchone()

    assert stored_metadata == metadata


def test_udpate_streams_filled_metadata():
    # given
    es.store([initEvent])
    es.update_stream_metadata(
        stream_id, metadata={"name": "bank", "number": 1234, "isActive": True}
    )

    # when
    new_metadata = {"name": "something new"}
    es.update_stream_metadata(stream_id, new_metadata)

    # then
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(f"SELECT metadata from streams WHERE id = '{str(stream_id)}'")
            (stored_metadata,) = cur.fetchone()

    assert stored_metadata == new_metadata


def test_get_stream_by_metadata_if_key_exists():
    # given
    es.store([initEvent])
    metadata = {"details": "bank", "number": 1234, "isActive": True}
    es.update_stream_metadata(stream_id, metadata)

    # when
    stream = es.get_stream_by_metadata("details", "bank")

    # then
    assert stream == es.Stream(
        stream_id,
        stream_type,
        "Default stream subtype",
        "Default Stream Name",
        "Default Bank",
        True,
        1,
        metadata,
        {},  # labels
    )


def test_get_none_stream_by_metadata_if_key_does_not_exist():
    # given
    es.store([initEvent])
    metadata = {"name": "bank", "number": 1234, "isActive": True}
    es.update_stream_metadata(stream_id, metadata)

    # when
    stream = es.get_stream_by_metadata("otherField", "otherValue")

    # then
    assert stream is None


def test_get_none_stream_by_metadata_if_key_has_different_value():
    # given
    es.store([initEvent])
    metadata = {"name": "bank", "number": 1234, "isActive": True}
    es.update_stream_metadata(stream_id, metadata)

    # when
    stream = es.get_stream_by_metadata("name", "otherBank")

    # then
    assert stream is None


def test_get_stream_metadata():
    # given
    es.store([initEvent])
    metadata = {"name": "bank", "number": 1234, "isActive": True}
    es.update_stream_metadata(stream_id, metadata)

    # when
    stored_metadata = es.get_stream_metadata(stream_id)

    # then
    assert stored_metadata == metadata


def test_update_stream_labels():
    # GIVEN: A stream exists with initial labels
    test_stream_id = uuid.uuid4()
    stream = es.Stream(
        test_stream_id,
        "account",
        "checking",
        "Test Account",
        "Test Bank",
        True,
        0,
        {},
        {"wallet": "Personal", "include_in_wealth": "true"},
    )
    es.create([stream])

    # WHEN: Labels are updated
    new_labels = {"wallet": "Business", "include_in_wealth": "false"}
    es.update_stream_labels(test_stream_id, new_labels)

    # THEN: Stream has new labels
    updated_stream = es.get_stream_by_id(test_stream_id)
    assert updated_stream.labels == new_labels


def __load_events(stream_id: uuid.UUID) -> list[es.Event]:
    result = []

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT id, stream_id, type, data, version, occured_at FROM events WHERE stream_id = '{str(stream_id)}' ORDER BY version"
            )
            rows = cur.fetchall()

            for row in rows:
                print(row)
                result.append(
                    es.Event(
                        event_id=uuid.UUID(row[0]),
                        stream_id=uuid.UUID(row[1]),
                        event_type=row[2],
                        data=row[3],
                        version=row[4],
                        occured_at=row[5],
                        stream_type="account",
                    )
                )

    return result


def test_event_can_be_stored_before_a_removed_event__so_that_a_forgotten_one_is_added():
    # given
    es.store(
        [
            initEvent,
            es.Event(
                stream_type,
                stream_id,
                "MoneyDeposited",
                moneyDepositedData,
                occured_at + timedelta(days=5),
                2,
            ),
        ]
    )
    es.remove_events_from(stream_id, 2)

    # when
    es.store(
        [
            es.Event(
                stream_type,
                stream_id,
                "MoneyDeposited",
                moneyDepositedData,
                occured_at + timedelta(days=2),
                2,
            )
        ]
    )

    # then
    assert [event.version for event in es.load(stream_id)] == [1, 2]
