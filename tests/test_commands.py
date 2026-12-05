import unittest
from pathlib import Path

from h265_compressor.core import commands
from h265_compressor.core.commands import Encoder
from tests.helpers import a_film, attachment, audio, cover, data, subtitle, video

X265 = Encoder("x265", "slow")
NVENC = Encoder("nvenc", "p7")


def after(command: list[str], option: str) -> str:
    """The value given to an option."""
    return command[command.index(option) + 1]


def pairs(command: list[str]) -> list[tuple[str, str]]:
    return list(zip(command, command[1:]))


class EncodingThePicture(unittest.TestCase):
    def test_x265_with_its_quality_and_preset(self):
        args = X265.picture_args(22.0, a_film(video()).picture)

        for pair in (("-c:V", "libx265"), ("-preset:V", "slow"), ("-crf:V", "22"),
                     ("-pix_fmt:V", "yuv420p10le")):
            self.assertIn(pair, pairs(args))
        self.assertIn("log-level=error", after(args, "-x265-params:V"))

    def test_a_quality_between_two_numbers(self):
        args = X265.picture_args(22.5, a_film(video()).picture)

        self.assertEqual(after(args, "-crf:V"), "22.5")

    def test_nvenc_with_its_quality_and_preset(self):
        args = NVENC.picture_args(26.0, a_film(video()).picture)

        for pair in (("-c:V", "hevc_nvenc"), ("-preset:V", "p7"), ("-cq:V", "26"), ("-rc:V", "vbr"),
                     ("-b:V", "0"), ("-pix_fmt:V", "p010le"), ("-profile:V", "main10")):
            self.assertIn(pair, pairs(args))

    def test_ten_bits_at_least_and_the_colour_detail_of_the_source(self):
        for source, wanted in (("yuv420p", "yuv420p10le"), ("yuvj420p", "yuv420p10le"),
                               ("nv12", "yuv420p10le"), ("yuv420p10le", "yuv420p10le"),
                               ("yuv422p", "yuv422p10le"), ("yuv444p10le", "yuv444p10le"),
                               ("yuv420p12le", "yuv420p12le"), ("yuv444p12le", "yuv444p12le")):
            with self.subTest(source):
                args = X265.picture_args(22, a_film(video(pix_fmt=source)).picture)
                self.assertEqual(after(args, "-pix_fmt:V"), wanted)

    def test_the_card_only_takes_ordinary_colour_detail(self):
        self.assertTrue(NVENC.takes(a_film(video(pix_fmt="yuv420p")).picture))
        self.assertTrue(NVENC.takes(a_film(video(pix_fmt="yuv420p10le")).picture))
        self.assertFalse(NVENC.takes(a_film(video(pix_fmt="yuv444p")).picture))
        self.assertFalse(NVENC.takes(a_film(video(pix_fmt="yuv422p10le")).picture))
        self.assertFalse(NVENC.takes(a_film(video(pix_fmt="yuv420p12le")).picture))
        self.assertTrue(X265.takes(a_film(video(pix_fmt="yuv444p")).picture))

    def test_the_colours_are_said_as_the_source_says_them(self):
        picture = a_film(video(color_range="tv", color_space="bt709", color_transfer="bt709",
                               color_primaries="bt709")).picture

        for encoder in (X265, NVENC):
            args = encoder.picture_args(22, picture)
            for pair in (("-color_range:V", "tv"), ("-colorspace:V", "bt709"),
                         ("-color_trc:V", "bt709"), ("-color_primaries:V", "bt709")):
                self.assertIn(pair, pairs(args))

    def test_colours_nobody_said_are_not_made_up(self):
        args = X265.picture_args(22, a_film(video()).picture)

        for option in ("-color_range:V", "-colorspace:V", "-color_trc:V", "-color_primaries:V"):
            self.assertNotIn(option, args)

    def test_every_frame_keeps_its_own_time(self):
        for encoder in (X265, NVENC):
            args = encoder.picture_args(22, a_film(video()).picture)
            self.assertIn(("-fps_mode:V", "passthrough"), pairs(args))
            self.assertIn(("-enc_time_base:V", "demux"), pairs(args))

    def test_the_bounds_of_each_encoder(self):
        self.assertEqual((X265.lowest, X265.highest, X265.usual), (14, 32, 22))
        self.assertEqual((NVENC.lowest, NVENC.highest, NVENC.usual), (16, 36, 26))


