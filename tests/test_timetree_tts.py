import sys
from datetime import date

import pytest

import timetree_tts
from timetree import Occurrence
from timetree_tts import apply_yomi, build_script, load_yomi

DAY = date(2026, 10, 9)  # 金曜日


def occ(title, start, end, all_day=False, location="", label="") -> Occurrence:
    return Occurrence(
        calendar="家族の予定", title=title, all_day=all_day, start=start, end=end,
        location=location, note="", url="", category=1, label=label,
    )


class TestYomi:
    def test_longest_match_first(self):
        yomi = {"上野": "うえの", "上野駅": "うえのえき"}
        assert apply_yomi("上野駅で上野さん", yomi) == "うえのえきでうえのさん"

    def test_replacement_is_not_replaced_again(self):
        assert apply_yomi("AB", {"A": "B", "B": "C"}) == "BC"

    def test_empty(self):
        assert apply_yomi("上野", {}) == "上野"
        assert apply_yomi("", {"上野": "うえの"}) == ""

    def test_load(self, tmp_path):
        path = tmp_path / "yomi.toml"
        path.write_text('"上野" = "うえの"\n"PTA" = "ピーティーエー"\n', encoding="utf-8")
        assert load_yomi(path) == {"上野": "うえの", "PTA": "ピーティーエー"}

    def test_load_rejects_non_string(self, tmp_path):
        path = tmp_path / "yomi.toml"
        path.write_text('"上野" = 1\n', encoding="utf-8")
        with pytest.raises(ValueError, match="上野"):
            load_yomi(path)


class TestBuildScript:
    def test_readme_example(self):
        occurrences = [
            occ("燃えるゴミ", "2026-10-09", "2026-10-09", all_day=True, label="家族"),
            occ("出張", "2026-10-08", "2026-10-10", all_day=True, label="パパ"),
            occ("歯医者", "2026-10-09T10:00:00+09:00", "2026-10-09T11:30:00+09:00", location="駅前歯科", label="ママ"),
        ]
        assert build_script(DAY, occurrences, today=DAY) == (
            "タイムツリーです。10月9日、金曜日。今日の予定は3件です。\n"
            "終日、家族、燃えるゴミ。\n"
            "10月8日から10月10日まで、パパ、出張。\n"
            "10時から11時30分まで、ママ、歯医者、場所は駅前歯科。\n"
            "以上です。"
        )

    def test_no_events(self):
        assert build_script(DAY, [], today=DAY) == "タイムツリーです。10月9日、金曜日。今日の予定はありません。"

    def test_tomorrow_and_other_days(self):
        assert "明日の予定はありません" in build_script(DAY, [], today=date(2026, 10, 8))
        assert "この日の予定はありません" in build_script(DAY, [], today=date(2026, 10, 1))

    def test_timed_event_across_days_reads_dates(self):
        o = occ("夜勤", "2026-10-09T22:00:00+09:00", "2026-10-10T06:00:00+09:00")
        assert "22時から10月10日6時まで、夜勤。" in build_script(DAY, [o], today=DAY)

    def test_zero_length_event(self):
        o = occ("ゴミ出し", "2026-10-09T08:00:00+09:00", "2026-10-09T08:00:00+09:00")
        assert "8時から、ゴミ出し。" in build_script(DAY, [o], today=DAY)

    def test_yomi_applies_to_label_title_and_location(self):
        o = occ("上野で買い物", "2026-10-09", "2026-10-09", all_day=True, location="上野駅", label="母")
        script = build_script(DAY, [o], today=DAY, yomi={"上野": "うえの", "上野駅": "うえのえき", "母": "はは"})
        assert "終日、はは、うえので買い物、場所はうえのえき。" in script


