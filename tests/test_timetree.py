import json
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

import timetree
from timetree import Occurrence, RateLimitError, TimeTreeClient, TimeTreeError, collect, occurrences_on

JST = ZoneInfo("Asia/Tokyo")


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def timed_event(start: datetime, end: datetime, **kw) -> dict:
    return {"all_day": False, "start_at": ms(start), "end_at": ms(end), "start_timezone": "Asia/Tokyo", **kw}


def all_day_event(first: date, last: date, **kw) -> dict:
    # 終日予定は UTC 0 時の値で、end_at は最終日 (その日を含む)
    def utc(d: date) -> datetime:
        return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)

    return {"all_day": True, "start_at": ms(utc(first)), "end_at": ms(utc(last)), **kw}


class TestOccurrencesOn:
    def test_timed_event_on_the_day(self):
        ev = timed_event(datetime(2026, 10, 1, 10, tzinfo=JST), datetime(2026, 10, 1, 11, tzinfo=JST))
        assert occurrences_on(ev, date(2026, 10, 1), JST) == [
            (datetime(2026, 10, 1, 10, tzinfo=JST), datetime(2026, 10, 1, 11, tzinfo=JST))
        ]

    def test_timed_event_on_other_day(self):
        ev = timed_event(datetime(2026, 10, 1, 10, tzinfo=JST), datetime(2026, 10, 1, 11, tzinfo=JST))
        assert occurrences_on(ev, date(2026, 9, 30), JST) == []
        assert occurrences_on(ev, date(2026, 10, 2), JST) == []

    def test_event_ending_at_midnight_is_not_on_next_day(self):
        ev = timed_event(datetime(2026, 10, 1, 23, tzinfo=JST), datetime(2026, 10, 2, 0, tzinfo=JST))
        assert occurrences_on(ev, date(2026, 10, 1), JST)
        assert occurrences_on(ev, date(2026, 10, 2), JST) == []

    def test_overnight_event_is_on_both_days(self):
        ev = timed_event(datetime(2026, 10, 1, 22, tzinfo=JST), datetime(2026, 10, 2, 2, tzinfo=JST))
        assert occurrences_on(ev, date(2026, 10, 1), JST)
        assert occurrences_on(ev, date(2026, 10, 2), JST)

    def test_zero_length_event_at_midnight(self):
        ev = timed_event(datetime(2026, 10, 1, 0, tzinfo=JST), datetime(2026, 10, 1, 0, tzinfo=JST))
        assert occurrences_on(ev, date(2026, 10, 1), JST)
        assert occurrences_on(ev, date(2026, 9, 30), JST) == []

    def test_event_in_other_timezone_is_converted(self):
        utc = ZoneInfo("UTC")
        ev = timed_event(datetime(2026, 10, 1, 16, tzinfo=utc), datetime(2026, 10, 1, 17, tzinfo=utc))
        ev["start_timezone"] = "UTC"
        # UTC 16 時は日本時間の翌日 1 時
        assert occurrences_on(ev, date(2026, 10, 1), JST) == []
        [(s, e)] = occurrences_on(ev, date(2026, 10, 2), JST)
        assert (s.hour, e.hour, s.tzinfo) == (1, 2, JST)

    def test_all_day_event(self):
        ev = all_day_event(date(2026, 10, 1), date(2026, 10, 1))
        [(s, e)] = occurrences_on(ev, date(2026, 10, 1), JST)
        assert (s.date(), e.date()) == (date(2026, 10, 1), date(2026, 10, 1))
        assert occurrences_on(ev, date(2026, 10, 2), JST) == []

    def test_multi_day_all_day_event_includes_last_day(self):
        ev = all_day_event(date(2026, 9, 30), date(2026, 10, 2))
        for d in (date(2026, 9, 30), date(2026, 10, 1), date(2026, 10, 2)):
            assert occurrences_on(ev, d, JST), d
        assert occurrences_on(ev, date(2026, 9, 29), JST) == []
        assert occurrences_on(ev, date(2026, 10, 3), JST) == []

    def test_weekly_recurrence(self):
        # 2026-10-05 は月曜日
        ev = timed_event(
            datetime(2026, 10, 5, 9, tzinfo=JST),
            datetime(2026, 10, 5, 10, tzinfo=JST),
            recurrences=["RRULE:FREQ=WEEKLY;BYDAY=MO"],
        )
        assert occurrences_on(ev, date(2026, 10, 12), JST) == [
            (datetime(2026, 10, 12, 9, tzinfo=JST), datetime(2026, 10, 12, 10, tzinfo=JST))
        ]
        assert occurrences_on(ev, date(2026, 10, 13), JST) == []
        # 開始日より前には展開しない
        assert occurrences_on(ev, date(2026, 9, 28), JST) == []

    def test_recurrence_until_and_exdate_in_utc(self):
        ev = timed_event(
            datetime(2026, 10, 1, 9, tzinfo=JST),
            datetime(2026, 10, 1, 10, tzinfo=JST),
            # UNTIL / EXDATE は UTC (末尾 Z)。日本時間の 10/3 9:00 と 10/5 9:00
            recurrences=["RRULE:FREQ=DAILY;UNTIL=20261005T000000Z", "EXDATE:20261003T000000Z"],
        )
        days = [d for d in range(1, 8) if occurrences_on(ev, date(2026, 10, d), JST)]
        assert days == [1, 2, 4, 5]

    def test_all_day_recurrence(self):
        ev = all_day_event(date(2026, 1, 15), date(2026, 1, 15), recurrences=["RRULE:FREQ=MONTHLY"])
        assert occurrences_on(ev, date(2026, 10, 15), JST)
        assert occurrences_on(ev, date(2026, 10, 16), JST) == []


