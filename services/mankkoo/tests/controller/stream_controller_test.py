import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

import mankkoo.data_for_test as td
import mankkoo.event_store as es

# todo test with bank name


def test_stream_is_created__if_minimal_data_is_provided(test_client):
    # GIVEN
    data = {"type": "account", "subtype": "checking", "name": "My Account"}

    # WHEN
    response = test_client.post(
        "/api/streams", data=json.dumps(data), headers=__headers()
    )

    # THEN
    assert response.status_code == 201

    payload = response.get_json()
    assert payload["id"] is not None


def test_stream_is_created__if_minimal_data_and_metadata_are_provided(test_client):
    # GIVEN
    data = {
        "type": "investment",
        "subtype": "treasury_bonds",
        "name": "Treasury Bonds",
        "metadata": {"text": "something", "number": 123, "bool": True},
    }

    # WHEN
    response = test_client.post(
        "/api/streams", data=json.dumps(data), headers=__headers()
    )

    # THEN
    assert response.status_code == 201

    payload = response.get_json()
    stream_id = payload["id"]

    stream = es.get_stream_by_id(stream_id)
    assert stream.id == uuid.UUID(stream_id)
    assert stream.type == "investment"
    assert stream.metadata == data["metadata"]


def test_stream_is_created_with_labels__if_labels_are_provided(test_client):
    # GIVEN
    data = {
        "type": "account",
        "subtype": "checking",
        "name": "My Account",
        "labels": {"wallet": "Personal"},
    }

    # WHEN
    response = test_client.post(
        "/api/streams", data=json.dumps(data), headers=__headers()
    )

    # THEN
    assert response.status_code == 201

    stream = es.get_stream_by_id(response.get_json()["id"])
    assert stream.labels == {"wallet": "Personal"}


def test_stream_is_created_without_labels__if_labels_are_not_provided(test_client):
    # GIVEN
    data = {"type": "account", "subtype": "checking", "name": "My Account"}

    # WHEN
    response = test_client.post(
        "/api/streams", data=json.dumps(data), headers=__headers()
    )

    # THEN
    assert response.status_code == 201

    stream = es.get_stream_by_id(response.get_json()["id"])
    assert stream.labels == {}


def test_stream_is_not_created__if_type_is_not_provided(test_client):
    # GIVEN
    data = {"metadata": {"text": "something"}}

    # WHEN
    response = test_client.post(
        "/api/streams", data=json.dumps(data), headers=__headers()
    )

    # THEN
    assert response.status_code == 422


def test_stream_is_not_created__if_invalid_type_is_provided(test_client):
    # GIVEN
    data = {"type": "invalid", "subtype": "checking", "name": "My Account"}

    # WHEN
    response = test_client.post(
        "/api/streams", data=json.dumps(data), headers=__headers()
    )

    # THEN
    assert response.status_code == 400


