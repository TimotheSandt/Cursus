import logging

import pytest
from sqlalchemy import create_engine

from app.db import database_is_up


def test_database_is_up_with_reachable_database() -> None:
    assert database_is_up(create_engine("sqlite://")) is True


def test_database_is_up_logs_and_returns_false_when_unreachable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    engine = create_engine("sqlite:////dossier/inexistant/base.db")

    with caplog.at_level(logging.WARNING):
        assert database_is_up(engine) is False

    assert "injoignable" in caplog.text