class TestOccurrenceFormat:
    def base(self, **kw) -> Occurrence:
        values = dict(
            calendar="家族の予定", title="歯医者", all_day=False,
            start="2026-10-01T10:00:00+09:00", end="2026-10-01T11:00:00+09:00",
            location="", note="", url="", category=1, label="",
        )
        values.update(kw)
        return Occurrence(**values)

    def test_timed(self):
        assert self.base(location="駅前歯科").format() == "10:00 - 11:00\t歯医者\t[家族の予定]\t@駅前歯科"

    def test_timed_across_days(self):
        o = self.base(start="2026-10-01T22:00:00+09:00", end="2026-10-02T02:00:00+09:00")
        assert o.format() == "2026-10-01 22:00 - 2026-10-02 02:00\t歯医者\t[家族の予定]"

    def test_all_day(self):
        assert self.base(all_day=True, start="2026-10-01", end="2026-10-01").format() == "終日\t歯医者\t[家族の予定]"

    def test_multi_day_all_day(self):
        o = self.base(title="出張", all_day=True, start="2026-09-30", end="2026-10-02")
        assert o.format() == "終日 2026-09-30 - 2026-10-02\t出張\t[家族の予定]"


class FakeClient:
    def __init__(self, calendars, events, labels=None):
        self._calendars = calendars
        self._events = events
        self._labels = labels or {}

    def calendars(self):
        return self._calendars

    def labels(self, calendar_id):
        return self._labels.get(calendar_id, {})

    def events(self, calendar_id):
        return self._events.get(calendar_id, [])