def test_all_streams_are_listed__if_no_filters_are_provided__and_stream_names_are_correctly_set(
    test_client,
):
    # GIVEN
    streams = [
        es.Stream(
            uuid.uuid4(),
            "account",
            "checking",
            "Super Personal account",
            "Bank A",
            True,
            0,
            {
                "alias": "Bank account A",
                "bankUrl": "https://www.bank-a.com",
                "accountNumber": "iban-1",
                "importer": "MANKKOO",
            },
        ),
        es.Stream(
            uuid.uuid4(),
            "investment",
            "treasury_bonds",
            "2 years Treasury Bonds",
            "Bank B",
            True,
            0,
            {
                "details": "Investment details",
            },
        ),
        es.Stream(
            uuid.uuid4(),
            "retirement",
            "retirement",
            "PPK",
            "Bank PPK",
            True,
            0,
            {
                "alias": "PPK",
                "bankUrl": "https://www.ppk.com",
                "accountNumber": "ppk-bank-acc-11",
                "importer": "MANKKOO",
            },
        ),
        es.Stream(
            uuid.uuid4(),
            "stocks",
            "ETF",
            "ETF name",
            "Bank A",
            True,
            0,
            {
                "etfUrl": "https://atlasetf.pl/etf-details/IE00B4L5Y983",
            },
        ),
    ]
    es.create(streams)

    # WHEN
    response = test_client.get("/api/streams")

    # THEN
    assert response.status_code == 200

    payload = response.get_json()
    assert len(payload) == 4

    account_stream = next(x for x in payload if x["id"] == str(streams[0].id))
    assert account_stream["type"] == "account"
    assert account_stream["subtype"] == "checking"
    assert account_stream["name"] == streams[0].name

    investment_stream = next(x for x in payload if x["id"] == str(streams[1].id))
    assert investment_stream["type"] == "investment"
    assert investment_stream["subtype"] == "treasury_bonds"
    assert investment_stream["name"] == streams[1].name

    retirement_stream = next(x for x in payload if x["id"] == str(streams[2].id))
    assert retirement_stream["type"] == "retirement"
    assert retirement_stream["subtype"] == "retirement"
    assert retirement_stream["name"] == streams[2].name

    etf_stream = next(x for x in payload if x["id"] == str(streams[3].id))
    assert etf_stream["type"] == "stocks"
    assert etf_stream["subtype"] == "ETF"
    assert etf_stream["name"] == streams[3].name


def test_only_active_streams_are_listed__if_active_qparam_equals_true(test_client):
    # GIVEN
    streams = [
        es.Stream(
            uuid.uuid4(),
            "account",
            "checking",  # subtype
            "Super Personal account",  # name
            "Bank A",  # bank
            True,  # active
            0,
            {
                "alias": "Bank account A",
                "bankUrl": "https://www.bank-a.com",
                "accountNumber": "iban-1",
                "importer": "MANKKOO",
            },
        ),
        es.Stream(
            uuid.uuid4(),
            "account",
            "checking",
            "Super Personal account 2",
            "Bank A",
            False,
            0,
            {
                "alias": "Bank account B",
                "bankUrl": "https://www.bank-a.com",
                "accountNumber": "iban-2",
                "importer": "MANKKOO",
            },
        ),
    ]
    es.create(streams)

    # WHEN
    response = test_client.get("/api/streams?active=true")

    # THEN
    assert response.status_code == 200

    payload = response.get_json()
    assert len(payload) == 1

    assert payload[0]["id"] == str(streams[0].id)


def test_only_inactive_streams_are_listed__if_active_qparam_equals_false(test_client):
    # GIVEN
    streams = [
        es.Stream(
            uuid.uuid4(),
            "account",
            "checking",
            "Super Personal account",
            "Bank A",
            True,
            0,
            {
                "alias": "Bank account A",
                "bankUrl": "https://www.bank-a.com",
                "accountNumber": "iban-1",
                "importer": "MANKKOO",
            },
        ),
        es.Stream(
            uuid.uuid4(),
            "account",
            "checking",
            "Super Personal account 2",
            "Bank A",
            False,
            0,
            {
                "alias": "Bank account B",
                "bankUrl": "https://www.bank-a.com",
                "accountNumber": "iban-2",
                "importer": "MANKKOO",
            },
        ),
    ]
    es.create(streams)

    # WHEN
    response = test_client.get("/api/streams?active=false")

    # THEN
    assert response.status_code == 200

    payload = response.get_json()
    assert len(payload) == 1

    assert payload[0]["id"] == str(streams[1].id)


def test_only_accounts_streams_are_listed__if_type_qparam_equals_account(test_client):
    # GIVEN
    streams = [
        es.Stream(
            uuid.uuid4(),
            "account",
            "checking",
            "Super Personal account",
            "Bank A",
            True,
            0,
            {
                "alias": "Bank account A",
                "bankUrl": "https://www.bank-a.com",
                "accountNumber": "iban-1",
                "importer": "MANKKOO",
            },
        ),
        es.Stream(
            uuid.uuid4(),
            "investment",
            "treasury_bonds",
            "2 years Treasury Bonds",
            "Bank B",
            True,
            0,
            {
                "category": "treasury_bonds",
            },
        ),
    ]
    es.create(streams)

    # WHEN
    response = test_client.get("/api/streams?type=account")

    # THEN
    assert response.status_code == 200

    payload = response.get_json()
    assert len(payload) == 1

    assert payload[0]["id"] == str(streams[0].id)


