import tempfile
import unittest
from pathlib import Path

from h265_compressor.core import analysis
from h265_compressor.core.commands import Encoder
from h265_compressor.core.process import ToolFailed
from h265_compressor.core.quality import Target
from tests.fakes import FakeTools
from tests.helpers import GB, a_film, audio, video

X265 = Encoder("x265", "slow")
TARGET = Target(mean=95.0, low=89.0)


def film_with_share(share: float = 0.75, duration: float = 1440.0, size: int = GB, index: int = 0):
    """A film whose picture takes this much of the file."""
    rate = int(size * 8 / duration * share)
    return a_film(video(index, bit_rate=str(rate)), audio(index + 1), duration=duration, size=size)


class WhereThePiecesAreTaken(unittest.TestCase):
    def test_an_episode_gives_four_pieces_spread_along_it(self):
        starts = analysis.piece_starts(1440.0, 10.0)

        self.assertEqual(len(starts), 4)
        self.assertEqual(starts, sorted(starts))
        self.assertGreater(starts[0], 1440 * 0.05)
        self.assertLess(starts[-1] + 10, 1440 * 0.95)
        gaps = [later - earlier for earlier, later in zip(starts, starts[1:])]
        self.assertAlmostEqual(min(gaps), max(gaps))

    def test_a_long_film_gives_more_pieces_up_to_eight(self):
        self.assertEqual(len(analysis.piece_starts(2700.0, 10.0)), 8)
        self.assertEqual(len(analysis.piece_starts(3 * 3600.0, 10.0)), 8)

    def test_a_short_film_gives_three(self):
        self.assertEqual(len(analysis.piece_starts(300.0, 10.0)), 3)

    def test_a_clip_gives_as_many_as_fit_with_room_between(self):
        self.assertEqual(len(analysis.piece_starts(65.0, 10.0)), 2)
        self.assertEqual(analysis.piece_starts(40.0, 10.0), [15.0])

    def test_a_clip_shorter_than_a_piece_is_taken_whole(self):
        self.assertEqual(analysis.piece_starts(8.0, 10.0), [0.0])


class MeasuringAFilm(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)

    def analyse(self, film, tools, **more):
        more.setdefault("min_saving", 0.2)
        return analysis.analyse(film, X265, TARGET, tools=tools, **more)

    def test_the_quality_number_and_the_saving_it_promises(self):
        tools = FakeTools(self.work, crossing=24.5)

        found = self.analyse(film_with_share(0.75), tools)

        self.assertEqual(found.quality, 24)
        self.assertEqual(found.why, "")
        self.assertAlmostEqual(found.ratio, tools.ratio(24), 3)
        self.assertAlmostEqual(found.saving, 0.75 * (1 - tools.ratio(24)), 3)
        self.assertAlmostEqual(found.score.mean, 95.4)

    def test_the_pieces_are_cut_from_the_picture_of_the_film(self):
        tools = FakeTools(self.work)
        film = film_with_share(index=2)

        self.analyse(film, tools)

        self.assertEqual(len(tools.cuts), 4)
        self.assertEqual({(source, index) for source, index, _start, _seconds in tools.cuts},
                         {(film.path, 2)})
        self.assertEqual([start for _s, _i, start, _n in tools.cuts],
                         analysis.piece_starts(1440.0, 10.0))
        self.assertEqual({seconds for _s, _i, _start, seconds in tools.cuts}, {10.0})

    def test_every_piece_is_scored_against_itself_frame_by_frame(self):
        tools = FakeTools(self.work)

        self.analyse(film_with_share(), tools)

        self.assertEqual({every for _new, _old, every in tools.scored}, {1})
        self.assertEqual(len(tools.scored), 4 * len(tools.tried))

    def test_the_search_starts_where_told(self):
        tools = FakeTools(self.work)

        self.analyse(film_with_share(), tools, start=27)

        self.assertEqual(tools.tried[0], 27)

    def test_without_a_start_it_is_the_usual_number_of_the_encoder(self):
        tools = FakeTools(self.work)

        self.analyse(film_with_share(), tools)

        self.assertEqual(tools.tried[0], X265.usual)

    def test_one_piece_that_looks_bad_holds_the_number_down(self):
        """The worst moments decide, not only the average."""
        tools = FakeTools(self.work, crossing=40.0, size_at_20=0.2)
        tools.bad_piece = "piece2.mkv"

        found = self.analyse(film_with_share(), tools)

        self.assertIsNone(found.quality)
        self.assertEqual(found.why, "unreachable")

    def test_a_film_whose_picture_is_a_small_part_of_the_file_is_not_even_cut(self):
        tools = FakeTools(self.work)

        found = self.analyse(film_with_share(0.15), tools, min_saving=0.2)

        self.assertIsNone(found.quality)
        self.assertEqual(found.why, "small_share")
        self.assertEqual(tools.cuts, [])

    def test_a_film_that_would_hardly_shrink_is_not_worth_it(self):
        tools = FakeTools(self.work, crossing=20.5, size_at_20=0.95)

        found = self.analyse(film_with_share(0.9), tools)

        self.assertIsNone(found.quality)
        self.assertEqual(found.why, "too_big")
        self.assertLess(found.saving, 0.2)

    def test_a_film_that_shows_its_loss_and_is_still_big_ends_the_search_at_once(self):
        tools = FakeTools(self.work, crossing=18.5, size_at_20=1.0)

        found = self.analyse(film_with_share(0.9), tools)

        self.assertEqual(found.why, "too_big")
        self.assertEqual(tools.tried, [22])

    def test_a_film_that_cannot_reach_what_is_asked(self):
        tools = FakeTools(self.work, crossing=5.0, size_at_20=0.1)

        found = self.analyse(film_with_share(), tools)

        self.assertIsNone(found.quality)
        self.assertEqual(found.why, "unreachable")

    def test_what_was_tried_is_told(self):
        tools = FakeTools(self.work)

        found = self.analyse(film_with_share(), tools)

        self.assertEqual([probe.quality for probe in found.tries], tools.tried)

    def test_nothing_is_left_in_the_work_folder(self):
        tools = FakeTools(self.work)

        self.analyse(film_with_share(), tools)

        self.assertEqual(list(self.work.iterdir()), [])

    def test_nothing_is_left_when_a_tool_fails(self):
        tools = FakeTools(self.work)
        tools.encode_piece = lambda *args: (_ for _ in ()).throw(ToolFailed(1, "boom"))

        with self.assertRaises(ToolFailed):
            self.analyse(film_with_share(), tools)

        self.assertEqual(list(self.work.iterdir()), [])

    def test_a_film_whose_pieces_cannot_be_cut_fails(self):
        tools = FakeTools(self.work)
        tools.fail_cut = True

        with self.assertRaises(ToolFailed):
            self.analyse(film_with_share(), tools)

    def test_it_tells_how_far_it_is(self):
        tools = FakeTools(self.work)
        told = []

        self.analyse(film_with_share(), tools, tell=lambda done, text: told.append((done, text)))

        fractions = [done for done, _text in told]
        self.assertEqual(fractions, sorted(fractions))
        self.assertTrue(all(0 <= done <= 1 for done in fractions))
        self.assertTrue(any("CRF 22" in text for _done, text in told))

    def test_the_card_has_its_own_name_for_the_number(self):
        tools = FakeTools(self.work, crossing=27.5)
        told = []

        analysis.analyse(film_with_share(), Encoder("nvenc", "p7"), TARGET, min_saving=0.2,
                         tools=tools, tell=lambda done, text: told.append(text))

        self.assertTrue(any("CQ 26" in text for text in told))


if __name__ == "__main__":
    unittest.main()
