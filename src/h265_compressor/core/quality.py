"""How much a new picture looks like its source, in VMAF points.

VMAF scores each frame from 0 to 100 the way people score what they see.
Around 95 most people cannot tell a picture from its source on a television.
The average is not enough: a film can average 97 and still have a scene
that falls apart, so the worst frames are looked at on their own.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class Score:
    mean: float
    low: float  # the mean of the worst frame in each hundred
    worst: float
    frames: int


@dataclass(frozen=True)
class Target:
    """What a new picture must score to be taken for the source."""
    mean: float
    low: float

    def margin(self, score: Score) -> float:
        """How far above what is asked the score is; under 0 it falls short."""
        return min(score.mean - self.mean, score.low - self.low)

    def for_the_whole_film(self) -> "Target":
        """What the finished film must score.

        The number was chosen on a few pieces, and a whole film always has
        moments harder than them, so it is given a little room. Under this,
        the new file is thrown away.
        """
        return Target(self.mean - 0.5, self.low - 4.0)


# The levels a person chooses from. Measured on this library, 97 is out of
# reach for most sources even with files bigger than the original: the fine
# noise of a film is never rebuilt exactly, and nobody sees the difference.
TARGETS = {
    "max": Target(mean=96.0, low=91.0),
    "transparent": Target(mean=95.0, low=89.0),
    "saving": Target(mean=93.0, low=86.0),
}


def frames_of(told: dict) -> list[float]:
    """The score of every frame in a log written by libvmaf."""
    try:
        frames = [float(frame["metrics"]["vmaf"]) for frame in told["frames"]]
    except (KeyError, TypeError, ValueError):
        frames = []
    if not frames:
        raise ValueError("the log has no scores")
    return frames


def pool(frames: Sequence[float]) -> Score:
    """One score for a run of frames."""
    if not frames:
        raise ValueError("no frames to score")
    ordered = sorted(frames)
    lowest = ordered[:max(1, len(ordered) // 100)]
    return Score(mean=sum(ordered) / len(ordered), low=sum(lowest) / len(lowest),
                 worst=ordered[0], frames=len(ordered))