def test_only_inactive_investment_streams_are_listed__if_type_qparam_equals_investment_and_active_qparam_is_false(
    test_client,
):
    # GIVEN
    streams = [
        es.Stream(
            uuid.uuid4(),
            "account",
            "checking",
            "Super Personal account",
            "Bank A",
            True,
            0,
            {
                "alias": "Bank account A",
                "bankUrl": "https://www.bank-a.com",
                "accountNumber": "iban-1",
                "importer": "MANKKOO",
            },
        ),
        es.Stream(
            uuid.uuid4(),
            "investment",
            "treasury_bonds",
            "2 years Treasury Bonds",
            "Bank B",
            True,
            0,
            {
                "category": "treasury_bonds",
            },
        ),
        es.Stream(
            uuid.uuid4(),
            "investment",
            "treasury_bonds",
            "1 year Treasury Bonds",
            "Bank B",
            False,
            0,
            {
                "category": "treasury_bonds",
            },
        ),
    ]
    es.create(streams)

    # WHEN
    response = test_client.get("/api/streams?type=investment&active=false")

    # THEN
    assert response.status_code == 200

    payload = response.get_json()
    assert len(payload) == 1

    assert payload[0]["id"] == str(streams[2].id)


def test_stream_is_loaded(test_client):
    # GIVEN
    stream = es.Stream(
        uuid.uuid4(),
        "account",
        "checking",
        "Super Personal account",
        "Bank A",
        True,
        0,
        {
            "alias": "Bank account A",
            "bankUrl": "https://www.bank-a.com",
            "accountNumber": "iban-1",
            "importer": "MANKKOO",
        },
        {"wallet": "Risky Investments"},
    )
    es.create([stream])

    # WHEN
    response = test_client.get("/api/streams/" + str(stream.id))

    # THEN
    assert response.status_code == 200

    payload = response.get_json()
    assert payload["type"] == "account"
    assert payload["id"] == str(stream.id)


def test_stream_is_not_loaded__if_invalid_id_provided(test_client):
    # GIVEN
    stream = es.Stream(
        uuid.uuid4(),
        "account",
        "checking",
        "Super Personal account",
        "Bank A",
        True,
        0,
        {
            "alias": "Bank account A",
            "bankUrl": "https://www.bank-a.com",
            "accountNumber": "iban-1",
            "importer": "MANKKOO",
        },
    )
    es.create([stream])

    invalid_uuid = "c722f508-49b0-4d89-955e-f85322dffcb8"

    # WHEN
    response = test_client.get("/api/streams/" + invalid_uuid)

    # THEN
    assert response.status_code == 404


def test_events_are_added_to_stream(test_client):
    stream = es.Stream(
        uuid.uuid4(),
        "account",
        "checking",
        "Super Personal account",
        "Bank A",
        True,
        0,
        {
            "alias": "Bank account A",
            "bankUrl": "https://www.bank-a.com",
            "accountNumber": "iban-1",
            "importer": "MANKKOO",
        },
    )
    es.create([stream])

    data = {
        "type": "AccountOpened",
        "data": {"stringType": "abc", "boolType": True, "numericType": 123},
        "occuredAt": "2019-08-24",
        "version": 1,
    }

    # WHEN
    response = test_client.post(
        f"/api/streams/{stream.id}/events", data=json.dumps(data), headers=__headers()
    )

    # THEN
    assert response.status_code == 201

    payload = response.get_json()
    assert payload["id"] is not None
    assert payload["version"] == 1


