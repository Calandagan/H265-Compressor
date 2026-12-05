import dataclasses
import unittest

from h265_compressor.core import plan
from h265_compressor.core.plan import Rules, judge
from tests.helpers import a_film, audio, cover, data, video


class WhichVideosAreWorthATry(unittest.TestCase):
    def test_an_ordinary_film(self):
        verdict = judge(a_film(video(), audio(1)), Rules())

        self.assertTrue(verdict.go)
        self.assertEqual((verdict.reason, verdict.text), ("", ""))

    def test_a_file_without_picture(self):
        verdict = judge(a_film(audio(0), cover(1)), Rules())

        self.assertFalse(verdict.go)
        self.assertEqual(verdict.reason, "no_video")
        self.assertEqual(verdict.text, "No tiene vídeo")

    def test_a_picture_without_size_or_a_film_without_length(self):
        self.assertEqual(judge(a_film(video(width=0)), Rules()).reason, "no_video")
        self.assertEqual(judge(a_film(video(), duration=0), Rules()).reason, "no_length")

    def test_a_file_with_two_films_in_it(self):
        verdict = judge(a_film(video(0), video(1), audio(2)), Rules())

        self.assertEqual(verdict.reason, "several_videos")

    def test_a_codec_that_already_beats_hevc(self):
        for codec in ("av1", "vvc"):
            with self.subTest(codec):
                verdict = judge(a_film(video(codec_name=codec)), Rules())

                self.assertFalse(verdict.go)
                self.assertEqual(verdict.reason, "efficient")
                self.assertIn(codec.upper(), verdict.text)

    def test_dolby_vision_is_never_touched(self):
        dolby = video(codec_name="hevc", color_transfer="smpte2084",
                      side_data_list=[{"side_data_type": "DOVI configuration record"}])

        for rules in (Rules(), Rules(skip_hdr=False)):
            with self.subTest(rules):
                self.assertEqual(judge(a_film(dolby), rules).reason, "dolby_vision")

    def test_what_ffmpeg_already_made_into_hevc_gets_no_second_pass(self):
        for name, word in (("Lavc62.28.101 hevc_nvenc", "NVENC"),
                           ("Lavc60.16.101 libx265", "x265")):
            film = a_film(video(codec_name="hevc", tags={"ENCODER": name}))
            for rules in (Rules(skip_hevc=True), Rules(skip_hevc=False)):
                with self.subTest(name=name, rules=rules):
                    verdict = judge(film, rules)
                    self.assertEqual(verdict.reason, "recompressed")
                    self.assertIn(word, verdict.text)

    def test_what_ffmpeg_made_in_an_older_codec_is_worth_a_try(self):
        film = a_film(video(tags={"ENCODER": "Lavc60.16.101 libx264"}))

        self.assertTrue(judge(film, Rules()).go)

    def test_what_x265_already_squeezed_gets_no_second_pass(self):
        hevc = a_film(video(codec_name="hevc"))

        def said(crf):
            return dataclasses.replace(
                hevc, pictures=(dataclasses.replace(hevc.picture, x265_crf=crf),))

        allowed = Rules(skip_hevc=False)
        for crf in (20.0, 22.0, 28.0):
            with self.subTest(crf):
                self.assertEqual(judge(said(crf), allowed).reason, "recompressed")
        self.assertIn("CRF 22", judge(said(22.0), allowed).text)
        for crf in (0.0, 15.5, 18.0):
            with self.subTest(crf):
                self.assertTrue(judge(said(crf), allowed).go)

    def test_its_own_files_are_still_its_own(self):
        film = a_film(video(codec_name="hevc", tags={"ENCODER": "Lavc62.28.101 libx265"}),
                      tags={"H265COMPRESSOR": "H265Compressor 3 x265 slow 22 vmaf 95.0"})

        self.assertEqual(judge(film, Rules()).reason, "ours")

    def test_hdr10_plus_is_never_touched(self):
        hdr = a_film(video(codec_name="hevc", color_transfer="smpte2084"))
        plus = dataclasses.replace(
            hdr, pictures=(dataclasses.replace(hdr.picture, dynamic=True),))

        for rules in (Rules(), Rules(skip_hdr=False)):
            with self.subTest(rules):
                self.assertEqual(judge(plus, rules).reason, "hdr10_plus")

    def test_hdr_only_when_allowed(self):
        hdr = a_film(video(codec_name="hevc", color_transfer="smpte2084"))

        self.assertEqual(judge(hdr, Rules(skip_hdr=True)).reason, "hdr")
        self.assertTrue(judge(hdr, Rules(skip_hdr=False)).go)

    def test_hevc_unless_told_to_leave_it(self):
        hevc = a_film(video(codec_name="hevc"))

        self.assertTrue(judge(hevc, Rules()).go)
        self.assertEqual(judge(hevc, Rules(skip_hevc=True)).reason, "hevc")

    def test_interlaced_pictures_are_left(self):
        verdict = judge(a_film(video(field_order="tt")), Rules())

        self.assertEqual(verdict.reason, "interlaced")

    def test_a_picture_turned_by_a_mark_is_left(self):
        # ffmpeg would turn the frames themselves and drop the mark.
        turned = video(side_data_list=[{"side_data_type": "Display Matrix", "rotation": -90}])
        straight = video(side_data_list=[{"side_data_type": "Display Matrix", "rotation": 0}])

        self.assertEqual(judge(a_film(turned), Rules()).reason, "rotated")
        self.assertTrue(judge(a_film(straight), Rules()).go)

    def test_pictures_whose_colours_would_not_survive_are_left(self):
        for pix_fmt in ("gbrp", "rgb24", "bgr0", "pal8", "yuva420p", "gbrap10le"):
            with self.subTest(pix_fmt):
                self.assertEqual(judge(a_film(video(pix_fmt=pix_fmt)), Rules()).reason, "colours")
        for pix_fmt in ("yuv420p", "yuvj420p", "yuv444p10le", "yuv422p", "gray", "nv12"):
            with self.subTest(pix_fmt):
                self.assertTrue(judge(a_film(video(pix_fmt=pix_fmt)), Rules()).go)

    def test_a_cover_matroska_could_not_be_given_back_stops_it(self):
        mp4 = {"name": "a.mp4", "container": "mov,mp4,m4a,3gp,3g2,mj2"}

        self.assertEqual(judge(a_film(video(), cover(1, codec_name="jpeg2000")), Rules()).reason,
                         "cover")
        self.assertTrue(judge(a_film(video(), cover(1)), Rules()).go)
        self.assertTrue(judge(a_film(video(), cover(1, codec_name="png")), Rules()).go)
        # An MP4 file carries its covers by itself.
        self.assertTrue(judge(a_film(video(), cover(1, codec_name="jpeg2000"), **mp4), Rules()).go)

    def test_every_refusal_says_why_in_spanish(self):
        refused = [a_film(audio(0)), a_film(video(), duration=0), a_film(video(0), video(1)),
                   a_film(video(pix_fmt="gbrp")), a_film(video(), cover(1, codec_name="jpeg2000")),
                   a_film(video(side_data_list=[{"side_data_type": "Display Matrix",
                                                 "rotation": 90}])),
                   a_film(video(codec_name="av1")), a_film(video(field_order="bb")),
                   a_film(video(color_transfer="arib-std-b67")),
                   a_film(video(side_data_list=[{"side_data_type": "DOVI configuration record"}])),
                   a_film(video(), tags={"H265COMPRESSOR": "3"})]
        for film in refused:
            verdict = judge(film, Rules())
            with self.subTest(verdict.reason):
                self.assertFalse(verdict.go)
                self.assertTrue(verdict.reason)
                self.assertTrue(verdict.text)

    def test_tracks_that_cannot_travel_are_told(self):
        verdict = judge(a_film(video(), audio(1), data(2), data(3)), Rules())

        self.assertTrue(verdict.go)
        self.assertEqual(verdict.notes, ("No se conservan 2 pistas de datos",))

    def test_no_notes_for_a_film_that_travels_whole(self):
        self.assertEqual(judge(a_film(video(), audio(1)), Rules()).notes, ())