class CuttingAPiece(unittest.TestCase):
    def test_only_the_picture_untouched_from_where_asked(self):
        command = commands.cut("ffmpeg", Path("D:/a b.mkv"), 3, 120.5, 12, Path("C:/t/piece.mkv"))

        self.assertEqual(command[0], "ffmpeg")
        self.assertLess(command.index("-ss"), command.index("-i"))
        self.assertEqual((after(command, "-ss"), after(command, "-t")), ("120.500", "12.000"))
        self.assertEqual(after(command, "-i"), str(Path("D:/a b.mkv")))
        self.assertEqual(after(command, "-map"), "0:3")
        self.assertIn(("-c", "copy"), pairs(command))
        self.assertEqual(command[-1], str(Path("C:/t/piece.mkv")))
        self.assertIn("-y", command)
        self.assertIn("-nostdin", command)


class EncodingAPiece(unittest.TestCase):
    def test_the_piece_with_the_quality_asked(self):
        picture = a_film(video()).picture

        command = commands.encode_piece("ffmpeg", Path("C:/t/piece.mkv"), Path("C:/t/try.mkv"),
                                        X265, 24, picture)

        self.assertEqual(after(command, "-i"), str(Path("C:/t/piece.mkv")))
        self.assertEqual(after(command, "-crf:V"), "24")
        self.assertEqual(command[-1], str(Path("C:/t/try.mkv")))
        self.assertIn("-an", command)


class ScoringAPicture(unittest.TestCase):
    def score(self, **more):
        return commands.score("ffmpeg", Path("C:/t/try.mkv"), Path("C:/t/piece.mkv"), "vmaf.json",
                              threads=16, **more)

    def test_the_new_picture_first_and_the_source_second(self):
        command = self.score()

        inputs = [value for option, value in pairs(command) if option == "-i"]
        self.assertEqual(inputs, [str(Path("C:/t/try.mkv")), str(Path("C:/t/piece.mkv"))])
        self.assertEqual(command[-3:], ["-f", "null", "-"])

    def test_frames_are_paired_by_their_number_not_by_their_time(self):
        """One millisecond of rounding pairs a frame with the one before it."""
        graph = after(self.score(), "-lavfi")

        self.assertEqual(graph.count("setpts=N/(25*TB)"), 2)
        self.assertNotIn("STARTPTS", graph)

    def test_both_pictures_in_the_same_format(self):
        graph = after(self.score(), "-lavfi")

        self.assertEqual(graph.count("format=yuv420p10le"), 2)

    def test_the_score_goes_to_a_file_named_without_folders(self):
        """A colon or a backslash in the name would break the filter's own syntax."""
        graph = after(self.score(), "-lavfi")

        self.assertIn("libvmaf=", graph)
        self.assertIn("log_fmt=json", graph)
        self.assertIn("log_path=vmaf.json", graph)
        self.assertIn("n_threads=16", graph)

    def test_every_frame_unless_told_otherwise(self):
        self.assertNotIn("n_subsample", after(self.score(), "-lavfi"))
        self.assertIn("n_subsample=5", after(self.score(every=5), "-lavfi"))

    def test_a_piece_of_each_can_be_scored(self):
        command = self.score(start=600.0, seconds=30.0)

        self.assertEqual(command.count("-ss"), 2)
        self.assertEqual(command.count("-t"), 2)
        self.assertEqual(after(command, "-ss"), "600.000")

    def test_progress_is_told_when_asked(self):
        self.assertNotIn("-progress", self.score())
        self.assertIn(("-progress", "pipe:1"), pairs(self.score(progress=True)))


