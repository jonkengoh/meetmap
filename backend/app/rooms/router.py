from fastapi import APIRouter, Depends, status, HTTPException, Response
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.rooms.schemas import RoomCreateRequest, RoomCreateResponse, RoomLookupResponse, JoinRoomRequest, JoinRoomResponse
from app.rooms.service import create_room, lookup_room, join_room, close_room, RoomNotJoinableError, RoomNotClosableError
from app.dependencies import get_current_participant
from app.participants.models import Participant
from app.rooms.models import Room
from app.rooms.schemas import ParticipantMeResponse, ParticipantListItem, ParticipantListResponse, RoomCloseResponse
from app.participants.service import list_room_participants, ParticipantCannotLeaveError, leave_room



router = APIRouter(
    prefix="/rooms",
    tags=["rooms"],
)


@router.post(
    "",
    response_model=RoomCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_room_endpoint(
    request: RoomCreateRequest,
    db: Session = Depends(get_db),
):
    room, participant, session_token = create_room(db, request)

    return RoomCreateResponse(
        room_id=room.id,
        room_code=room.room_code,
        name=room.name,
        room_type=room.room_type,
        status=room.status,
        created_at=room.created_at,
        expires_at=room.expires_at,
        participant_id=participant.id,
        display_name=participant.display_name,
        session_token=session_token,
    )

@router.get(
    "/{room_code}",
    response_model=RoomLookupResponse,
)
def lookup_room_endpoint(
    room_code: str,
    db: Session = Depends(get_db),
):
    result = lookup_room(db, room_code)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Room not found.",
        )

    room, participant_count = result

    return RoomLookupResponse(
        room_code=room.room_code,
        name=room.name,
        room_type=room.room_type,
        status=room.status,
        created_at=room.created_at,
        expires_at=room.expires_at,
        participant_count=participant_count,
    )

@router.post(
    "/{room_code}/join",
    response_model=JoinRoomResponse,
    status_code=status.HTTP_201_CREATED,
)
def join_room_endpoint(
    room_code: str,
    request: JoinRoomRequest,
    db: Session = Depends(get_db),
):
    try:
        result = join_room(db, room_code, request)

        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Room not found.",
            )


    except RoomNotJoinableError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    room, participant, session_token = result

    return JoinRoomResponse(
        room_code=room.room_code,
        participant_id=participant.id,
        display_name=participant.display_name,
        session_token=session_token,
    )


@router.get(
    "/{room_code}/me",
    response_model=ParticipantMeResponse,
)
def get_my_participant(
    room_code: str,
    db: Session = Depends(get_db),
    participant: Participant = Depends(get_current_participant),
):
    room = (
        db.query(Room)
        .filter_by(room_code=room_code.strip().upper())
        .first()
    )

    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Room not found.",
        )

    if participant.room_id != room.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a participant in this room.",
        )

    return ParticipantMeResponse(
        participant_id=participant.id,
        room_code=room.room_code,
        display_name=participant.display_name,
        is_owner=participant.is_owner,
    )


@router.get(
    "/{room_code}/participants",
    response_model=ParticipantListResponse,
)
def get_room_participants(
    room_code: str,
    current_participant: Participant = Depends(
        get_current_participant
    ),
    db: Session = Depends(get_db),
):
    room = (
        db.query(Room)
        .filter_by(room_code=room_code.strip().upper())
        .first()
    )

    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Room not found.",
        )

    if current_participant.room_id != room.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a participant in this room.",
        )

    participants = list_room_participants(db, room.id)

    return ParticipantListResponse(
        participants=[
            ParticipantListItem(
                participant_id=participant.id,
                display_name=participant.display_name,
                is_owner=participant.is_owner,
                joined_at=participant.joined_at,
            )
            for participant in participants
        ],
        participant_count=len(participants),
    )


@router.post(
    "/{room_code}/close",
    response_model=RoomCloseResponse,
)
def close_room_endpoint(
    room_code: str,
    current_participant: Participant = Depends(
        get_current_participant
    ),
    db: Session = Depends(get_db),
):
    room = (
        db.query(Room)
        .filter_by(room_code=room_code.strip().upper())
        .first()
    )

    if room is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Room not found.",
        )

    if current_participant.room_id != room.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a participant in this room.",
        )

    if not current_participant.is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the room owner can close this room.",
        )

    try:
        closed_room = close_room(db, room)
    except RoomNotClosableError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    return RoomCloseResponse(
        room_code=closed_room.room_code,
        status=closed_room.status,
    )


@router.delete(
    "/{room_code}/participants/me",
    status_code=status.HTTP_204_NO_CONTENT,
)
def leave_room_endpoint(
    room_code: str,
    current_participant: Participant = Depends(
        get_current_participant
    ),
    db: Session = Depends(get_db),
):
    result = lookup_room(db, room_code)

    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Room not found.",
        )

    room, _ = result

    if current_participant.room_id != room.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not a participant in this room.",
        )

    try:
        leave_room(db, room, current_participant)
    except ParticipantCannotLeaveError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)