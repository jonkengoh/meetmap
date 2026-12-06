import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.participants.models import Participant
from app.rooms.codes import generate_room_code
from app.rooms.models import Room
from app.rooms.schemas import RoomCreateRequest, RoomStatus, RoomType, JoinRoomRequest


class RoomNotJoinableError(Exception):
    """Raised when a room cannot accept new participants."""


class RoomNotClosableError(Exception):
    """Raised when a room cannot be closed."""


def create_room(
    db: Session,
    request: RoomCreateRequest,
) -> tuple[Room, Participant, str]:

    room_code = generate_room_code()

    while db.query(Room).filter_by(room_code=room_code).first():
        room_code = generate_room_code()

    session_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(
        session_token.encode()
    ).hexdigest()

    now = datetime.now(timezone.utc)

    expires_at = None

    if request.room_type == RoomType.TEMPORARY:
        duration_hours = request.duration_hours or 24
        expires_at = now + timedelta(hours=duration_hours)

    room = Room(
        room_code=room_code,
        name=request.name,
        room_type=request.room_type,
        status=RoomStatus.ACTIVE,
        created_at=now,
        expires_at=expires_at,
    )

    db.add(room)
    db.flush()

    participant = Participant(
        room_id=room.id,
        display_name="Host",
        session_token_hash=token_hash,
        is_owner=True,
        joined_at=now,
        last_seen_at=now,
    )

    db.add(participant)

    db.commit()

    db.refresh(room)
    db.refresh(participant)

    return room, participant, session_token


def lookup_room(
    db: Session,
    room_code: str,
) -> tuple[Room, int] | None:

    room_code = room_code.strip().upper()

    room = db.query(Room).filter_by(room_code=room_code).first()

    if room is None:
        return None

    now = datetime.now(timezone.utc)

    # SQLite may return naive datetimes even when timezone=True.
    expires_at = room.expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if (
        room.status == RoomStatus.ACTIVE
        and expires_at is not None
        and expires_at <= now
    ):
        room.status = RoomStatus.EXPIRED
        db.commit()
        db.refresh(room)

    participant_count = (
        db.query(func.count(Participant.id))
        .filter_by(room_id=room.id)
        .scalar()
    )

    return room, participant_count


def join_room(
    db: Session,
    room_code: str,
    request: JoinRoomRequest,
) -> tuple[Room, Participant, str] | None:

    room_code = room_code.strip().upper()

    room = db.query(Room).filter_by(room_code=room_code).first()

    if room is None:
        return None

    # Handle SQLite's potentially naive datetime values.
    expires_at = room.expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)

    # Mark an overdue temporary room as expired.
    if (
        room.status == RoomStatus.ACTIVE
        and expires_at is not None
        and expires_at <= now
    ):
        room.status = RoomStatus.EXPIRED
        db.commit()
        db.refresh(room)

    if room.status != RoomStatus.ACTIVE:
        raise RoomNotJoinableError(
            "This room is no longer accepting participants."
        )

    session_token = secrets.token_urlsafe(32)

    token_hash = hashlib.sha256(
        session_token.encode()
    ).hexdigest()

    participant = Participant(
        room_id=room.id,
        display_name=request.display_name,
        session_token_hash=token_hash,
        is_owner=False,
        joined_at=now,
        last_seen_at=now,
    )

    db.add(participant)
    db.commit()
    db.refresh(participant)

    return room, participant, session_token


def close_room(
    db: Session,
    room: Room,
) -> Room:
    expires_at = room.expires_at

    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    now = datetime.now(timezone.utc)

    if (
        room.status == RoomStatus.ACTIVE
        and expires_at is not None
        and expires_at <= now
    ):
        room.status = RoomStatus.EXPIRED
        db.commit()
        db.refresh(room)

    if room.status != RoomStatus.ACTIVE:
        raise RoomNotClosableError(
            "This room can no longer be closed."
        )

    room.status = RoomStatus.CLOSED
    db.commit()
    db.refresh(room)

    return room