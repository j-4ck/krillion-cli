"""Play the Krillion daily dive (https://krillion.io) in the terminal."""

import asyncio
import math
import time
import uuid
from dataclasses import dataclass

import requests
from prompt_toolkit import PromptSession, prompt

BASE_URL = "https://krillion.io"
ANSWER_SECONDS = 25


@dataclass
class Prompt:
    id: str
    text: str


@dataclass
class SubmitResult:
    accepted: bool
    tier: str | None = None
    score: int = 0
    answer: str | None = None
    receipt: str | None = None
    correction: str | None = None
    reason: str | None = None


@dataclass
class RoundResult:
    prompt: Prompt
    answer: str | None = None
    tier: str | None = None
    score: int = 0
    receipt: str | None = None


class KrillionDaily:
    def __init__(self) -> None:
        self.player_id: str = str(uuid.uuid4())
        self.run_id: str = str(uuid.uuid4())
        self.date: str = ""
        self.day_number: int = 0
        self.prompts: list[Prompt] = []
        self.results: list[RoundResult] = []
        self.session: requests.Session = requests.Session()
        self.session.headers["User-Agent"] = "krillion-cli"

    def run(self) -> None:
        self._load_daily_questions()
        print(f"Krillion daily dive #{self.day_number} ({self.date})\n")

        for number, question in enumerate(self.prompts, start=1):
            prompt(f"Question {number}/{len(self.prompts)}: press Enter to start")
            self.results.append(self._play_round(question))

        total = sum(result.score for result in self.results)
        print(f"\nTotal: {total}")

        ranking = self._complete()
        if "betterThan" in ranking:
            print(f"Better than: {ranking['betterThan']}")

    def _load_daily_questions(self) -> None:
        response = self.session.get(f"{BASE_URL}/api/today", timeout=8)
        response.raise_for_status()
        today = response.json()

        self.date = today["date"]
        self.day_number = today["dayNumber"]
        self.prompts = [Prompt(p["id"], p["text"]) for p in today["prompts"]]

    def _play_round(self, question: Prompt) -> RoundResult:
        print(f"\n{question.text}")
        deadline = time.monotonic() + ANSWER_SECONDS

        while True:
            answer = self._timed_input(deadline)
            if answer is None:
                print("  Out of time.")
                return RoundResult(question)
            if not answer:
                continue

            result = self._submit_answer(question.id, answer)
            if result.accepted:
                print(f"  {result.answer}: {result.tier} (+{result.score})")
                return RoundResult(question, result.answer, result.tier, result.score, result.receipt)
            if result.correction:
                print(f"  Did you mean '{result.correction}'? Type it to submit.")
            else:
                print(f"  {result.reason}, try again.")

    def _submit_answer(self, prompt_id: str, answer: str) -> SubmitResult:
        response = self.session.post(f"{BASE_URL}/api/submit", timeout=8, json={
            "date": self.date,
            "promptId": prompt_id,
            "answer": answer,
            "previewCorrection": True,
            "playerId": self.player_id,
            "runId": self.run_id,
        })
        response.raise_for_status()
        data = response.json()

        reason = data.get("rejectionReason") or "Not accepted"
        if data.get("checkSpelling"):
            reason = "Check your spelling"

        return SubmitResult(
            accepted=bool(data.get("accepted") and data.get("tier")),
            tier=data.get("tier"),
            score=data.get("score", 0),
            answer=data.get("answer") or answer,
            receipt=data.get("receipt"),
            correction=data.get("correction"),
            reason=reason,
        )

    def _complete(self) -> dict:
        # A missed question still needs a receipt for the run to count.
        # Submitting an empty answer gets a zero-score one, which is what the site does.
        for result in self.results:
            if result.receipt is None:
                result.receipt = self._submit_answer(result.prompt.id, "").receipt

        receipts = [result.receipt for result in self.results]
        body = {
            "date": self.date,
            "playerId": self.player_id,
            "score": sum(result.score for result in self.results),
            "record": all(receipts),
        }
        if body["record"]:
            body["runId"] = self.run_id
            body["receipts"] = receipts

        response = self.session.post(f"{BASE_URL}/api/today/complete", json=body, timeout=8)
        response.raise_for_status()
        return response.json()

    @staticmethod
    def _timed_input(deadline: float) -> str | None:
        """Ask for an answer with a live countdown. Returns None if time runs out."""
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None

        def countdown() -> str:
            seconds_left = math.ceil(max(0, deadline - time.monotonic()))
            return f"[{seconds_left:>2}s] > "

        # The prompt is redrawn every 0.2 seconds, so the countdown ticks in place.
        session = PromptSession()
        ask = session.prompt_async(countdown, refresh_interval=0.2)
        try:
            answer = asyncio.run(asyncio.wait_for(ask, timeout=remaining))
        except TimeoutError:
            return None
        return answer.strip()


if __name__ == "__main__":
    KrillionDaily().run()
