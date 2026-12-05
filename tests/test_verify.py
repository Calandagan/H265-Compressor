import dataclasses
import unittest

from h265_compressor.core import verify
from tests.helpers import a_film, attachment, audio, cover, data, subtitle, video

COLOURS = {"color_range": "tv", "color_space": "bt709", "color_transfer": "bt709",
           "color_primaries": "bt709"}


def old(*more, **picture):
    return a_film(video(**picture), audio(1, "eac3", "eng", channels=6), *more,
                  duration=1440.0, chapters=4, tags={"title": "Ronin"})


def new(*more, duration=1440.02, chapters=4, tags=None, **picture):
    picture.setdefault("codec_name", "hevc")
    picture.setdefault("pix_fmt", "yuv420p10le")
    return a_film(video(**picture), audio(1, "eac3", "eng", channels=6), *more,
                  duration=duration, chapters=chapters,
                  tags={"title": "Ronin", "ENCODER": "Lavf62"} if tags is None else tags)


class AFaithfulCopy(unittest.TestCase):
    def test_has_nothing_wrong(self):
        tracks = (audio(2, "aac", "spa", tags={"language": "spa", "title": "Latino"},
                        disposition={"default": 1}),
                  subtitle(3, "ass", "spa", disposition={"forced": 1}), subtitle(4, "subrip", "eng"),
                  attachment(5, "Arial.ttf"), attachment(6, "Bold.otf"), cover(7))

        self.assertEqual(verify.compare(old(*tracks, **COLOURS), new(*tracks, **COLOURS)), [])

    def test_ten_bits_from_eight_is_no_loss(self):
        self.assertEqual(verify.compare(old(pix_fmt="yuv420p"), new(pix_fmt="yuv420p10le")), [])

    def test_a_language_nobody_said_is_the_same_as_none(self):
        before = old(subtitle(2, "subrip", "und"))
        after = new(subtitle(2, "subrip", tags={}))

        self.assertEqual(verify.compare(before, after), [])

    def test_tracks_that_could_not_travel_were_already_told(self):
        self.assertEqual(verify.compare(old(data(2)), new()), [])

    def test_colours_the_source_did_not_say_may_be_said_now(self):
        self.assertEqual(verify.compare(old(), new(**COLOURS)), [])

    def test_a_rounding_in_the_frame_rate_is_nothing(self):
        before = old(r_frame_rate="24000/1001", avg_frame_rate="24000/1001")
        after = new(r_frame_rate="24000/1001", avg_frame_rate="2997/125")

        self.assertEqual(verify.compare(before, after), [])


