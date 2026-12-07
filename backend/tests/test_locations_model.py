
from sqlalchemy import inspect

from app.locations.models import Location


def test_location_uses_correct_table_name():
    assert Location.__tablename__ == "locations"


def test_location_has_expected_columns():
    columns = inspect(Location).columns

    expected_columns = {
        "id",
        "participant_id",
        "latitude",
        "longitude",
        "source",
        "accuracy_meters",
        "updated_at",
    }

    assert expected_columns.issubset(set(columns.keys()))


def test_location_participant_id_is_unique():
    column = inspect(Location).columns["participant_id"]

    assert column.unique is True


def test_location_participant_id_references_participants():
    column = inspect(Location).columns["participant_id"]

    foreign_keys = list(column.foreign_keys)

    assert len(foreign_keys) == 1
    assert foreign_keys[0].target_fullname == "participants.id"
    assert foreign_keys[0].ondelete == "CASCADE"


def test_location_id_is_primary_key():
    column = inspect(Location).columns["id"]

    assert column.primary_key is True
