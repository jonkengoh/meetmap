import pytest

from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.dependencies import get_db
from app.main import app

from app.rooms.models import Room
from app.participants.models import Participant
from app.rooms.schemas import RoomStatus


@pytest.fixture
def testing_session_factory():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    factory = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    yield factory

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def client(testing_session_factory):
    def override_get_db():
        with testing_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_create_room_endpoint(client):
    response = client.post("/rooms", json={})

    assert response.status_code == 201

    data = response.json()

    assert len(data["room_code"]) == 6
    assert data["room_type"] == "temporary"
    assert data["status"] == "active"
    assert data["expires_at"] is not None

    assert data["participant_id"] is not None
    assert data["display_name"] == "Host"
    assert data["session_token"] is not None


def test_create_persistent_room_endpoint(client):
    response = client.post(
        "/rooms",
        json={"room_type": "persistent"},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["room_type"] == "persistent"
    assert data["expires_at"] is None


def test_create_named_room_endpoint(client):
    response = client.post(
        "/rooms",
        json={"name": "Friday Dinner"},
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Friday Dinner"


def test_create_room_with_custom_duration(client):
    response = client.post(
        "/rooms",
        json={
            "room_type": "temporary",
            "duration_hours": 48,
        },
    )

    assert response.status_code == 201


def test_invalid_room_duration_returns_422(client):
    response = client.post(
        "/rooms",
        json={
            "room_type": "temporary",
            "duration_hours": 169,
        },
    )

    assert response.status_code == 422


def test_persistent_room_rejects_duration(client):
    response = client.post(
        "/rooms",
        json={
            "room_type": "persistent",
            "duration_hours": 24,
        },
    )

    assert response.status_code == 422


def test_room_and_participant_are_stored(
    client,
    testing_session_factory,
):
    response = client.post("/rooms", json={})

    assert response.status_code == 201

    data = response.json()

    with testing_session_factory() as db:
        room = db.query(Room).filter_by(
            room_code=data["room_code"]
        ).first()

        participant = db.query(Participant).filter_by(
            id=data["participant_id"]
        ).first()

        assert room is not None
        assert participant is not None
        assert participant.is_owner is True


def test_lookup_room_returns_room(client):
    create_response = client.post("/rooms", json={})
    assert create_response.status_code == 201

    room_code = create_response.json()["room_code"]

    lookup_response = client.get(f"/rooms/{room_code}")

    assert lookup_response.status_code == 200

    data = lookup_response.json()

    assert data["room_code"] == room_code
    assert data["status"] == "active"
    assert data["room_type"] == "temporary"
    assert data["participant_count"] == 1
    assert "session_token" not in data
    assert "participant_id" not in data


def test_lookup_room_accepts_lowercase_code(client):
    create_response = client.post("/rooms", json={})
    assert create_response.status_code == 201

    room_code = create_response.json()["room_code"]

    lookup_response = client.get(
        f"/rooms/{room_code.lower()}"
    )

    assert lookup_response.status_code == 200
    assert lookup_response.json()["room_code"] == room_code


def test_lookup_room_returns_404_for_missing_room(client):
    response = client.get("/rooms/ZZZZZZ")

    assert response.status_code == 404
    assert response.json()["detail"] == "Room not found."


def test_join_room_returns_participant(client):
    create_response = client.post("/rooms", json={})
    assert create_response.status_code == 201

    room_code = create_response.json()["room_code"]

    response = client.post(
        f"/rooms/{room_code}/join",
        json={"display_name": "Alice"},
    )

    assert response.status_code == 201

    data = response.json()

    assert data["room_code"] == room_code
    assert data["display_name"] == "Alice"
    assert data["participant_id"]
    assert data["session_token"]


def test_join_room_returns_404_for_missing_room(client):
    response = client.post(
        "/rooms/ZZZZZZ/join",
        json={"display_name": "Alice"},
    )

    assert response.status_code == 404


def test_join_room_returns_409_for_expired_room(
    client,
    testing_session_factory,
):
    create_response = client.post("/rooms", json={})
    room_code = create_response.json()["room_code"]

    with testing_session_factory() as db:
        room = db.query(Room).filter_by(room_code=room_code).first()
        room.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()

    response = client.post(
        f"/rooms/{room_code}/join",
        json={"display_name": "Alice"},
    )

    assert response.status_code == 409


def test_join_room_returns_409_for_closed_room(
    client,
    testing_session_factory,
):
    create_response = client.post("/rooms", json={})
    room_code = create_response.json()["room_code"]

    with testing_session_factory() as db:
        room = db.query(Room).filter_by(room_code=room_code).first()
        room.status = RoomStatus.CLOSED
        db.commit()

    response = client.post(
        f"/rooms/{room_code}/join",
        json={"display_name": "Alice"},
    )
    assert create_response.status_code == 201
    assert response.status_code == 409


def test_join_room_rejects_blank_display_name(client):
    create_response = client.post("/rooms", json={})
    room_code = create_response.json()["room_code"]

    response = client.post(
        f"/rooms/{room_code}/join",
        json={"display_name": "   "},
    )

    assert response.status_code == 422


def test_get_my_participant_with_valid_token(client):
    create_response = client.post("/rooms", json={})
    room_code = create_response.json()["room_code"]

    join_response = client.post(
        f"/rooms/{room_code}/join",
        json={"display_name": "Alice"},
    )
    token = join_response.json()["session_token"]

    response = client.get(
        f"/rooms/{room_code}/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200

    data = response.json()

    assert data["room_code"] == room_code
    assert data["display_name"] == "Alice"
    assert data["is_owner"] is False
    assert data["participant_id"] == join_response.json()["participant_id"]

    assert "session_token" not in data
    assert "session_token_hash" not in data


def test_get_my_participant_without_token_returns_401(client):
    create_response = client.post("/rooms", json={})
    room_code = create_response.json()["room_code"]

    response = client.get(f"/rooms/{room_code}/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication required."


def test_get_my_participant_with_invalid_token_returns_401(client):
    create_response = client.post("/rooms", json={})
    room_code = create_response.json()["room_code"]

    response = client.get(
        f"/rooms/{room_code}/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid session token."


def test_participant_cannot_access_another_room(client):
    first_room = client.post("/rooms", json={}).json()
    second_room = client.post("/rooms", json={}).json()

    join_response = client.post(
        f"/rooms/{first_room['room_code']}/join",
        json={"display_name": "Alice"},
    )
    token = join_response.json()["session_token"]

    response = client.get(
        f"/rooms/{second_room['room_code']}/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "You are not a participant in this room."
    )


def test_get_my_participant_for_missing_room_returns_404(client):
    create_response = client.post("/rooms", json={})
    room_code = create_response.json()["room_code"]

    join_response = client.post(
        f"/rooms/{room_code}/join",
        json={"display_name": "Alice"},
    )
    token = join_response.json()["session_token"]

    response = client.get(
        "/rooms/ZZZZZZ/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Room not found."


def test_list_room_participants(client):
    created = client.post(
        "/rooms",
        json={"name": "Test Room"},
    )
    room = created.json()
    room_code = room["room_code"]
    host_token = room["session_token"]

    joined = client.post(
        f"/rooms/{room_code}/join",
        json={"display_name": "Alice"},
    )
    assert joined.status_code == 201

    response = client.get(
        f"/rooms/{room_code}/participants",
        headers={"Authorization": f"Bearer {host_token}"},
    )

    assert response.status_code == 200

    data = response.json()
    assert data["participant_count"] == 2
    assert len(data["participants"]) == 2

    names = {
        participant["display_name"]
        for participant in data["participants"]
    }
    assert names == {"Host", "Alice"}

    host = next(
        participant
        for participant in data["participants"]
        if participant["display_name"] == "Host"
    )
    assert host["is_owner"] is True

    alice = next(
        participant
        for participant in data["participants"]
        if participant["display_name"] == "Alice"
    )
    assert alice["is_owner"] is False

    for participant in data["participants"]:
        assert "session_token" not in participant
        assert "session_token_hash" not in participant


def test_list_room_participants_requires_authentication(client):
    created = client.post("/rooms", json={})
    room_code = created.json()["room_code"]

    response = client.get(
        f"/rooms/{room_code}/participants"
    )

    assert response.status_code == 401


def test_participant_cannot_list_another_rooms_participants(client):
    first_room = client.post("/rooms", json={}).json()
    second_room = client.post("/rooms", json={}).json()

    response = client.get(
        f"/rooms/{second_room['room_code']}/participants",
        headers={
            "Authorization": f"Bearer {first_room['session_token']}"
        },
    )

    assert response.status_code == 403


def test_list_participants_for_missing_room_returns_404(client):
    created = client.post("/rooms", json={})
    token = created.json()["session_token"]

    response = client.get(
        "/rooms/ABC234/participants",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404


def test_room_owner_can_close_room(client):
    created = client.post("/rooms", json={})
    room = created.json()

    response = client.post(
        f"/rooms/{room['room_code']}/close",
        headers={
            "Authorization": f"Bearer {room['session_token']}"
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "closed"


def test_non_owner_cannot_close_room(client):
    created = client.post("/rooms", json={})
    room = created.json()

    joined = client.post(
        f"/rooms/{room['room_code']}/join",
        json={"display_name": "Alice"},
    )
    participant = joined.json()

    response = client.post(
        f"/rooms/{room['room_code']}/close",
        headers={
            "Authorization": f"Bearer {participant['session_token']}"
        },
    )

    assert response.status_code == 403


def test_closing_room_requires_authentication(client):
    created = client.post("/rooms", json={})
    room_code = created.json()["room_code"]

    response = client.post(
        f"/rooms/{room_code}/close"
    )

    assert response.status_code == 401


def test_closing_missing_room_returns_404(client):
    created = client.post("/rooms", json={})
    token = created.json()["session_token"]

    response = client.post(
        "/rooms/ABC234/close",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404


def test_already_closed_room_cannot_be_closed_again(client):
    created = client.post("/rooms", json={})
    room = created.json()
    headers = {
        "Authorization": f"Bearer {room['session_token']}"
    }

    first_response = client.post(
        f"/rooms/{room['room_code']}/close",
        headers=headers,
    )
    assert first_response.status_code == 200

    second_response = client.post(
        f"/rooms/{room['room_code']}/close",
        headers=headers,
    )

    assert second_response.status_code == 409


def test_expired_room_cannot_be_closed(
    client,
    testing_session_factory,
):
    created = client.post("/rooms", json={})
    assert created.status_code == 201

    room = created.json()

    with testing_session_factory() as db:
        stored_room = (
            db.query(Room)
            .filter_by(room_code=room["room_code"])
            .first()
        )

        assert stored_room is not None

        stored_room.expires_at = (
            datetime.now(timezone.utc) - timedelta(hours=1)
        )
        db.commit()

    response = client.post(
        f"/rooms/{room['room_code']}/close",
        headers={
            "Authorization": f"Bearer {room['session_token']}"
        },
    )

    assert response.status_code == 409

    with testing_session_factory() as db:
        stored_room = (
            db.query(Room)
            .filter_by(room_code=room["room_code"])
            .first()
        )

        assert stored_room.status == RoomStatus.EXPIRED


def test_participant_can_leave_active_room(client):
    created = client.post("/rooms", json={})
    room = created.json()

    joined = client.post(
        f"/rooms/{room['room_code']}/join",
        json={"display_name": "Alice"},
    )
    participant = joined.json()

    response = client.delete(
        f"/rooms/{room['room_code']}/participants/me",
        headers={
            "Authorization": f"Bearer {participant['session_token']}"
        },
    )

    assert response.status_code == 204

    # Their session should no longer be valid.
    me_response = client.get(
        f"/rooms/{room['room_code']}/me",
        headers={
            "Authorization": f"Bearer {participant['session_token']}"
        },
    )
    assert me_response.status_code == 401

    # The room and its owner should remain.
    lookup = client.get(f"/rooms/{room['room_code']}")
    assert lookup.json()["participant_count"] == 1


def test_owner_cannot_leave_active_room(client):
    created = client.post("/rooms", json={})
    room = created.json()

    response = client.delete(
        f"/rooms/{room['room_code']}/participants/me",
        headers={
            "Authorization": f"Bearer {room['session_token']}"
        },
    )

    assert response.status_code == 409

    # Owner membership must remain intact.
    me_response = client.get(
        f"/rooms/{room['room_code']}/me",
        headers={
            "Authorization": f"Bearer {room['session_token']}"
        },
    )
    assert me_response.status_code == 200


def test_owner_can_leave_closed_room(client):
    created = client.post("/rooms", json={})
    room = created.json()

    headers = {
        "Authorization": f"Bearer {room['session_token']}"
    }

    close_response = client.post(
        f"/rooms/{room['room_code']}/close",
        headers=headers,
    )
    assert close_response.status_code == 200

    leave_response = client.delete(
        f"/rooms/{room['room_code']}/participants/me",
        headers=headers,
    )

    assert leave_response.status_code == 204

    # The room still exists, but no participants remain.
    lookup = client.get(f"/rooms/{room['room_code']}")
    assert lookup.status_code == 200
    assert lookup.json()["status"] == "closed"
    assert lookup.json()["participant_count"] == 0


def test_leaving_room_requires_authentication(client):
    created = client.post("/rooms", json={})
    room_code = created.json()["room_code"]

    response = client.delete(
        f"/rooms/{room_code}/participants/me"
    )

    assert response.status_code == 401


def test_participant_cannot_leave_another_rooms_membership(client):
    first_room = client.post("/rooms", json={}).json()
    second_room = client.post("/rooms", json={}).json()

    response = client.delete(
        f"/rooms/{second_room['room_code']}/participants/me",
        headers={
            "Authorization": f"Bearer {first_room['session_token']}"
        },
    )

    assert response.status_code == 403


def test_leaving_missing_room_returns_404(client):
    created = client.post("/rooms", json={})
    token = created.json()["session_token"]

    response = client.delete(
        "/rooms/ABC234/participants/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 404


