from sqlalchemy.orm import Session

from app.participants.models import Participant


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