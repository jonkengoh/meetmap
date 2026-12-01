import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.participants.models import Participant
from app.rooms.models import Room
from app.rooms.schemas import RoomCreateRequest, RoomType
from app.rooms.service import create_room, lookup_room

import hashlib
from datetime import datetime, timedelta, timezone

from app.rooms.schemas import (
    JoinRoomRequest,
    RoomCreateRequest,
    RoomStatus,
    RoomType,
)
from app.rooms.service import (
    create_room,
    join_room,
    lookup_room,
    RoomNotJoinableError,
)


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    with TestingSessionLocal() as session:
        yield session

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_create_temporary_room(db):
    request = RoomCreateRequest()

    room, participant, token = create_room(db, request)

    assert room.room_code is not None
    assert len(room.room_code) == 6
    assert room.room_type == RoomType.TEMPORARY
    assert room.expires_at is not None

    assert participant.room_id == room.id
    assert participant.is_owner is True
    assert participant.display_name == "Host"

    assert token is not None
    assert participant.session_token_hash != token


def test_create_persistent_room(db):
    request = RoomCreateRequest(
        room_type=RoomType.PERSISTENT,
    )

    room, participant, token = create_room(db, request)

    assert room.room_type == RoomType.PERSISTENT
    assert room.expires_at is None
    assert participant.is_owner is True


def test_create_named_room(db):
    request = RoomCreateRequest(name="Friday Dinner")

    room, participant, token = create_room(db, request)

    assert room.name == "Friday Dinner"


def test_room_and_participant_are_persisted(db):
    request = RoomCreateRequest()

    room, participant, token = create_room(db, request)

    stored_room = db.query(Room).filter_by(
        id=room.id
    ).first()

    stored_participant = db.query(Participant).filter_by(
        id=participant.id
    ).first()

    assert stored_room is not None
    assert stored_participant is not None


def test_lookup_room_returns_room_and_participant_count(db):
    request = RoomCreateRequest()
    room, participant, _ = create_room(db, request)

    result = lookup_room(db, room.room_code)

    assert result is not None
    retrieved_room, participant_count = result

    assert retrieved_room.id == room.id
    assert participant_count == 1


def test_lookup_room_normalises_room_code(db):
    request = RoomCreateRequest()
    room, _, _ = create_room(db, request)

    result = lookup_room(db, room.room_code.lower())

    assert result is not None
    retrieved_room, _ = result

    assert retrieved_room.room_code == room.room_code


def test_lookup_room_returns_none_for_missing_room(db):
    result = lookup_room(db, "ZZZZZZ")

    assert result is None


def test_join_room_creates_participant(db):
    room, _, _ = create_room(db, RoomCreateRequest())

    request = JoinRoomRequest(display_name="Alice")
    result = join_room(db, room.room_code, request)

    assert result is not None

    joined_room, participant, session_token = result

    assert joined_room.id == room.id
    assert participant.display_name == "Alice"
    assert participant.room_id == room.id
    assert participant.is_owner is False
    assert session_token


def test_join_room_stores_token_hash(db):
    room, _, _ = create_room(db, RoomCreateRequest())

    result = join_room(
        db,
        room.room_code,
        JoinRoomRequest(display_name="Alice"),
    )

    assert result is not None

    _, participant, session_token = result

    expected_hash = hashlib.sha256(
        session_token.encode()
    ).hexdigest()

    assert participant.session_token_hash == expected_hash
    assert participant.session_token_hash != session_token


def test_join_room_returns_none_for_missing_room(db):
    result = join_room(
        db,
        "ZZZZZZ",
        JoinRoomRequest(display_name="Alice"),
    )

    assert result is None


def test_join_room_rejects_expired_room(db):
    room, _, _ = create_room(db, RoomCreateRequest())

    room.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db.commit()

    with pytest.raises(RoomNotJoinableError):
        join_room(
            db,
            room.room_code,
            JoinRoomRequest(display_name="Alice"),
        )

    db.refresh(room)
    assert room.status == RoomStatus.EXPIRED


def test_join_room_rejects_closed_room(db):
    room, _, _ = create_room(db, RoomCreateRequest())

    room.status = RoomStatus.CLOSED
    db.commit()

    with pytest.raises(RoomNotJoinableError):
        join_room(
            db,
            room.room_code,
            JoinRoomRequest(display_name="Alice"),
        )

    db.refresh(room)
    assert room.status == RoomStatus.CLOSED