class VideosThisProgramMade(unittest.TestCase):
    """Compressing a compressed film again loses quality for almost nothing."""

    def test_the_mark_in_a_matroska_file(self):
        film = a_film(video(codec_name="hevc"), tags={"H265COMPRESSOR": "3.0.0 x265 crf 22"})

        self.assertTrue(plan.marked(film))
        self.assertEqual(judge(film, Rules()).reason, "ours")

    def test_the_mark_in_an_mp4_file(self):
        film = a_film(video(codec_name="hevc"), name="a.mp4", container="mov,mp4,m4a,3gp,3g2,mj2",
                      tags={"comment": "H265Compressor 3.0.0 x265 crf 22"})

        self.assertTrue(plan.marked(film))

    def test_the_mark_in_the_picture_of_an_mp4_file_that_had_a_comment(self):
        ours = video(codec_name="hevc",
                     tags={"handler_name": "H265Compressor 3 x265 slow 24 vmaf 95.0"})
        film = a_film(ours, name="a.mp4", container="mov,mp4,m4a,3gp,3g2,mj2",
                      tags={"comment": "Regalo de la abuela"})

        self.assertTrue(plan.marked(film))
        self.assertFalse(plan.marked(a_film(video(tags={"handler_name": "VideoHandler"}))))

    def test_other_comments_are_not_the_mark(self):
        film = a_film(video(), tags={"comment": "Ripped by someone", "title": "H265Compressor"})

        self.assertFalse(plan.marked(film))

    def test_the_mark_says_how_it_was_made(self):
        self.assertEqual(plan.mark("x265", "slow", 22.0, 95.4), "H265Compressor 3 x265 slow 22 vmaf 95.4")
        self.assertEqual(plan.mark("nvenc", "p7", 26.5, 96.04), "H265Compressor 3 nvenc p7 26.5 vmaf 96.0")


class WhereTheNewPictureGoes(unittest.TestCase):
    def test_containers_that_hold_hevc_are_kept(self):
        for name in ("a.mkv", "a.mp4", "a.m4v", "a.mov", "A.MKV", "a.MP4"):
            with self.subTest(name):
                self.assertEqual(plan.suffix_for(a_film(video(), name=name)), name[1:])

    def test_the_others_become_matroska(self):
        for name in ("a.avi", "a.wmv", "a.flv", "a.webm", "a.mpg", "a.mpeg", "a.ts", "a.m2ts",
                     "a.mts", "a.AVI"):
            with self.subTest(name):
                self.assertEqual(plan.suffix_for(a_film(video(), name=name)), ".mkv")


if __name__ == "__main__":
    unittest.main()
