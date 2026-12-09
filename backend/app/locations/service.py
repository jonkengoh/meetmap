
from sqlalchemy.orm import Session

from app.locations.models import Location
from app.locations.schemas import LocationUpdateRequest


def update_participant_location(
    db: Session,
    participant_id: str,
    request: LocationUpdateRequest,
) -> Location:
    location = (
        db.query(Location)
        .filter_by(participant_id=participant_id)
        .first()
    )

    if location is None:
        location = Location(
            participant_id=participant_id,
            latitude=request.latitude,
            longitude=request.longitude,
            source=request.source.value,
            accuracy_meters=request.accuracy_meters,
        )
        db.add(location)
    else:
        location.latitude = request.latitude
        location.longitude = request.longitude
        location.source = request.source.value
        location.accuracy_meters = request.accuracy_meters

    db.commit()
    db.refresh(location)

    return location