def test_event_is_not_added_to_stream__if_it_is_dated_before_the_latest_event(
    test_client,
):
    # GIVEN
    stream = td.any_account_stream()
    es.create([stream])
    __add_event(test_client, stream, "AccountOpened", "2019-08-24", 1)

    # WHEN
    response = __add_event(test_client, stream, "AccountOpened", "2019-08-23", 2)

    # THEN
    assert response.status_code == 400
    assert "2019-08-24" in response.get_json()["message"]
    assert es.get_stream_by_id(stream.id).version == 1


@pytest.mark.parametrize(
    "stream_type, subtype, event_type",
    [
        ("investment", "gold", "GoldBought"),
        ("investment", "treasury_bonds", "TreasuryBondsPriced"),
        ("investment", "deposit", "TermDepositOpened"),
        ("stocks", "ETF", "ETFSold"),
    ],
)
def test_investment_events_are_refused__they_are_recorded_in_the_investment_form(
    test_client, stream_type, subtype, event_type
):
    stream = es.Stream(
        uuid.uuid4(), stream_type, subtype, "Investment", "Bank A", True, 0, {}
    )
    es.create([stream])
    data = {
        "type": event_type,
        "data": {"totalValue": "100", "balance": "100"},
        "occuredAt": "2019-08-24",
        "version": 1,
    }

    # WHEN
    response = test_client.post(
        f"/api/streams/{stream.id}/events", data=json.dumps(data), headers=__headers()
    )

    # THEN
    assert response.status_code == 400
    assert "investment form" in response.get_json()["message"]
    assert es.load(stream.id) == []


def test_events_are_not_added_to_stream__if_invalid_stream_id_was_provided(test_client):
    stream = es.Stream(
        uuid.uuid4(),
        "account",
        "checking",
        "Super Personal account",
        "Bank A",
        True,
        0,
        {
            "alias": "Bank account A",
            "bankUrl": "https://www.bank-a.com",
            "accountNumber": "iban-1",
            "importer": "MANKKOO",
        },
    )
    es.create([stream])

    invalid_uuid = "c722f508-49b0-4d89-955e-f85322dffcb8"

    data = {
        "type": "AccountOpened",
        "data": {},
        "occuredAt": "2019-08-24",
        "version": 1,
    }

    # WHEN
    response = test_client.post(
        f"/api/streams/{invalid_uuid}/events",
        data=json.dumps(data),
        headers=__headers(),
    )

    # THEN
    assert response.status_code == 404


