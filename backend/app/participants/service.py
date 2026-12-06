from sqlalchemy.orm import Session

from app.participants.models import Participant
from app.rooms.models import Room
from app.rooms.schemas import RoomStatus


class ParticipantCannotLeaveError(Exception):
    """Raised when a participant is not allowed to leave a room."""


def leave_room(
    db: Session,
    room: Room,
    participant: Participant,
) -> None:
    if participant.is_owner and room.status == RoomStatus.ACTIVE:
        raise ParticipantCannotLeaveError(
            "The room owner must close the room before leaving."
        )

    db.delete(participant)
    db.commit()

class ParticipantCannotLeaveError(Exception):
    """Raised when a participant is not allowed to leave a room."""


def leave_room(
    db: Session,
    room: Room,
    participant: Participant,
) -> None:
    if participant.is_owner and room.status == RoomStatus.ACTIVE:
        raise ParticipantCannotLeaveError(
            "The room owner must close the room before leaving."
        )

    db.delete(participant)
    db.commit()


def list_room_participants(
    db: Session,
    room_id: str,
) -> list[Participant]:
    return (
        db.query(Participant)
        .filter_by(room_id=room_id)
        .order_by(Participant.joined_at.asc())
        .all()
    )