class TestCollect:
    DAY = date(2026, 10, 1)

    def client(self) -> FakeClient:
        return FakeClient(
            calendars=[
                {"id": 1, "name": "家族の予定", "alias_code": "abc"},
                {"id": 2, "name": "仕事", "alias_code": "xyz"},
            ],
            events={
                1: [
                    timed_event(
                        datetime(2026, 10, 1, 10, tzinfo=JST), datetime(2026, 10, 1, 11, tzinfo=JST),
                        title="歯医者", location="駅前歯科", label_id=10, category=1,
                    ),
                    all_day_event(self.DAY, self.DAY, title="燃えるゴミ", category=1),
                    all_day_event(self.DAY, self.DAY, title="買う物リスト", category=2),
                    timed_event(
                        datetime(2026, 10, 1, 8, tzinfo=JST), datetime(2026, 10, 1, 9, tzinfo=JST),
                        title="削除済み", deactivated_at=1,
                    ),
                ],
                2: [
                    timed_event(
                        datetime(2026, 10, 1, 9, tzinfo=JST), datetime(2026, 10, 1, 9, 30, tzinfo=JST),
                        title="朝会", label_id=20,
                    ),
                ],
            },
            labels={1: {10: "ママ"}},
        )

    def test_collects_and_sorts(self):
        results = collect(self.client(), self.DAY, JST, [])
        assert [o.title for o in results] == ["燃えるゴミ", "買う物リスト", "朝会", "歯医者"]
        dentist = results[-1]
        assert dentist.calendar == "家族の予定"
        assert dentist.label == "ママ"
        assert dentist.location == "駅前歯科"
        assert dentist.start == "2026-10-01T10:00:00+09:00"
        assert results[0].start == results[0].end == "2026-10-01"
        # ラベル名が取得できないものは空文字
        assert results[2].label == ""

    def test_exclude_keep(self):
        results = collect(self.client(), self.DAY, JST, [], exclude_keep=True)
        assert "買う物リスト" not in [o.title for o in results]

    @pytest.mark.parametrize("f", ["仕事", "xyz", "2"])
    def test_calendar_filter(self, f):
        results = collect(self.client(), self.DAY, JST, [f])
        assert [o.title for o in results] == ["朝会"]

    def test_unknown_calendar(self):
        with pytest.raises(TimeTreeError, match="calendar not found"):
            collect(self.client(), self.DAY, JST, ["nope"])


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    @property
    def ok(self):
        return self.status_code < 400

    def json(self):
        return self._payload


class TestClient:
    def test_events_follows_chunks(self, monkeypatch):
        client = TimeTreeClient()
        pages = [
            FakeResponse(payload={"events": [{"id": 1}], "chunk": True, "since": 100}),
            FakeResponse(payload={"events": [{"id": 2}], "chunk": False}),
        ]
        calls = []

        def request(method, url, **kw):
            calls.append(kw.get("params"))
            return pages.pop(0)

        monkeypatch.setattr(client.session, "request", request)
        assert client.events(1) == [{"id": 1}, {"id": 2}]
        assert calls == [{}, {"since": 100}]

    def test_rate_limit(self, monkeypatch):
        client = TimeTreeClient()
        monkeypatch.setattr(client.session, "request", lambda *a, **kw: FakeResponse(429))
        with pytest.raises(RateLimitError):
            client.calendars()

    def test_http_error(self, monkeypatch):
        client = TimeTreeClient()
        monkeypatch.setattr(client.session, "request", lambda *a, **kw: FakeResponse(500, text="boom"))
        with pytest.raises(TimeTreeError, match="HTTP 500: boom"):
            client.calendars()

    def test_calendars_excludes_deactivated(self, monkeypatch):
        client = TimeTreeClient()
        payload = {"calendars": [{"id": 1}, {"id": 2, "deactivated_at": 123}]}
        monkeypatch.setattr(client.session, "request", lambda *a, **kw: FakeResponse(payload=payload))
        assert client.calendars() == [{"id": 1}]

    def test_labels_excludes_unnamed(self, monkeypatch):
        client = TimeTreeClient()
        payload = {"calendar_labels": [{"id": 1, "name": "パパ"}, {"id": 2, "name": ""}, {"id": 3}]}
        monkeypatch.setattr(client.session, "request", lambda *a, **kw: FakeResponse(payload=payload))
        assert client.labels(1) == {1: "パパ"}