def test_events_are_loaded_for_stream(test_client):
    # GIVEN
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

    account_with_two_operations = [
        es.Event(
            stream_type, stream_id, "AccountOpened", accountOpenedData, occured_at
        ),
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

    es.store(account_with_two_operations)

    # WHEN
    response = test_client.get(f"/api/streams/{stream_id}/events")

    # THEN
    assert response.status_code == 200

    payload = response.get_json()
    assert len(payload) == 3

    assert payload[0]["type"] == "MoneyWithdrawn"
    assert payload[0]["version"] == 3
    assert payload[0]["occuredAt"] == account_with_two_operations[
        2
    ].occured_at.strftime("%Y-%m-%d")
    assert payload[0]["addedAt"] == datetime.now().strftime("%Y-%m-%d")
    assert payload[0]["data"] == moneyWithdrawnData

    assert payload[1]["type"] == "MoneyDeposited"
    assert payload[1]["version"] == 2

    assert payload[2]["type"] == "AccountOpened"
    assert payload[2]["version"] == 1


def test_removing_an_event_removes_it_and_every_later_one(test_client):
    # GIVEN
    stream = __account_with_three_operations()

    # WHEN
    response = test_client.delete(f"/api/streams/{stream.id}/events/2")

    # THEN
    assert response.status_code == 200
    assert response.get_json() == {"removed": 2}

    events = test_client.get(f"/api/streams/{stream.id}/events").get_json()
    assert [event["version"] for event in events] == [1]
    details = test_client.get(f"/api/streams/{stream.id}").get_json()
    assert details["version"] == 1


def test_an_event_added_after_a_removal_gets_the_removed_version(test_client):
    # GIVEN
    stream = __account_with_three_operations()
    test_client.delete(f"/api/streams/{stream.id}/events/3")

    # WHEN
    response = test_client.post(
        f"/api/streams/{stream.id}/events",
        data=json.dumps(
            {
                "type": "MoneyDeposited",
                "data": {"amount": 5.0},
                "occuredAt": "2021-02-01",
                "version": 3,
            }
        ),
        headers=__headers(),
    )

    # THEN
    assert response.status_code == 201
    assert response.get_json()["version"] == 3
    events = test_client.get(f"/api/streams/{stream.id}/events").get_json()
    assert [event["version"] for event in events] == [3, 2, 1]


def test_a_stream_with_every_event_removed_accepts_a_first_event(test_client):
    # GIVEN
    stream = __account_with_three_operations()
    assert test_client.delete(f"/api/streams/{stream.id}/events/1").status_code == 200
    assert test_client.get(f"/api/streams/{stream.id}/events").get_json() == []

    # WHEN
    response = test_client.post(
        f"/api/streams/{stream.id}/events",
        data=json.dumps(
            {
                "type": "AccountOpened",
                "data": {"balance": 0.0},
                "occuredAt": "2021-02-01",
                "version": 1,
            }
        ),
        headers=__headers(),
    )

    # THEN
    assert response.status_code == 201
    assert response.get_json()["version"] == 1


def test_an_event_is_not_removed__if_the_stream_does_not_exist(test_client):
    response = test_client.delete(
        "/api/streams/c722f508-49b0-4d89-955e-f85322dffcb8/events/1"
    )

    assert response.status_code == 404


def test_an_event_is_not_removed__if_the_version_does_not_exist(test_client):
    # GIVEN
    stream = __account_with_three_operations()

    # WHEN
    response = test_client.delete(f"/api/streams/{stream.id}/events/4")

    # THEN
    assert response.status_code == 404
    events = test_client.get(f"/api/streams/{stream.id}/events").get_json()
    assert len(events) == 3


def test_a_removed_event_cannot_be_removed_again(test_client):
    # GIVEN
    stream = __account_with_three_operations()
    test_client.delete(f"/api/streams/{stream.id}/events/3")

    # WHEN
    response = test_client.delete(f"/api/streams/{stream.id}/events/3")

    # THEN
    assert response.status_code == 404


def test_stream_metadata_are_updated(test_client):
    # GIVEN
    stream = es.Stream(
        uuid.uuid4(),
        "account",
        "checking",
        "Super Personal account",
        "Bank A",
        True,
        0,
        {
            "alias": "Bank account A",
            "bankUrl": "https://www.bank-a.com",
            "accountNumber": "iban-1",
            "importer": "MANKKOO",
        },
    )
    es.create([stream])

    metadata = {"strField": "abc", "boolField": True, "numericField": 123}

    # WHEN
    response = test_client.patch(
        f"/api/streams/{stream.id}",
        data=json.dumps({"metadata": metadata}),
        headers=__headers(),
    )

    # THEN
    assert response.status_code == 200
    stored_stream = es.get_stream_by_id(stream.id)
    assert stored_stream.metadata == metadata


def test_stream_labels_are_updated(test_client):
    # GIVEN
    stream = es.Stream(
        uuid.uuid4(),
        "account",
        "checking",
        "Super Personal account",
        "Bank A",
        True,
        0,
        {"alias": "Bank account A"},
        {"wallet": "Personal", "include_in_wealth": "true"},
    )
    es.create([stream])

    new_labels = {"wallet": "Business", "include_in_wealth": "false"}

    # WHEN
    response = test_client.patch(
        f"/api/streams/{stream.id}",
        data=json.dumps({"labels": new_labels}),
        headers=__headers(),
    )

    # THEN
    assert response.status_code == 200
    stored_stream = es.get_stream_by_id(stream.id)
    assert stored_stream.labels == new_labels


def test_stream_metadata_and_labels_are_updated_together(test_client):
    # GIVEN
    stream = es.Stream(
        uuid.uuid4(),
        "investment",
        "treasury_bonds",
        "10-year Bonds",
        "PKO",
        True,
        0,
        {"details": "Old details"},
        {"wallet": "Personal"},
    )
    es.create([stream])

    new_metadata = {"details": "New details", "rate": "6.80%"}
    new_labels = {"wallet": "Business", "include_in_wealth": "true"}

    # WHEN
    response = test_client.patch(
        f"/api/streams/{stream.id}",
        data=json.dumps({"metadata": new_metadata, "labels": new_labels}),
        headers=__headers(),
    )

    # THEN
    assert response.status_code == 200
    stored_stream = es.get_stream_by_id(stream.id)
    assert stored_stream.metadata == new_metadata
    assert stored_stream.labels == new_labels


def test_stream_update_fails_with_empty_body(test_client):
    # GIVEN
    stream = es.Stream(
        uuid.uuid4(),
        "account",
        "savings",
        "Savings Account",
        "Bank C",
        True,
        0,
        {},
        {},
    )
    es.create([stream])

    # WHEN
    response = test_client.patch(
        f"/api/streams/{stream.id}",
        data=json.dumps({}),
        headers=__headers(),
    )

    # THEN
    assert response.status_code == 400


def test_wallets_are_listed__as_sorted_distinct_names_from_all_streams_including_inactive(
    test_client,
):
    # GIVEN
    es.create(
        [
            td.any_account_stream(wallet="Personal"),
            td.any_account_stream(wallet="Personal"),
            td.any_account_stream(wallet="Business", active=False),
            td.any_stream(stream_type="investment", wallet="Abroad"),
        ]
    )

    # WHEN
    response = test_client.get("/api/streams/wallets", headers=__headers())

    # THEN
    assert response.status_code == 200
    assert response.get_json() == ["Abroad", "Business", "Personal"]


def test_wallets_are_listed__without_streams_that_have_no_or_empty_wallet(test_client):
    # GIVEN
    no_label = td.any_account_stream()
    no_label.labels = {}
    empty_wallet = td.any_account_stream(wallet="")
    es.create([no_label, empty_wallet, td.any_account_stream(wallet="Personal")])

    # WHEN
    response = test_client.get("/api/streams/wallets", headers=__headers())

    # THEN
    assert response.status_code == 200
    assert response.get_json() == ["Personal"]


def test_wallets_are_empty__if_there_are_no_streams(test_client):
    # WHEN
    response = test_client.get("/api/streams/wallets", headers=__headers())

    # THEN
    assert response.status_code == 200
    assert response.get_json() == []


def __add_event(test_client, stream, event_type, occured_at, version):
    return test_client.post(
        f"/api/streams/{stream.id}/events",
        data=json.dumps(
            {
                "type": event_type,
                "data": {},
                "occuredAt": occured_at,
                "version": version,
            }
        ),
        headers=__headers(),
    )


def __account_with_three_operations() -> es.Stream:
    account = td.an_account_with_operations(
        [
            {"date": "02-01-2021", "operation": 100},
            {"date": "03-01-2021", "operation": -30},
        ]
    )
    es.create([account["stream"]])
    es.store(account["events"])
    return account["stream"]


def __headers():
    mimetype = "application/json"
    return {"Content-Type": mimetype, "Accept": mimetype}


def test_no_event_is_removed__if_version_zero_is_given(test_client):
    # GIVEN
    stream = __account_with_three_operations()

    # WHEN
    response = test_client.delete(f"/api/streams/{stream.id}/events/0")

    # THEN
    assert response.status_code == 404
    events = test_client.get(f"/api/streams/{stream.id}/events").get_json()
    assert len(events) == 3
    assert test_client.get(f"/api/streams/{stream.id}").get_json()["version"] == 3
