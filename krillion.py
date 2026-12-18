"""Play the Krillion daily dive (https://krillion.io) in the terminal."""

import asyncio
import math
import sys
import time
import uuid
from typing import Any

import requests
from prompt_toolkit import PromptSession, prompt

from schemas import MISS, TIERS, Prompt, RoundResult, SubmitResult, Tier

BASE_URL = "https://krillion.io"
ANSWER_SECONDS = 25
MAX_SCORE = 700  # 7 questions, 100 points each at best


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
        print(f"🦐 Krillion daily dive #{self.day_number} ({self.date})")
        print(
            f"{len(self.prompts)} questions, {ANSWER_SECONDS}s each. Rarer answers score more.\n"
        )

        for number, question in enumerate(self.prompts, start=1):
            prompt(f"Question {number}/{len(self.prompts)}: press Enter to start")
            self.results.append(self._play_round(question))
            print()

        self._print_summary()
        self._print_ranking(self._complete())
        print(f"\nShare your results:\n\n{self._share_text()}")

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
        suggestion = ""

        while True:
            answer = self._timed_input(deadline, suggestion)
            if answer is None:
                print(f"  ⏱  {MISS.blurb}")
                return RoundResult(question)
            if not answer:
                continue

            result = self._submit_answer(question.id, answer)
            if result.accepted:
                tier = self._tier(result.tier)
                print(f"  {tier.emoji}  {result.answer}: {tier.name} (+{result.score})")
                print(f"     {result.quip or tier.blurb}")
                return RoundResult(
                    question, result.answer, result.tier, result.score, result.receipt
                )
            if result.correction:
                print(
                    f"  Did you mean '{result.correction}'? Press Enter to submit it."
                )
                suggestion = result.correction
            else:
                print(f"  {result.reason}, try again.")
                suggestion = ""

    def _submit_answer(self, prompt_id: str, answer: str) -> SubmitResult:
        response = self.session.post(
            f"{BASE_URL}/api/submit",
            timeout=8,
            json={
                "date": self.date,
                "promptId": prompt_id,
                "answer": answer,
                "previewCorrection": True,
                "playerId": self.player_id,
                "runId": self.run_id,
            },
        )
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
            quip=data.get("quip"),
        )

    def _complete(self) -> dict[str, Any]:
        # A missed question still needs a receipt for the run to count.
        # Submitting an empty answer gets a zero-score one, which is what the site does.
        for result in self.results:
            if result.receipt is None:
                result.receipt = self._submit_answer(result.prompt.id, "").receipt

        receipts = [result.receipt for result in self.results]
        body: dict[str, Any] = {
            "date": self.date,
            "playerId": self.player_id,
            "score": sum(result.score for result in self.results),
            "record": all(receipts),
        }
        if body["record"]:
            body["runId"] = self.run_id
            body["receipts"] = receipts

        response = self.session.post(
            f"{BASE_URL}/api/today/complete", json=body, timeout=8
        )
        response.raise_for_status()
        ranking: dict[str, Any] = response.json()
        return ranking

    @staticmethod
    def _tier(name: str | None) -> Tier:
        if name is None:
            return MISS
        return TIERS.get(name, MISS)

    def _print_summary(self) -> None:
        print("\n" + "═" * 44)
        for result in self.results:
            tier = self._tier(result.tier)
            print(f"  {tier.emoji}  {result.answer or '—':<32} {result.score:>3}")
        print("═" * 44)
        print(f"  Total: {sum(result.score for result in self.results)}")

    def _print_ranking(self, ranking: dict[str, Any]) -> None:
        better_than = ranking.get("betterThan")
        if better_than is None:
            print("  Ranking unavailable.")
            return

        # Not sure yet whether the server sends 0.73 or 73, so handle both.
        percent = better_than * 100 if better_than <= 1 else better_than
        print(f"  Better than {percent:.0f}% of divers today.")

        distribution = ranking.get("dist")
        if distribution:
            self._print_distribution(distribution)

    def _print_distribution(self, counts: list[int]) -> None:
        """Draw today's scores as a bar chart, with your score marked.

        The server splits 0-700 into equal buckets (20 of them, so 35 points each)
        and sends how many players landed in each one.
        """
        score = sum(result.score for result in self.results)
        bucket_size = MAX_SCORE / len(counts)
        your_bucket = min(int(score // bucket_size), len(counts) - 1)

        # Skip the empty buckets at either end, but always keep yours.
        filled = [i for i, count in enumerate(counts) if count] + [your_bucket]
        first, last = min(filled), max(filled)
        biggest = max(counts) or 1

        print("\n  Score distribution (today's divers):")
        for bucket in range(first, last + 1):
            low = round(bucket * bucket_size)
            high = round((bucket + 1) * bucket_size) - 1
            if bucket == len(counts) - 1:
                high = MAX_SCORE

            bar = "█" * round(30 * counts[bucket] / biggest)
            marker = f"  ◀ you ({score})" if bucket == your_bucket else ""
            print(f"  {low:>3}–{high:<3} {bar}{marker}")

    def _share_text(self) -> str:
        """The same text the site copies when you share your results."""
        score = sum(result.score for result in self.results)
        emojis = "".join(self._tier(result.tier).emoji for result in self.results)
        return f"Krillion #{self.day_number} 🦐\n{score}\n\n{emojis}"

    @staticmethod
    def _timed_input(deadline: float, suggestion: str = "") -> str | None:
        """Ask for an answer with a live countdown. Returns None if time runs out.

        A suggestion is pre-filled in the input, ready to submit or edit.
        """
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None

        def countdown() -> str:
            seconds_left = math.ceil(max(0, deadline - time.monotonic()))
            return f"[{seconds_left:>2}s] > "

        # The prompt is redrawn every 0.2 seconds, so the countdown ticks in place.
        session: PromptSession[str] = PromptSession()
        ask = session.prompt_async(countdown, default=suggestion, refresh_interval=0.2)
        try:
            answer = asyncio.run(asyncio.wait_for(ask, timeout=remaining))
        except TimeoutError:
            return None
        return answer.strip()


if __name__ == "__main__":
    try:
        KrillionDaily().run()
    except (KeyboardInterrupt, EOFError):
        print("\nBye 👋")
        sys.exit(130)
