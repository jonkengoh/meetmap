from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.rooms.schemas import RoomCreateRequest, RoomCreateResponse, RoomLookupResponse, JoinRoomRequest, JoinRoomResponse
from app.rooms.service import create_room, lookup_room, join_room, RoomNotJoinableError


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