class WhatMustNotChange(unittest.TestCase):
    def one_problem(self, before, after, *words):
        problems = verify.compare(before, after)
        self.assertEqual(len(problems), 1, problems)
        for word in words:
            self.assertIn(word, problems[0])

    def test_the_picture_must_be_hevc(self):
        self.one_problem(old(), new(codec_name="h264"), "HEVC")

    def test_there_must_be_a_picture(self):
        after = a_film(audio(0, "eac3", "eng", channels=6), duration=1440.0, chapters=4,
                       tags={"title": "Ronin"})

        self.assertEqual(len(verify.compare(old(), after)), 1)

    def test_its_size(self):
        self.one_problem(old(), new(width=1280, height=720), "1920x1080", "1280x720")

    def test_its_shape(self):
        self.one_problem(old(sample_aspect_ratio="481:480"), new(sample_aspect_ratio="1:1"),
                         "481:480")

    def test_its_depth(self):
        self.one_problem(old(pix_fmt="yuv420p10le"), new(pix_fmt="yuv420p"), "10", "8")

    def test_its_colour_detail(self):
        self.one_problem(old(pix_fmt="yuv444p"), new(pix_fmt="yuv420p10le"), "4:4:4")

    def test_its_frame_rate(self):
        self.one_problem(old(r_frame_rate="24000/1001", avg_frame_rate="24000/1001"),
                         new(r_frame_rate="25/1", avg_frame_rate="25/1"), "23.976", "25")

    def test_the_light_an_hdr_film_was_made_for(self):
        def lit(film, hdr):
            return dataclasses.replace(
                film, pictures=(dataclasses.replace(film.picture, hdr=hdr),))

        self.assertEqual(verify.compare(lit(old(), "a"), lit(new(), "a")), [])
        self.one_problem(lit(old(), "a"), lit(new(), ""), "HDR")
        self.one_problem(lit(old(), "a"), lit(new(), "b"), "HDR")

    def test_each_colour_the_source_said(self):
        for name in COLOURS:
            with self.subTest(name):
                changed = dict(COLOURS, **{name: "bt2020nc" if name != "color_range" else "pc"})
                self.one_problem(old(**COLOURS), new(**changed), "color")
        lost = {key: value for key, value in COLOURS.items() if key != "color_transfer"}
        self.one_problem(old(**COLOURS), new(**lost), "color")

    def test_its_length(self):
        self.one_problem(old(), new(duration=1437.5), "length")

    def test_a_longer_film_can_differ_a_little_more(self):
        before = a_film(video(), audio(1), duration=7200.0)
        after = a_film(video(codec_name="hevc", pix_fmt="yuv420p10le"), audio(1), duration=7203.0)

        self.assertEqual(verify.compare(before, after), [])

    def test_the_chapters(self):
        self.one_problem(old(), new(chapters=0), "chapters")

    def test_the_title(self):
        self.one_problem(old(), new(tags={"title": "Otra"}), "title", "Ronin", "Otra")

    def test_every_sound_track(self):
        extra = audio(2, "aac", "spa")

        self.one_problem(old(extra), new(), "Audio", "2", "1")

    def test_every_subtitle_and_attachment_and_cover(self):
        self.one_problem(old(subtitle(2), subtitle(3)), new(subtitle(2)), "Subtitle")
        self.one_problem(old(attachment(2, "a.ttf"), attachment(3, "b.ttf")),
                         new(attachment(2, "a.ttf")), "Attachments")
        self.one_problem(old(cover(2)), new(), "cover")

    def test_a_cover_that_is_not_the_one_it_had(self):
        had = cover(2, tags={"filename": "cover.jpg"})

        self.one_problem(old(had), new(cover(2, codec_name="png", tags={"filename": "cover.jpg"})),
                         "The cover changed")
        self.one_problem(old(had), new(cover(2, tags={"filename": "C:/work/c0.jpg"})),
                         "The cover changed", "cover.jpg")
        self.assertEqual(verify.compare(old(had), new(had)), [])

    def test_the_codec_of_what_is_copied(self):
        self.one_problem(old(audio(2, "flac", "jpn")), new(audio(2, "aac", "jpn")), "flac", "aac")

    def test_the_channels_of_a_sound_track(self):
        self.one_problem(old(audio(2, "aac", "jpn", channels=6)),
                         new(audio(2, "aac", "jpn", channels=2)), "channels")

    def test_the_language_of_a_track(self):
        self.one_problem(old(subtitle(2, "ass", "spa")), new(subtitle(2, "ass", "eng")), "language")

    def test_the_title_of_a_track(self):
        before = old(subtitle(2, "ass", tags={"language": "spa", "title": "Forzados"}))
        after = new(subtitle(2, "ass", tags={"language": "spa"}))

        self.one_problem(before, after, "Forzados")

    def test_which_track_plays_by_default_and_which_is_forced(self):
        for flag in ("default", "forced", "hearing_impaired"):
            with self.subTest(flag):
                before = old(subtitle(2, "ass", disposition={flag: 1}))
                after = new(subtitle(2, "ass", disposition={flag: 0}))

                self.one_problem(before, after, flag)

    def test_the_name_of_an_attachment(self):
        self.one_problem(old(attachment(2, "Arial.ttf")), new(attachment(2, "Other.ttf")),
                         "Arial.ttf")

    def test_the_kind_of_light(self):
        before = old(codec_name="hevc", pix_fmt="yuv420p10le", color_transfer="smpte2084")
        after = new(color_transfer="smpte2084",
                    side_data_list=[{"side_data_type": "DOVI configuration record"}])

        problems = verify.compare(before, after)

        self.assertTrue(any("HDR10" in problem for problem in problems))


class WhatTheEncodeToldOfItself(unittest.TestCase):
    def test_no_frame_may_be_dropped_or_repeated(self):
        self.assertEqual(verify.frames(encoded=1000, dropped=0, repeated=0, decoded=1000), [])
        self.assertEqual(len(verify.frames(encoded=1000, dropped=2, repeated=0, decoded=1000)), 1)
        self.assertEqual(len(verify.frames(encoded=1000, dropped=0, repeated=1, decoded=1000)), 1)

    def test_the_new_file_must_hold_every_frame_that_was_encoded(self):
        problems = verify.frames(encoded=1000, dropped=0, repeated=0, decoded=990)

        self.assertEqual(len(problems), 1)
        self.assertIn("990", problems[0])
        self.assertIn("1000", problems[0])

    def test_an_encode_without_frames_is_wrong(self):
        self.assertEqual(len(verify.frames(encoded=0, dropped=0, repeated=0, decoded=0)), 1)


if __name__ == "__main__":
    unittest.main()