class FakeAPIError(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


class FakeGenai:
    """google.genai.Client の代わり。作られたクライアントの引数を記録する。"""

    def __init__(self, vertexai=False):
        self.default_vertexai = vertexai
        self.created = []

    def Client(self, **kw):  # noqa: N802
        self.created.append(kw)
        return type("FakeClient", (), {"vertexai": kw.get("vertexai", self.default_vertexai)})()


@pytest.fixture
def fake_genai(monkeypatch):
    from google import genai

    fake = FakeGenai()
    monkeypatch.setattr(genai, "Client", fake.Client)
    return fake


class TestSynthesize:
    def test_gemini(self, monkeypatch, fake_genai):
        monkeypatch.setattr(timetree_tts, "_synthesize_gemini", lambda client, *a: b"gemini")
        monkeypatch.setattr(timetree_tts, "_synthesize_vertex", lambda client, *a: pytest.fail("must not use Vertex AI"))
        assert timetree_tts.synthesize("text", "model", "Kore", "", "audio/wav") == b"gemini"

    def test_vertex_when_configured(self, monkeypatch, fake_genai):
        fake_genai.default_vertexai = True
        monkeypatch.setattr(timetree_tts, "_synthesize_gemini", lambda client, *a: pytest.fail("must not use Gemini API"))
        monkeypatch.setattr(timetree_tts, "_synthesize_vertex", lambda client, *a: b"vertex")
        assert timetree_tts.synthesize("text", "model", "Kore", "", "audio/wav") == b"vertex"

    @pytest.mark.parametrize("status", [402, 429])
    def test_fallback_to_vertex(self, monkeypatch, fake_genai, capsys, status):
        monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "my-project")
        monkeypatch.delenv("GOOGLE_CLOUD_LOCATION", raising=False)

        def gemini(client, *a):
            raise FakeAPIError(status)

        monkeypatch.setattr(timetree_tts, "_synthesize_gemini", gemini)
        monkeypatch.setattr(timetree_tts, "_synthesize_vertex", lambda client, *a: b"vertex")
        assert timetree_tts.synthesize("text", "model", "Kore", "", "audio/wav") == b"vertex"
        assert fake_genai.created[-1] == {"vertexai": True, "project": "my-project", "location": "global"}
        assert "falling back to Vertex AI" in capsys.readouterr().err

    def test_no_fallback_without_project(self, monkeypatch, fake_genai):
        monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)

        def gemini(client, *a):
            raise FakeAPIError(429)

        monkeypatch.setattr(timetree_tts, "_synthesize_gemini", gemini)
        with pytest.raises(FakeAPIError):
            timetree_tts.synthesize("text", "model", "Kore", "", "audio/wav")

    def test_no_fallback_for_other_errors(self, monkeypatch, fake_genai):
        monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "my-project")

        def gemini(client, *a):
            raise FakeAPIError(400)

        monkeypatch.setattr(timetree_tts, "_synthesize_gemini", gemini)
        with pytest.raises(FakeAPIError):
            timetree_tts.synthesize("text", "model", "Kore", "", "audio/wav")

    def test_vertex_rejects_mp3(self):
        with pytest.raises(ValueError, match=".wav"):
            timetree_tts._synthesize_vertex(None, "text", "model", "Kore", "", "audio/mp3")


class TestMain:
    def run(self, monkeypatch, *argv):
        monkeypatch.setattr(sys, "argv", ["timetree-tts", *argv])
        return timetree_tts.main()

    def test_text_only(self, monkeypatch, tmp_path, capsys):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        events = [occ("歯医者", "2026-10-09T10:00:00+09:00", "2026-10-09T11:00:00+09:00")]
        monkeypatch.setattr(timetree_tts, "fetch", lambda args: (DAY, events))
        assert self.run(monkeypatch, "2026-10-09", "--text-only") == 0
        assert "10時から11時まで、歯医者。" in capsys.readouterr().out

    def test_writes_audio(self, monkeypatch, tmp_path):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        monkeypatch.setattr(timetree_tts, "fetch", lambda args: (DAY, []))
        calls = []

        def synthesize(text, model, voice, style, mime_type):
            calls.append((model, voice, mime_type))
            return b"audio"

        monkeypatch.setattr(timetree_tts, "synthesize", synthesize)
        out = tmp_path / "out.mp3"
        assert self.run(monkeypatch, "-o", str(out), "-m", "flash-lite") == 0
        assert out.read_bytes() == b"audio"
        assert calls == [("gemini-3.8-flash-lite-tts", "Kore", "audio/mp3")]

    def test_unsupported_extension(self, monkeypatch):
        with pytest.raises(SystemExit):
            self.run(monkeypatch, "-o", "out.ogg")

    def test_missing_yomi_file(self, monkeypatch, tmp_path, capsys):
        monkeypatch.setattr(timetree_tts, "fetch", lambda args: pytest.fail("must not fetch"))
        assert self.run(monkeypatch, "--text-only", "--yomi-file", str(tmp_path / "nope.toml")) == 1
        assert "failed to load yomi file" in capsys.readouterr().err
