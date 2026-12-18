import uuid

from apiflask import APIBlueprint, Schema, abort
from apiflask.fields import Boolean, Date, Integer, Mapping, String

import mankkoo.event_store as es
from mankkoo.account import account_db, operation
from mankkoo.base_logger import log
from mankkoo.stream import stream_db as database
from mankkoo.stream.stream_db import Event, Stream, StreamsQueryResult

stream_endpoints = APIBlueprint("stream_endpoints", __name__, tag="Stream")

# their events are recorded in the investment form, which works out the figures saved with them
INVESTMENT_STREAM_TYPES = ("investment", "stocks")


class CreateStream(Schema):
    type = String(required=True)
    subtype = String(required=True)
    bank = String(required=False)
    name = String(required=True)
    metadata = Mapping()
    labels = Mapping()


class CreateStreamResult(Schema):
    id = String()


@stream_endpoints.route("", methods=["POST"])
@stream_endpoints.input(CreateStream, location="json")
@stream_endpoints.output(CreateStreamResult, status_code=201)
@stream_endpoints.doc(summary="Create a new stream", description="Create a new stream")
def create_stream(json_data):
    body = json_data
    log.info(f"Received request to create a new stream. Body: {body}...")

    allowed_types = ["account", "investment", "real-estate", "retirement", "stocks"]

    if body is None:
        abort(
            400,
            message="Failed to create a new stream. Request body was not provided.",
        )

    if "type" not in body:
        abort(
            400,
            message="Failed to create a new stream. Invalid request body was provided. The 'type' of a new stream must be provided.",
        )

    if body["type"] not in allowed_types:
        abort(
            400,
            message=f"Failed to create a new stream. Invalid request body was provided. The 'type' must have one of values: {allowed_types}, but '{body['type']}' was provided.",
        )

    type: str = body["type"]
    subtype: str = body["subtype"]
    name: str = body["name"]
    bank: str = body["bank"] if "bank" in body else "Default Bank"
    metadata: dict = body["metadata"] if "metadata" in body else dict()
    labels: dict = body["labels"] if "labels" in body else dict()
    stream = es.Stream(
        uuid.uuid4(), type, subtype, name, bank, True, 0, metadata, labels
    )
    es.create([stream])

    result = CreateStreamResult()
    result.id = stream.id
    return result


class StreamsQuery(Schema):
    active = Boolean()
    type = String()


@stream_endpoints.route("", methods=["GET"])
@stream_endpoints.input(StreamsQuery, location="query")
@stream_endpoints.output(Stream(many=True), status_code=200)
@stream_endpoints.doc(summary="List of streams", description="Get list of streams")
def streams(query_data):
    log.info(f"Fetching all streams. Query: {str(query_data)}...")

    active: bool = None
    type_param: str = None
    if "active" in query_data:
        active = query_data["active"]

    if "type" in query_data:
        type_param = query_data["type"]

    streams = database.load_streams(active, type=type_param)
    return streams


@stream_endpoints.route("/wallets", methods=["GET"])
@stream_endpoints.doc(
    summary="List of wallets",
    description="Get sorted, distinct wallet names used by any stream, including inactive ones",
    responses={200: "Array of wallet names"},
)
def wallets():
    log.info("Fetching wallet names...")
    return database.load_wallets()


@stream_endpoints.route("/<stream_id>")
@stream_endpoints.output(StreamsQueryResult, status_code=200)
@stream_endpoints.doc(
    summary="Stream by id", description="Get detailed information about the Stream"
)
def stream_by_id(stream_id):
    log.info(f"Fetching details for the '{stream_id}' stream...")

    stream = database.load_stream_by_id(stream_id)

    if stream is None:
        abort(
            404,
            message=f"Failed to load stream definition. There is no stream definition with an id '{stream_id}'",
        )

    return stream


class AddEvent(Schema):
    type = String(required=True)
    data = Mapping(required=True)
    occuredAt = Date(required=True)
    version = Integer(required=True)


class AddEventResult(Schema):
    id = String()
    version = Integer()


