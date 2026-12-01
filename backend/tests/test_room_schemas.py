
import pytest
from pydantic import ValidationError
from app.rooms.schemas import RoomLookupResponse



from app.rooms.schemas import RoomCreateRequest, RoomStatus, RoomType


def test_temporary_room_defaults_to_24_hours():
    room = RoomCreateRequest(room_type=RoomType.TEMPORARY)

    assert room.duration_hours == 24


def test_room_name_is_optional():
    room = RoomCreateRequest()

    assert room.name is None


def test_room_name_is_trimmed():
    room = RoomCreateRequest(name="  Friday Dinner  ")

    assert room.name == "Friday Dinner"


def test_blank_room_name_becomes_none():
    room = RoomCreateRequest(name="   ")

    assert room.name is None


def test_temporary_room_accepts_custom_duration():
    room = RoomCreateRequest(
        room_type=RoomType.TEMPORARY,
        duration_hours=48,
    )

    assert room.duration_hours == 48


@pytest.mark.parametrize("duration", [0, 169, -1])
def test_temporary_room_rejects_invalid_duration(duration):
    with pytest.raises(ValidationError):
        RoomCreateRequest(
            room_type=RoomType.TEMPORARY,
            duration_hours=duration,
        )


def test_persistent_room_has_no_expiry_duration():
    room = RoomCreateRequest(
        room_type=RoomType.PERSISTENT,
    )

    assert room.duration_hours is None


def test_persistent_room_rejects_expiry_duration():
    with pytest.raises(ValidationError):
        RoomCreateRequest(
            room_type=RoomType.PERSISTENT,
            duration_hours=24,
        )


def test_room_status_values():
    assert RoomStatus.ACTIVE == "active"
    assert RoomStatus.EXPIRED == "expired"
    assert RoomStatus.CLOSED == "closed"


def test_room_lookup_response_accepts_valid_data():
    response = RoomLookupResponse(
        room_code="HK3N76",
        name="Dinner Meetup",
        room_type="temporary",
        status="active",
        created_at="2026-11-29T10:00:00Z",
        expires_at="2026-11-30T10:00:00Z",
        participant_count=3,
    )

    assert response.room_code == "HK3N76"
    assert response.name == "Dinner Meetup"
    assert response.participant_count == 3


def test_room_lookup_response_accepts_persistent_room():
    response = RoomLookupResponse(
        room_code="HK3N76",
        name=None,
        room_type="persistent",
        status="active",
        created_at="2026-11-29T10:00:00Z",
        expires_at=None,
        participant_count=1,
    )

    assert response.expires_at is None
    assert response.name is None


from app.rooms.schemas import JoinRoomRequest, JoinRoomResponse


def test_join_room_request_accepts_valid_display_name():
    request = JoinRoomRequest(display_name="Alice")

    assert request.display_name == "Alice"


def test_join_room_request_trims_display_name():
    request = JoinRoomRequest(display_name="  Alice  ")

    assert request.display_name == "Alice"


def test_join_room_request_rejects_blank_display_name():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        JoinRoomRequest(display_name="   ")


def test_join_room_request_rejects_name_over_40_characters():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        JoinRoomRequest(display_name="A" * 41)


def test_join_room_response_accepts_valid_data():
    response = JoinRoomResponse(
        room_code="HK3N76",
        participant_id="participant-123",
        display_name="Alice",
        session_token="example-session-token",
    )

    assert response.room_code == "HK3N76"
    assert response.display_name == "Alice"
    assert response.session_token == "example-session-token"