"""Data structures for the Krillion daily dive."""

from dataclasses import dataclass
from typing import NamedTuple


class Tier(NamedTuple):
    emoji: str
    name: str
    blurb: str


# Copied from the site's own tier table.
TIERS = {
    "plankton": Tier("🫧", "Plankton", "The answer everyone blurts out."),
    "tooclever": Tier(
        "🤡", "Too Clever", "A famously “obscure” pick. Everyone reaches for it."
    ),
    "schooler": Tier("🐟", "Schooler", "Solid — swims with the school."),
    "rare": Tier("🦑", "Rare", "Genuinely uncommon. Nice pull."),
    "deepcut": Tier("🏮", "Deep Cut", "True obscurity. Few go this deep."),
    "krillion": Tier("🌟", "One in a Krillion", "The designated gem. Trench floor."),
}
MISS = Tier("⬛", "Miss", "The clock beat you to it.")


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
    quip: str | None = None


@dataclass
class RoundResult:
    prompt: Prompt
    answer: str | None = None
    tier: str | None = None
    score: int = 0
    receipt: str | None = None