@stream_endpoints.route("/<stream_id>/events", methods=["POST"])
@stream_endpoints.input(AddEvent, location="json")
@stream_endpoints.output(AddEventResult, status_code=201)
@stream_endpoints.doc(summary="Add event", description="Add event to the stream")
def add_event(stream_id, json_data):
    body = json_data
    log.info(
        f"Received request to add an event to the '{stream_id}' stream. Body: {body}..."
    )

    stream = es.get_stream_by_id(stream_id)
    if stream is None:
        abort(
            404,
            message=f"Failed to add an event. There is no stream with the id: '{stream_id}'",
        )

    if stream.type in INVESTMENT_STREAM_TYPES:
        abort(
            400,
            message=(
                "Failed to add an event. Events of investments are recorded in the investment form "
                "on the Investments page."
            ),
        )

    data = body["data"]
    if operation.is_operation(stream.type, body["type"]):
        previous_balance = account_db.get_account_balance(stream_id)
        outcome = operation.record(body["type"], data, previous_balance)
        if isinstance(outcome, operation.Refusal):
            abort(400, message=f"Failed to add an event. {outcome.reason}")
        data = outcome

    event = es.Event(
        stream.type,
        stream.id,
        body["type"],
        data,
        body["occuredAt"],
        body["version"],
    )
    try:
        es.store([event])
    except es.EventDatedBeforeLatest as refusal:
        abort(400, message=f"Failed to add an event. {refusal}")

    stored_event = es.load_latest_event_id(stream_id)

    result = AddEventResult()
    result.id = stored_event.id
    result.version = stored_event.version
    return result


@stream_endpoints.route("/<stream_id>/events")
@stream_endpoints.output(Event(many=True), status_code=200)
@stream_endpoints.doc(
    summary="Events in the stream", description="Get list of all events for the Stream"
)
def events_for_stream(stream_id):
    log.info(f"Fetching events for the '{stream_id}' stream...")

    events = database.load_events_for_stream(stream_id)
    return events


class RemoveEventsResult(Schema):
    removed = Integer()


@stream_endpoints.route("/<stream_id>/events/<int:version>", methods=["DELETE"])
@stream_endpoints.output(RemoveEventsResult, status_code=200)
@stream_endpoints.doc(
    summary="Remove events",
    description="Soft-delete the event of the given version and every later event of the stream. "
    "The removed events disappear from the app, but their rows stay in the database. "
    "The next event added to the stream reuses the removed version. Returns the number of removed events.",
    responses={404: "There is no such stream, or it has no event of the given version"},
)
def remove_events(stream_id, version):
    log.info(
        f"Received request to remove events from the version {version} of the '{stream_id}' stream..."
    )

    stream = es.get_stream_by_id(stream_id)
    if stream is None:
        abort(
            404,
            message=f"Failed to remove events. There is no stream with the id: '{stream_id}'",
        )

    removed = es.remove_events_from(stream.id, version)
    if removed == 0:
        abort(
            404,
            message=f"Failed to remove events. The '{stream_id}' stream has no event with the version {version}",
        )

    result = RemoveEventsResult()
    result.removed = removed
    return result


class UpdateStream(Schema):
    metadata = Mapping()
    labels = Mapping()


class UpdateStreamResult(Schema):
    message = String()


@stream_endpoints.route("/<stream_id>", methods=["PATCH"])
@stream_endpoints.input(UpdateStream, location="json")
@stream_endpoints.output(UpdateStreamResult, status_code=200)
@stream_endpoints.doc(
    summary="Update stream", description="Modify stream metadata and/or labels"
)
def update_stream(stream_id, json_data):
    body = json_data
    log.info(f"Received request to update the '{stream_id}' stream. Body: {body}...")

    if body is None:
        abort(400, message="Failed to modify a stream. Body was not provided")

    # At least one field must be present
    if "metadata" not in body and "labels" not in body:
        abort(
            400,
            message="Failed to modify a stream. Body must contain at least one of: 'metadata', 'labels'",
        )

    stream = es.get_stream_by_id(stream_id)
    if stream is None:
        abort(
            404,
            message=f"Failed to modify a stream. There is no stream with the id: '{stream_id}'",
        )

    # Update metadata if provided
    if "metadata" in body and body["metadata"] is not None:
        metadata = body["metadata"]
        es.update_stream_metadata(stream.id, metadata)

    # Update labels if provided
    if "labels" in body and body["labels"] is not None:
        labels = body["labels"]
        es.update_stream_labels(stream.id, labels)

    response = UpdateStreamResult()
    response.message = "Stream updated successfully"
    return response
