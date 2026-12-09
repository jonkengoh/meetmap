
from datetime import datetime, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.locations.models import Location
from app.locations.schemas import LocationUpdateRequest
from app.locations.service import update_participant_location
from app.participants.models import Participant
from app.rooms.models import Room
from app.rooms.schemas import RoomType


def create_test_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    Base.metadata.create_all(bind=engine)

    testing_session = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
    )

    return engine, testing_session


def create_test_participant(db):
    room = Room(
        room_code="ABC234",
        name="Test Room",
        room_type=RoomType.PERSISTENT,
    )
    db.add(room)
    db.flush()

    participant = Participant(
        room_id=room.id,
        display_name="Test User",
        session_token_hash="a" * 64,
        is_owner=True,
    )
    db.add(participant)
    db.commit()
    db.refresh(participant)

    return participant


def test_update_participant_location_creates_location():
    engine, testing_session = create_test_session()

    try:
        with testing_session() as db:
            participant = create_test_participant(db)

            request = LocationUpdateRequest(
                latitude=1.3521,
                longitude=103.8198,
                source="gps",
                accuracy_meters=10,
            )

            location = update_participant_location(
                db,
                participant.id,
                request,
            )

            assert location.participant_id == participant.id
            assert location.latitude == 1.3521
            assert location.longitude == 103.8198
            assert location.source == "gps"
            assert location.accuracy_meters == 10
            assert location.id is not None
            assert location.updated_at is not None
    finally:
        engine.dispose()


def test_update_participant_location_updates_existing_location():
    engine, testing_session = create_test_session()

    try:
        with testing_session() as db:
            participant = create_test_participant(db)

            original_location = Location(
                participant_id=participant.id,
                latitude=1.3521,
                longitude=103.8198,
                source="gps",
                accuracy_meters=10,
            )
            db.add(original_location)
            db.commit()
            db.refresh(original_location)

            original_id = original_location.id

            request = LocationUpdateRequest(
                latitude=1.3000,
                longitude=103.8000,
                source="manual",
            )

            updated_location = update_participant_location(
                db,
                participant.id,
                request,
            )

            assert updated_location.id == original_id
            assert updated_location.latitude == 1.3000
            assert updated_location.longitude == 103.8000
            assert updated_location.source == "manual"
            assert updated_location.accuracy_meters is None

            locations = (
                db.query(Location)
                .filter_by(participant_id=participant.id)
                .all()
            )
            assert len(locations) == 1
    finally:
        engine.dispose()


def test_update_participant_location_refreshes_timestamp():
    engine, testing_session = create_test_session()

    try:
        with testing_session() as db:
            participant = create_test_participant(db)

            original_timestamp = datetime(
                2026, 1, 1, tzinfo=timezone.utc
            )

            location = Location(
                participant_id=participant.id,
                latitude=1.3521,
                longitude=103.8198,
                source="gps",
                updated_at=original_timestamp,
            )
            db.add(location)
            db.commit()

            request = LocationUpdateRequest(
                latitude=1.3000,
                longitude=103.8000,
                source="manual",
            )

            updated_location = update_participant_location(
                db,
                participant.id,
                request,
            )

            updated_timestamp = updated_location.updated_at

            if updated_timestamp.tzinfo is None:
                updated_timestamp = updated_timestamp.replace(
                    tzinfo=timezone.utc
                )

            assert updated_timestamp > original_timestamp
    finally:
        engine.dispose()