class TestSessionCache:
    def test_login_and_save(self, monkeypatch, tmp_path):
        session_file = tmp_path / "cache" / "session.json"
        client = TimeTreeClient()

        def login(username, password):
            client.session.cookies.set("_session_id", "sid", domain="timetreeapp.com")
            client.session.headers["X-CSRF-Token"] = "csrf"

        monkeypatch.setattr(client, "login", login)
        client.login_with_cache("me@example.com", "pw", session_file)

        assert json.loads(session_file.read_text()) == {
            "username": "me@example.com", "session_id": "sid", "csrf_token": "csrf",
        }
        assert session_file.stat().st_mode & 0o777 == 0o600

    def test_reuse_valid_session(self, monkeypatch, tmp_path):
        session_file = tmp_path / "session.json"
        session_file.write_text(json.dumps({"username": "me@example.com", "session_id": "sid", "csrf_token": "csrf"}))
        client = TimeTreeClient()
        monkeypatch.setattr(client.session, "get", lambda *a, **kw: FakeResponse(200))
        monkeypatch.setattr(client, "login", lambda *a: pytest.fail("must not log in"))

        client.login_with_cache("me@example.com", "pw", session_file)
        assert client.session.headers["X-CSRF-Token"] == "csrf"
        assert client.session.cookies.get("_session_id") == "sid"

    @pytest.mark.parametrize(
        "saved, status",
        [
            ({"username": "other@example.com", "session_id": "sid"}, 200),  # 別ユーザー
            ({"username": "me@example.com", "session_id": "sid"}, 401),  # 期限切れ
            (None, 200),  # ファイルなし
        ],
    )
    def test_login_when_session_unusable(self, monkeypatch, tmp_path, saved, status):
        session_file = tmp_path / "session.json"
        if saved is not None:
            session_file.write_text(json.dumps(saved))
        client = TimeTreeClient()
        monkeypatch.setattr(client.session, "get", lambda *a, **kw: FakeResponse(status))
        logins = []

        def login(username, password):
            logins.append(username)
            client.session.cookies.set("_session_id", "new", domain="timetreeapp.com")

        monkeypatch.setattr(client, "login", login)
        client.login_with_cache("me@example.com", "pw", session_file)
        assert logins == ["me@example.com"]
        assert json.loads(session_file.read_text())["session_id"] == "new"

    def test_rate_limited_while_restoring(self, monkeypatch, tmp_path):
        session_file = tmp_path / "session.json"
        session_file.write_text(json.dumps({"username": "me@example.com", "session_id": "sid"}))
        client = TimeTreeClient()
        monkeypatch.setattr(client.session, "get", lambda *a, **kw: FakeResponse(429))
        with pytest.raises(RateLimitError):
            client.login_with_cache("me@example.com", "pw", session_file)


class TestLogin:
    def test_login_sends_csrf_token(self, monkeypatch):
        client = TimeTreeClient()
        calls = []

        def request(method, url, **kw):
            calls.append((method, url, kw.get("json")))
            if method == "GET":
                return FakeResponse(text='<meta name="csrf-token" content="tok123">')
            return FakeResponse(payload={})

        monkeypatch.setattr(client.session, "request", request)
        client.login("me@example.com", "pw")
        assert client.session.headers["X-CSRF-Token"] == "tok123"
        method, url, body = calls[1]
        assert (method, url) == ("PUT", timetree.BASE_URL + "/api/v1/auth/email/signin")
        assert body["uid"] == "me@example.com" and body["password"] == "pw"

    def test_login_without_csrf_token(self, monkeypatch):
        client = TimeTreeClient()
        monkeypatch.setattr(client.session, "request", lambda *a, **kw: FakeResponse(text="<html></html>"))
        with pytest.raises(TimeTreeError, match="CSRF token not found"):
            client.login("me@example.com", "pw")


def test_fetch_requires_credentials(monkeypatch):
    monkeypatch.delenv("TIMETREE_USERNAME", raising=False)
    monkeypatch.delenv("TIMETREE_PASSWORD", raising=False)
    args = type("Args", (), {"tz": "Asia/Tokyo", "date": "2026-10-01"})()
    with pytest.raises(TimeTreeError, match="must be set"):
        timetree.fetch(args)
