"""Find the quality number that makes the smallest picture whose loss does not show.

The encoder takes one number (CRF for x265, CQ for NVENC): the higher it is,
the smaller the file and the lower its score. The search looks for the highest
number that still scores what is asked, trying as few numbers as it can,
because every try means encoding and scoring pieces of the film.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

# Score lost for each point the quality number goes up, used until two tries
# tell how steep this film really is.
_USUAL_SLOPE = 0.8
# The furthest a guess goes from what has been measured.
_LONGEST_JUMP = 6.0


@dataclass(frozen=True)
class Probe:
    """What one try gave."""
    quality: float  # the number given to the encoder: the higher, the smaller the file
    margin: float  # how far the picture is above what is asked; under 0 the loss shows
    ratio: float  # size of the encoded picture against the source's


@dataclass(frozen=True)
class Found:
    best: Probe | None
    tries: tuple = ()
    why: str = ""  # why there is no best: "unreachable" or "too_big"


def search(measure: Callable[[float], Probe], low: float, high: float, start: float,
           step: float = 1.0, tries: int = 6, worth: float = 1.0) -> Found:
    """The highest quality number between `low` and `high` whose loss does not show.

    A picture that shows its loss and is already `worth` or more of the source
    ends the search: a lower number would only make it bigger.
    """
    seen: list[Probe] = []
    quality = low + round((min(high, max(low, start)) - low) / step) * step
    while len(seen) < tries:
        probe = measure(quality)
        seen.append(probe)
        if probe.margin < 0 and probe.ratio >= worth:
            return Found(None, tuple(seen), "too_big")
        quality = _next(seen, low, high, step)
        if quality is None:
            break
    good = [probe for probe in seen if probe.margin >= 0]
    if not good:
        return Found(None, tuple(seen), "unreachable")
    return Found(max(good, key=_quality), tuple(seen))


def _quality(probe: Probe) -> float:
    return probe.quality


def _next(seen: list[Probe], low: float, high: float, step: float) -> float | None:
    """The next number worth trying, or None when the answer is known."""
    good = sorted((probe for probe in seen if probe.margin >= 0), key=_quality)
    bad = sorted((probe for probe in seen if probe.margin < 0), key=_quality)
    if good and bad:
        best, worst = good[-1], bad[0]
        gap = worst.quality - best.quality
        if gap <= step:
            return None
        crossing = best.quality + gap * best.margin / (best.margin - worst.margin)
        guess = best.quality + math.floor((crossing - best.quality) / step) * step
        return min(worst.quality - step, max(best.quality + step, guess))
    if good:
        best = good[-1]
        if best.quality >= high:
            return None
        jump = math.floor(best.margin / _slope(good[-2:]) / step) * step
        if jump < step and _measured(good[-2:]):
            # Two tries tell how steep this film is, and by them the next number
            # would already show: not worth encoding the pieces again to see it.
            # A score falls faster the higher the number, so the guess errs on
            # the side of stopping a number early, never late.
            return None
        return min(high, best.quality + min(_LONGEST_JUMP, max(step, jump)))
    worst = bad[0]
    if worst.quality <= low:
        return None
    jump = math.ceil(-worst.margin / _slope(bad[:2]) / step) * step
    return max(low, worst.quality - min(_LONGEST_JUMP, max(step, jump)))


def _slope(nearest: list[Probe]) -> float:
    """Score lost per point between the two tries nearest to what is unknown."""
    if _measured(nearest):
        one, other = nearest
        return (one.margin - other.margin) / (other.quality - one.quality)
    return _USUAL_SLOPE


def _measured(nearest: list[Probe]) -> bool:
    """Whether two tries tell how steep the film is: the higher number scored less."""
    return len(nearest) == 2 and nearest[0].margin > nearest[1].margin
