import unittest

from h265_compressor.core import quality
from h265_compressor.core.quality import Score, Target


def log(*scores: float) -> dict:
    """What libvmaf writes for frames with these scores."""
    return {"version": "f85a8536", "fps": 86.19,
            "frames": [{"frameNum": n, "metrics": {"integer_adm2": 0.97, "vmaf": score}}
                       for n, score in enumerate(scores)],
            "pooled_metrics": {"vmaf": {"min": 1, "max": 2, "mean": 3, "harmonic_mean": 4}}}


class ReadingTheScoreOfEachFrame(unittest.TestCase):
    def test_every_frame_in_its_order(self):
        self.assertEqual(quality.frames_of(log(97.5, 80.25, 100.0)), [97.5, 80.25, 100.0])

    def test_a_log_without_frames_is_no_score(self):
        for told in ({}, {"frames": []}, {"frames": [{"frameNum": 0, "metrics": {}}]}, []):
            with self.subTest(told):
                with self.assertRaises(ValueError):
                    quality.frames_of(told)


class TheScoreOfAPicture(unittest.TestCase):
    def test_the_mean_the_worst_frame_and_how_many(self):
        score = quality.pool([90.0, 100.0, 95.0, 97.0])

        self.assertEqual((score.mean, score.worst, score.frames), (95.5, 90.0, 4))

    def test_the_low_is_the_mean_of_the_worst_frame_in_each_hundred(self):
        frames = [99.0] * 297 + [60.0, 70.0, 80.0]

        self.assertEqual(quality.pool(frames).low, 70.0)

    def test_with_few_frames_the_low_is_the_worst(self):
        self.assertEqual(quality.pool([99.0, 91.0, 95.0]).low, 91.0)

    def test_no_frames_is_no_score(self):
        with self.assertRaises(ValueError):
            quality.pool([])


class WhatIsAsked(unittest.TestCase):
    def test_the_margin_is_what_the_weaker_side_leaves(self):
        target = Target(mean=95.0, low=89.0)

        self.assertAlmostEqual(target.margin(Score(96.0, 93.0, 90.0, 100)), 1.0)
        self.assertAlmostEqual(target.margin(Score(98.0, 89.5, 80.0, 100)), 0.5)
        self.assertAlmostEqual(target.margin(Score(94.0, 93.0, 90.0, 100)), -1.0)
        self.assertAlmostEqual(target.margin(Score(98.0, 85.0, 80.0, 100)), -4.0)

    def test_the_levels_a_person_can_choose(self):
        self.assertEqual(sorted(quality.TARGETS), ["max", "saving", "transparent"])
        self.assertGreater(quality.TARGETS["max"].mean, quality.TARGETS["transparent"].mean)
        self.assertGreater(quality.TARGETS["transparent"].mean, quality.TARGETS["saving"].mean)
        for target in quality.TARGETS.values():
            self.assertLess(target.low, target.mean)

    def test_the_whole_film_may_score_a_little_under_its_pieces(self):
        target = Target(mean=95.0, low=89.0)

        whole = target.for_the_whole_film()

        self.assertEqual((whole.mean, whole.low), (94.5, 85.0))


if __name__ == "__main__":
    unittest.main()
