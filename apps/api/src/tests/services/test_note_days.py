"""Dia de uma nota (página do dia do Caderno): funções puras."""

from src.services.notes.days import creation_day, note_day


def test_property_wins():
    assert note_day("note", None, [{"key": "Data", "value": "2026-12-14"}], "2026-12-15") == "2026-12-14"


def test_date_key_alias():
    assert note_day("note", None, [{"key": "date", "value": "2026-12-14"}], "2026-12-15") == "2026-12-14"


def test_invalid_data_property_falls_back():
    for value in ("14/12/2026", "2026-02-30", "domingo"):
        assert note_day("note", None, [{"key": "data", "value": value}], "2026-12-15") == "2026-12-15", value


def test_tcd_uses_tcd_date():
    assert note_day("tcd", "2026-12-10", [{"key": "data", "value": "2026-12-14"}], "2026-12-15") == "2026-12-10"


def test_late_night_note_uses_local_date():
    assert creation_day("2026-12-14", "2026-12-15T02:30:00+00:00") == "2026-12-14"


def test_far_local_date_ignored():
    assert creation_day("2026-11-01", "2026-12-15T02:30:00+00:00") == "2026-12-14"


def test_missing_local_date_uses_sao_paulo():
    assert creation_day(None, "2026-12-15T02:30:00+00:00") == "2026-12-14"


def test_unparseable_created_at_uses_today():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    assert creation_day(None, "não é data") == datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
