import time
from typing import Any

import pytest

from krillion import KrillionDaily
from schemas import MISS, TIERS, Prompt, RoundResult


class FakeResponse:
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data

    def raise_for_status(self) -> None:
        pass

    def json(self) -> dict[str, Any]:
        return self.data


class FakeSession:
    """Stands in for requests.Session: replies with canned data and records what was sent."""

    def __init__(self, replies: list[dict[str, Any]]) -> None:
        self.replies = replies
        self.sent: list[dict[str, Any]] = []

    def get(self, url: str, **kwargs: Any) -> FakeResponse:
        return FakeResponse(self.replies.pop(0))

    def post(self, url: str, json: dict[str, Any], **kwargs: Any) -> FakeResponse:
        self.sent.append({"url": url, "body": json})
        return FakeResponse(self.replies.pop(0))


def make_game(replies: list[dict[str, Any]]) -> tuple[KrillionDaily, FakeSession]:
    game = KrillionDaily()
    session = FakeSession(replies)
    game.session = session  # type: ignore[assignment]
    game.date = "2026-12-18"
    return game, session


def test_load_daily_questions() -> None:
    game, _ = make_game(
        [
            {
                "date": "2026-12-18",
                "dayNumber": 156,
                "prompts": [
                    {"id": "p1", "text": "Name a fruit"},
                    {"id": "p2", "text": "Name a city"},
                ],
            }
        ]
    )

    game._load_daily_questions()

    assert game.day_number == 156
    assert game.prompts == [Prompt("p1", "Name a fruit"), Prompt("p2", "Name a city")]


def test_submit_accepted_answer() -> None:
    game, session = make_game(
        [
            {
                "accepted": True,
                "tier": "rare",
                "score": 60,
                "answer": "Lime",
                "receipt": "abc",
            }
        ]
    )

    result = game._submit_answer("p1", "lime")

    assert result.accepted
    assert result.tier == "rare"
    assert result.score == 60
    assert result.answer == "Lime"
    assert session.sent[0]["body"]["answer"] == "lime"


def test_submit_rejected_answer() -> None:
    game, _ = make_game([{"accepted": False, "rejectionReason": "Not a fruit."}])

    result = game._submit_answer("p1", "carrot")

    assert not result.accepted
    assert result.reason == "Not a fruit."


def test_submit_spelling_mistake() -> None:
    game, _ = make_game([{"accepted": False, "checkSpelling": True}])

    result = game._submit_answer("p1", "banan")

    assert result.reason == "Check your spelling"


def test_play_round_retries_until_accepted() -> None:
    game, _ = make_game(
        [
            {"accepted": False, "rejectionReason": "Not a fruit."},
            {
                "accepted": True,
                "tier": "schooler",
                "score": 30,
                "answer": "Banana",
                "receipt": "abc",
            },
        ]
    )
    answers = iter(["carrot", "banana"])
    game._timed_input = lambda deadline, suggestion="": next(answers)  # type: ignore[method-assign]

    result = game._play_round(Prompt("p1", "Name a fruit"))

    assert result.answer == "Banana"
    assert result.score == 30


def test_play_round_out_of_time() -> None:
    game, _ = make_game([])
    game._timed_input = lambda deadline, suggestion="": None  # type: ignore[method-assign]

    result = game._play_round(Prompt("p1", "Name a fruit"))

    assert result.score == 0
    assert result.receipt is None


def test_complete_fills_in_missing_receipts() -> None:
    game, session = make_game(
        [
            {
                "accepted": False,
                "receipt": "zero",
            },  # the empty answer for the missed question
            {"betterThan": 0.65},
        ]
    )
    game.results = [
        RoundResult(Prompt("p1", "Name a fruit"), "Lime", "rare", 60, "abc"),
        RoundResult(Prompt("p2", "Name a city")),
    ]

    ranking = game._complete()

    complete_body = session.sent[-1]["body"]
    assert complete_body["record"] is True
    assert complete_body["receipts"] == ["abc", "zero"]
    assert complete_body["score"] == 60
    assert ranking == {"betterThan": 0.65}


def test_tier_lookup() -> None:
    assert KrillionDaily._tier("rare") == TIERS["rare"]
    assert KrillionDaily._tier(None) == MISS
    assert KrillionDaily._tier("something new") == MISS


def test_distribution_marks_your_bucket(capsys: pytest.CaptureFixture[str]) -> None:
    game, _ = make_game([])
    game.results = [RoundResult(Prompt("p1", "Name a fruit"), score=330)]
    counts = [0] * 20
    counts[8] = 10
    counts[9] = 5

    game._print_distribution(counts)

    output = capsys.readouterr().out
    assert "315–349" in output
    assert "◀ you (330)" in output
    assert "0–34" not in output  # empty buckets at the edges are skipped


def test_timed_input_returns_none_after_deadline() -> None:
    assert KrillionDaily._timed_input(time.monotonic() - 1) is None
