import logging

import mankkoo.database as db


def test_database_password_is_not_logged_when_a_connection_is_opened(
    monkeypatch, mocker, caplog
):
    # a value that cannot show up in a log by chance, unlike the testcontainer's "test"
    monkeypatch.setenv("DB_PASSWORD", "a-password-that-must-stay-secret")
    mocker.patch("psycopg2.connect")
    caplog.set_level(logging.DEBUG)

    db.get_connection()

    assert "a-password-that-must-stay-secret" not in caplog.text
