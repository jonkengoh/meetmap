
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.locations.schemas import (
    LocationResponse,
    LocationSource,
    LocationUpdateRequest,
)


def test_valid_gps_location():
    request = LocationUpdateRequest(
        latitude=1.3521,
        longitude=103.8198,
        source="gps",
        accuracy_meters=10.5,
    )

    assert request.latitude == 1.3521
    assert request.longitude == 103.8198
    assert request.source == LocationSource.GPS
    assert request.accuracy_meters == 10.5


def test_valid_manual_location():
    request = LocationUpdateRequest(
        latitude=1.3521,
        longitude=103.8198,
        source="manual",
    )

    assert request.source == LocationSource.MANUAL
    assert request.accuracy_meters is None


@pytest.mark.parametrize(
    "latitude",
    [-90, 90, 0, -45.5, 45.5],
)
def test_valid_latitude(latitude):
    request = LocationUpdateRequest(
        latitude=latitude,
        longitude=103.8198,
        source="manual",
    )

    assert request.latitude == latitude


@pytest.mark.parametrize("latitude", [-90.1, 90.1, -91, 91])
def test_invalid_latitude(latitude):
    with pytest.raises(ValidationError):
        LocationUpdateRequest(
            latitude=latitude,
            longitude=103.8198,
            source="manual",
        )


@pytest.mark.parametrize(
    "longitude",
    [-180, 180, 0, -103.5, 103.5],
)
def test_valid_longitude(longitude):
    request = LocationUpdateRequest(
        latitude=1.3521,
        longitude=longitude,
        source="manual",
    )

    assert request.longitude == longitude


@pytest.mark.parametrize(
    "longitude",
    [-180.1, 180.1, -181, 181],
)
def test_invalid_longitude(longitude):
    with pytest.raises(ValidationError):
        LocationUpdateRequest(
            latitude=1.3521,
            longitude=longitude,
            source="manual",
        )


def test_negative_accuracy_is_rejected():
    with pytest.raises(ValidationError):
        LocationUpdateRequest(
            latitude=1.3521,
            longitude=103.8198,
            source="gps",
            accuracy_meters=-1,
        )


def test_manual_location_rejects_accuracy():
    with pytest.raises(ValidationError):
        LocationUpdateRequest(
            latitude=1.3521,
            longitude=103.8198,
            source="manual",
            accuracy_meters=10,
        )


def test_invalid_location_source_is_rejected():
    with pytest.raises(ValidationError):
        LocationUpdateRequest(
            latitude=1.3521,
            longitude=103.8198,
            source="network",
        )


def test_location_response():
    timestamp = datetime.now(timezone.utc)

    response = LocationResponse(
        participant_id="participant-123",
        latitude=1.3521,
        longitude=103.8198,
        source="gps",
        accuracy_meters=8.0,
        updated_at=timestamp,
    )

    assert response.participant_id == "participant-123"
    assert response.source == LocationSource.GPS
    assert response.updated_at == timestamp