class EncodingTheWholeFile(unittest.TestCase):
    def encode(self, film, out="D:/films/film.tmp.mkv", encoder=X265, quality=22, mark="made"):
        return commands.encode("ffmpeg", film, Path(out), encoder, quality, mark)

    def test_everything_travels_and_only_the_picture_is_encoded(self):
        film = a_film(video(), audio(1), subtitle(2), attachment(3), cover(4), chapters=3)

        command = self.encode(film)

        self.assertEqual(after(command, "-i"), str(film.path))
        self.assertIn(("-map", "0"), pairs(command))
        self.assertIn(("-c", "copy"), pairs(command))
        self.assertLess(command.index("-c"), command.index("-c:V"))
        self.assertIn(("-c:V", "libx265"), pairs(command))
        self.assertIn(("-crf:V", "22"), pairs(command))
        self.assertIn(("-map_metadata", "0"), pairs(command))
        self.assertIn(("-map_chapters", "0"), pairs(command))
        self.assertEqual(command[-1], str(Path("D:/films/film.tmp.mkv")))
        self.assertNotIn("-0:d", command)

    def test_progress_is_told_as_it_goes(self):
        command = self.encode(a_film(video()))

        self.assertIn(("-progress", "pipe:1"), pairs(command))
        self.assertIn("-nostats", command)
        self.assertIn("-nostdin", command)
        self.assertIn("-y", command)

    def test_tracks_no_container_takes_are_left_out(self):
        command = self.encode(a_film(video(), audio(1), data(2)))

        self.assertIn(("-map", "-0:d"), pairs(command))

    def test_the_counts_of_the_old_picture_do_not_travel(self):
        film = a_film(video(tags={"BPS": "5", "NUMBER_OF_BYTES-eng": "9", "title": "BD"}))

        command = self.encode(film)

        self.assertIn(("-metadata:s:V:0", "BPS="), pairs(command))
        self.assertIn(("-metadata:s:V:0", "NUMBER_OF_BYTES-eng="), pairs(command))
        self.assertNotIn("title=", command)

    def test_a_matroska_file_is_marked_with_a_tag_of_its_own(self):
        command = self.encode(a_film(video()), mark="H265Compressor 3 x265 slow 22 vmaf 95.4")

        self.assertIn(("-metadata", "H265COMPRESSOR=H265Compressor 3 x265 slow 22 vmaf 95.4"),
                      pairs(command))
        self.assertNotIn("-movflags", command)

    def test_an_mp4_file_is_marked_in_its_comment_and_made_to_start_fast(self):
        film = a_film(video(), name="a.mp4", container="mov,mp4,m4a,3gp,3g2,mj2")

        command = self.encode(film, out="D:/films/a.tmp.mp4", mark="H265Compressor 3")

        self.assertIn(("-metadata", "comment=H265Compressor 3"), pairs(command))
        self.assertIn(("-movflags", "+faststart"), pairs(command))
        self.assertIn(("-tag:V", "hvc1"), pairs(command))

    def test_a_comment_somebody_wrote_is_not_overwritten(self):
        film = a_film(video(), name="a.mp4", container="mov,mp4,m4a,3gp,3g2,mj2",
                      tags={"comment": "Regalo de la abuela"})

        command = self.encode(film, out="D:/films/a.tmp.mp4", mark="H265Compressor 3")

        self.assertNotIn("comment=H265Compressor 3", command)

    def test_an_mp4_file_is_also_marked_where_no_comment_can_hide_it(self):
        film = a_film(video(), name="a.mp4", container="mov,mp4,m4a,3gp,3g2,mj2",
                      tags={"comment": "Regalo de la abuela"})

        command = self.encode(film, out="D:/films/a.tmp.mp4", mark="H265Compressor 3")

        self.assertIn(("-metadata:s:V:0", "handler_name=H265Compressor 3"), pairs(command))

    def test_an_m4v_file_is_written_as_the_mp4_it_is(self):
        film = a_film(video(), name="a.m4v", container="mov,mp4,m4a,3gp,3g2,mj2")

        command = self.encode(film, out="D:/films/a.tmp.m4v")

        self.assertIn(("-f", "mp4"), pairs(command))
        self.assertEqual(command[-1], str(Path("D:/films/a.tmp.m4v")))

    def test_the_kind_of_file_is_said_because_the_name_being_made_does_not_tell_it(self):
        mp4 = {"container": "mov,mp4,m4a,3gp,3g2,mj2"}
        for name, kind in (("a.mkv", "matroska"), ("a.mp4", "mp4"), ("a.m4v", "mp4"),
                           ("a.mov", "mov")):
            with self.subTest(name):
                out = f"D:/films/{name}.h265tmp"
                film = a_film(video(), name=name, **(mp4 if kind != "matroska" else {}))

                command = self.encode(film, out=out, mark="H265Compressor 3")

                self.assertIn(("-f", kind), pairs(command))
                self.assertEqual(command[-1], str(Path(out)))
                self.assertEqual("-movflags" in command, kind != "matroska")
                self.assertEqual("-default_mode" in command, kind == "matroska")

    def test_a_cover_is_carried_by_hand_by_the_kind_of_file_not_by_its_name(self):
        film = a_film(video(), audio(1), cover(2))

        self.assertEqual(len(commands.covers(film, Path("D:/films/a.mkv.h265tmp"))), 1)
        self.assertEqual(commands.covers(film, Path("D:/films/a.mp4.h265tmp")), [])

    def test_a_matroska_file_keeps_its_default_marks_as_they_are(self):
        # Left to itself, ffmpeg marks the first sound and the first subtitles
        # as the default ones when none was.
        self.assertIn(("-default_mode", "passthrough"), pairs(self.encode(a_film(video()))))

        mp4 = a_film(video(), name="a.mp4", container="mov,mp4,m4a,3gp,3g2,mj2")
        self.assertNotIn("-default_mode", self.encode(mp4, out="D:/films/a.tmp.mp4"))

    def test_the_marks_of_the_picture_are_said_so_ffmpeg_makes_none_up(self):
        # When no mark is given by hand, ffmpeg itself chooses a default track
        # of each kind that has several and none marked. One given by hand is
        # enough for it to leave every other track as it came.
        for marks, said in (({"default": 1}, "default"), ({"default": 0}, "0"),
                            ({"forced": 1, "default": 1, "dub": 0}, "default+forced")):
            with self.subTest(said):
                command = self.encode(a_film(video(disposition=marks), audio(1), audio(2)))

                self.assertIn(("-disposition:V:0", said), pairs(command))

    def test_which_covers_have_to_be_carried_by_hand(self):
        film = a_film(video(), audio(1), cover(2))

        self.assertEqual([one.index for one in commands.covers(film, Path("a.mkv"))], [2])
        self.assertEqual(commands.covers(film, Path("a.mp4")), [])
        self.assertEqual(commands.covers(a_film(video()), Path("a.mkv")), [])

    def test_taking_the_covers_out_untouched(self):
        film = a_film(video(), audio(1), cover(2), cover(3, codec_name="png"))
        files = [Path("W/c0.jpg"), Path("W/c1.png")]

        command = commands.take_covers("ffmpeg", film.path,
                                       commands.covers(film, Path("a.mkv")), files)

        self.assertEqual(after(command, "-i"), str(film.path))
        self.assertIn(("-map", "0:2"), pairs(command))
        self.assertIn(("-map", "0:3"), pairs(command))
        self.assertEqual(command.count("copy"), 2)
        self.assertIn(str(files[0]), command)
        self.assertEqual(command[-1], str(files[1]))

    def test_the_covers_of_a_matroska_file_return_as_the_attachments_they_were(self):
        film = a_film(video(), audio(1), attachment(2), cover(3, tags={"filename": "cover.jpg"}),
                      cover(4, codec_name="png", tags={"filename": "small.png"}))
        files = [Path("W/c0.jpg"), Path("W/c1.png")]

        command = commands.encode("ffmpeg", film, Path("D:/films/film.tmp.mkv"), X265, 22, "made",
                                  files)

        self.assertIn(("-map", "-0:3"), pairs(command))
        self.assertIn(("-map", "-0:4"), pairs(command))
        self.assertIn(("-attach", str(files[0])), pairs(command))
        self.assertIn(("-attach", str(files[1])), pairs(command))
        # The font it already had is attachment 0 of the new file.
        self.assertIn(("-metadata:s:t:1", "filename=cover.jpg"), pairs(command))
        self.assertIn(("-metadata:s:t:1", "mimetype=image/jpeg"), pairs(command))
        self.assertIn(("-metadata:s:t:2", "filename=small.png"), pairs(command))
        self.assertIn(("-metadata:s:t:2", "mimetype=image/png"), pairs(command))
        self.assertEqual(command[-1], str(Path("D:/films/film.tmp.mkv")))

    def test_without_their_files_the_covers_are_not_touched(self):
        command = self.encode(a_film(video(), audio(1), cover(2)))

        self.assertNotIn("-attach", command)
        self.assertNotIn("-0:2", command)

    def test_with_the_card(self):
        command = self.encode(a_film(video()), encoder=NVENC, quality=27)

        self.assertIn(("-c:V", "hevc_nvenc"), pairs(command))
        self.assertIn(("-cq:V", "27"), pairs(command))

    def test_sound_that_waits_long_for_the_picture_does_not_stop_the_encode(self):
        command = self.encode(a_film(video()))

        self.assertIn(("-max_muxing_queue_size", "9999"), pairs(command))


if __name__ == "__main__":
    unittest.main()
