import unittest

from h265_compressor.core.search import Probe, search


class Curve:
    """A picture whose score falls as the quality number rises, like a real one."""

    def __init__(self, crossing: float, slope: float = 0.8, size_at_20: float = 0.5):
        self.crossing = crossing  # the quality number at which the loss starts to show
        self.slope = slope
        self.size_at_20 = size_at_20
        self.asked: list[float] = []

    def __call__(self, quality: float) -> Probe:
        self.asked.append(quality)
        return Probe(quality=quality, margin=self.slope * (self.crossing - quality),
                     ratio=self.size_at_20 * 0.89 ** (quality - 20))


class FindingTheSmallestPictureThatStillLooksTheSame(unittest.TestCase):
    def test_the_highest_number_whose_loss_does_not_show(self):
        for crossing in (17.2, 20.0, 23.9, 26.5, 29.99):
            with self.subTest(crossing):
                curve = Curve(crossing)

                found = search(curve, low=16, high=30, start=22)

                self.assertEqual(found.best.quality, int(crossing))
                self.assertGreaterEqual(found.best.margin, 0)

    def test_in_few_tries(self):
        for crossing in (17.2, 20.0, 23.9, 26.5, 29.99):
            with self.subTest(crossing):
                curve = Curve(crossing)

                search(curve, low=16, high=30, start=22)

                self.assertLessEqual(len(curve.asked), 5)

    def test_a_try_that_two_others_already_rule_out_is_not_made(self):
        """Every try costs encoding and scoring pieces of the film: when two tries
        tell how steep it is and that the next number would show, that is enough."""
        curve = Curve(24.5)

        found = search(curve, low=16, high=30, start=22)

        self.assertEqual(found.best.quality, 24)
        self.assertEqual(curve.asked, [22, 24])

    def test_one_try_alone_never_rules_out_the_next(self):
        """How steep a film is, is only known after two tries."""
        gentle = Curve(24.9, slope=0.3)  # by the usual slope, 22 would look like the last
        close = Curve(22.4)

        found = search(gentle, low=16, high=30, start=22)
        search(close, low=16, high=30, start=22)

        self.assertEqual(found.best.quality, 24)
        self.assertEqual(close.asked, [22, 23])

    def test_nothing_is_measured_twice_nor_out_of_bounds(self):
        for crossing in (10.0, 16.0, 21.3, 30.0, 40.0):
            for start in (16, 22, 30):
                with self.subTest(crossing=crossing, start=start):
                    curve = Curve(crossing)

                    search(curve, low=16, high=30, start=start)

                    self.assertEqual(len(curve.asked), len(set(curve.asked)))
                    self.assertTrue(all(16 <= quality <= 30 for quality in curve.asked))

    def test_every_try_is_told(self):
        curve = Curve(24.5)

        found = search(curve, low=16, high=30, start=22)

        self.assertEqual([probe.quality for probe in found.tries], curve.asked)

    def test_when_even_the_top_number_does_not_show_it_is_the_top_number(self):
        curve = Curve(45.0)

        found = search(curve, low=16, high=30, start=22)

        self.assertEqual(found.best.quality, 30)

    def test_when_even_the_lowest_number_shows_there_is_none(self):
        curve = Curve(12.0)

        found = search(curve, low=16, high=30, start=22)

        self.assertIsNone(found.best)
        self.assertEqual(found.why, "unreachable")
        self.assertIn(16, curve.asked)

    def test_a_start_out_of_bounds_is_brought_in(self):
        curve = Curve(24.5)

        found = search(curve, low=16, high=30, start=99)

        self.assertEqual(curve.asked[0], 30)
        self.assertEqual(found.best.quality, 24)

    def test_a_curve_that_bends_is_still_followed(self):
        asked = []

        def bent(quality):
            asked.append(quality)
            margin = 3.0 - 0.02 * (quality - 16) ** 2.2  # flat at first, then it drops
            return Probe(quality, margin, 0.5)

        found = search(bent, low=16, high=30, start=22)

        self.assertGreaterEqual(found.best.margin, 0)
        self.assertLess(bent(found.best.quality + 1).margin, 0)

    def test_half_steps_when_asked(self):
        curve = Curve(23.7)

        found = search(curve, low=16, high=30, start=22, step=0.5, tries=8)

        self.assertEqual(found.best.quality, 23.5)

    def test_out_of_tries_it_keeps_the_best_it_saw(self):
        curve = Curve(29.5, slope=0.05)  # so flat that every guess is short

        found = search(curve, low=16, high=30, start=16, tries=2)

        self.assertEqual(len(curve.asked), 2)
        self.assertEqual(found.best.quality, max(curve.asked))


class GivingUpEarly(unittest.TestCase):
    def test_a_picture_that_shows_and_is_still_too_big_cannot_be_worth_it(self):
        """A lower number only makes the file bigger."""
        curve = Curve(18.5, size_at_20=1.0)  # at 22 the loss shows and the size is 79 %

        found = search(curve, low=16, high=30, start=22, worth=0.75)

        self.assertIsNone(found.best)
        self.assertEqual(found.why, "too_big")
        self.assertEqual(curve.asked, [22])

    def test_a_picture_that_does_not_show_goes_on_even_if_big(self):
        """A higher number makes it smaller, so it may still be worth it."""
        curve = Curve(27.5, size_at_20=1.0)

        found = search(curve, low=16, high=30, start=22, worth=0.75)

        self.assertEqual(found.best.quality, 27)
        self.assertEqual(found.why, "")


if __name__ == "__main__":
    unittest.main()
