import json
import unittest
from pathlib import Path

from h265_compressor.core import media
from tests.helpers import GB, a_film, attachment, audio, cover, data, subtitle, told, video


class ReadingWhatFfprobeTells(unittest.TestCase):
    def test_the_file_itself(self):
        film = media.read(told(video(), audio(1), duration=5400.5, chapters=7,
                               tags={"Title": "Ronin", "IMDB": "tt0122690"}),
                          Path("D:/films/ronin.mkv"), 3 * GB)

        self.assertEqual(film.path, Path("D:/films/ronin.mkv"))
        self.assertEqual(film.size, 3 * GB)
        self.assertEqual(film.duration, 5400.5)
        self.assertEqual(film.container, "matroska,webm")
        self.assertEqual(film.chapters, 7)
        self.assertEqual(film.tags, {"title": "Ronin", "imdb": "tt0122690"})

    def test_the_picture(self):
        film = a_film(video(codec_name="hevc", profile="Main 10", width=1920, height=1040,
                            pix_fmt="yuv420p10le", sample_aspect_ratio="481:480",
                            r_frame_rate="25/1", avg_frame_rate="24/1", field_order="progressive",
                            color_range="tv", color_space="bt709", color_transfer="bt709",
                            color_primaries="bt709"), audio(1))

        picture = film.picture
        self.assertEqual((picture.index, picture.codec, picture.profile), (0, "hevc", "Main 10"))
        self.assertEqual((picture.width, picture.height, picture.depth), (1920, 1040, 10))
        self.assertEqual(picture.pix_fmt, "yuv420p10le")
        self.assertEqual(picture.sample_aspect, "481:480")
        self.assertEqual((picture.frame_rate, picture.average_rate), ("25/1", "24/1"))
        self.assertEqual(picture.field_order, "progressive")
        self.assertEqual((picture.color_range, picture.color_space, picture.color_transfer,
                          picture.color_primaries), ("tv", "bt709", "bt709", "bt709"))

    def test_a_mark_that_turns_the_picture(self):
        turned = video(side_data_list=[{"side_data_type": "Display Matrix", "rotation": 90}])

        self.assertEqual(a_film(turned).picture.rotation, 90)
        self.assertEqual(a_film(video()).picture.rotation, 0)
        self.assertEqual(a_film(video(side_data_list=[{"side_data_type": "DOVI"}])).picture.rotation,
                         0)

    def test_the_name_of_who_wrote_the_picture_track(self):
        self.assertEqual(a_film(video(tags={"handler_name": "VideoHandler"})).picture.handler,
                         "VideoHandler")
        self.assertEqual(a_film(video()).picture.handler, "")

    def test_a_film_written_down_before_these_were_known_is_still_read(self):
        written = media.to_dict(a_film(video(), audio(1)))
        for picture in written["pictures"]:
            del picture["rotation"], picture["handler"]

        self.assertEqual(media.from_dict(written).picture.rotation, 0)

    def test_a_film_written_down_before_its_frames_were_asked_is_not_known(self):
        # What the frames tell decides whether a film may be touched at all, so
        # one remembered without it has to be asked again.
        for missing in ("hdr", "dynamic", "x265_crf"):
            with self.subTest(missing):
                written = media.to_dict(a_film(video(), audio(1)))
                del written["pictures"][0][missing]

                with self.assertRaises(ValueError):
                    media.from_dict(written)

    def test_how_many_bits_each_pixel_format_has(self):
        for pix_fmt, depth in (("yuv420p", 8), ("yuvj420p", 8), ("nv12", 8), ("yuv420p10le", 10),
                               ("p010le", 10), ("yuv444p12le", 12), ("yuv422p10be", 10), ("", 8)):
            with self.subTest(pix_fmt):
                self.assertEqual(a_film(video(pix_fmt=pix_fmt)).picture.depth, depth)

    def test_what_ffprobe_calls_unknown_is_left_empty(self):
        picture = a_film(video(field_order="unknown", color_space="unknown")).picture

        self.assertEqual((picture.field_order, picture.color_space, picture.color_range), ("", "", ""))

    def test_a_cover_is_not_a_picture_to_encode(self):
        film = a_film(video(), audio(1), cover(2))

        self.assertEqual([picture.index for picture in film.pictures], [0])
        self.assertEqual(film.count("video"), 2)

    def test_a_file_without_video_has_no_picture(self):
        film = a_film(audio(0), cover(1))

        self.assertIsNone(film.picture)

    def test_every_stream_with_what_tells_it_apart(self):
        film = a_film(
            video(),
            audio(1, "eac3", "eng", channels=6, bit_rate="768000",
                  disposition={"default": 1, "original": 1}, tags={"language": "eng", "title": "Atmos"}),
            subtitle(2, "subrip", "spa", disposition={"forced": 1, "hearing_impaired": 0}),
            attachment(3, "Arial.ttf"), data(4))

        self.assertEqual([stream.kind for stream in film.streams],
                         ["video", "audio", "subtitle", "attachment", "data"])
        sound = film.streams[1]
        self.assertEqual((sound.index, sound.codec, sound.language, sound.title),
                         (1, "eac3", "eng", "Atmos"))
        self.assertEqual((sound.channels, sound.bit_rate), (6, 768000))
        self.assertEqual(sound.flags, frozenset({"default", "original"}))
        self.assertEqual(film.streams[2].flags, frozenset({"forced"}))
        self.assertEqual(film.streams[3].filename, "Arial.ttf")
        self.assertEqual((film.count("audio"), film.count("attachment")), (1, 1))

    def test_what_mkvmerge_counted_stands_in_for_what_ffprobe_does_not_know(self):
        film = a_film(video(tags={"BPS": "5702932", "NUMBER_OF_FRAMES": "68605"}),
                      audio(1, tags={"language": "eng", "BPS-eng": "128000"}))

        self.assertEqual((film.picture.bit_rate, film.picture.frames), (5702932, 68605))
        self.assertEqual(film.streams[1].bit_rate, 128000)

    def test_what_the_container_counted_wins(self):
        film = a_film(video(bit_rate="2002148", nb_frames="144839",
                            tags={"BPS": "1", "NUMBER_OF_FRAMES": "1"}))

        self.assertEqual((film.picture.bit_rate, film.picture.frames), (2002148, 144839))

    def test_the_counts_mkvmerge_left_on_the_picture_are_listed(self):
        """They describe the old picture, so they must not travel to the new file."""
        film = a_film(video(tags={"language": "jpn", "BPS": "1", "DURATION": "00:24:02.0",
                                  "NUMBER_OF_BYTES-eng": "9", "_STATISTICS_TAGS": "BPS",
                                  "title": "BD"}))

        self.assertEqual(sorted(film.picture.stale_tags),
                         ["BPS", "DURATION", "NUMBER_OF_BYTES-eng", "_STATISTICS_TAGS"])

    def test_who_encoded_the_picture(self):
        self.assertEqual(a_film(video(tags={"ENCODER": "Lavc59.48.100 libx265"})).picture.encoder,
                         "Lavc59.48.100 libx265")
        self.assertEqual(a_film(video(tags={"encoder": "Lavc60 libx265"})).picture.encoder,
                         "Lavc60 libx265")

    def test_dolby_vision_is_seen(self):
        plain = a_film(video())
        dolby = a_film(video(side_data_list=[{"side_data_type": "DOVI configuration record",
                                              "dv_profile": 5}]))

        self.assertFalse(plain.picture.dolby_vision)
        self.assertTrue(dolby.picture.dolby_vision)

    def test_the_kind_of_light(self):
        for transfer, side, light in (("bt709", [], ""), ("smpte2084", [], "HDR10"),
                                      ("arib-std-b67", [], "HLG"),
                                      ("smpte2084", [{"side_data_type": "DOVI configuration record"}],
                                       "Dolby Vision")):
            with self.subTest(transfer=transfer, side=side):
                picture = a_film(video(color_transfer=transfer, side_data_list=side)).picture
                self.assertEqual(picture.light, light)

    def test_interlaced_pictures_are_told_apart(self):
        for order, interlaced in (("tt", True), ("bb", True), ("tb", True), ("bt", True),
                                  ("progressive", False), ("unknown", False)):
            with self.subTest(order):
                self.assertEqual(a_film(video(field_order=order)).picture.interlaced, interlaced)

    def test_the_frames_per_second_as_a_number(self):
        self.assertAlmostEqual(a_film(video(avg_frame_rate="24000/1001")).picture.fps, 23.976, 3)
        self.assertEqual(a_film(video(avg_frame_rate="0/0", r_frame_rate="25/1")).picture.fps, 25.0)
        self.assertEqual(a_film(video(avg_frame_rate="0/0", r_frame_rate="0/0")).picture.fps, 0.0)


class HowMuchOfTheFileIsPicture(unittest.TestCase):
    def test_the_known_rate_of_the_picture(self):
        film = a_film(video(bit_rate="4000000"), audio(1), duration=1000, size=GB)

        self.assertEqual(film.video_bit_rate, 4000000)

    def test_without_it_what_is_left_after_the_sound(self):
        film = a_film(video(), audio(1, bit_rate="1000000"), audio(2, bit_rate="500000"),
                      duration=1000, size=1_000_000_000)

        self.assertEqual(film.video_bit_rate, 8_000_000 - 1_500_000)

    def test_never_less_than_nothing(self):
        film = a_film(video(), audio(1, bit_rate="9000000"), duration=1000, size=1_000_000_000)

        self.assertEqual(film.video_bit_rate, 0)

    def test_nothing_is_known_of_a_file_without_duration(self):
        self.assertEqual(a_film(video(), duration=0).video_bit_rate, 0)

    def test_the_share_of_the_file_the_picture_takes(self):
        film = a_film(video(bit_rate="6000000"), audio(1), duration=1000, size=1_000_000_000)

        self.assertAlmostEqual(film.video_share, 0.75)

    def test_the_share_is_never_more_than_the_whole_file(self):
        film = a_film(video(bit_rate="16000000"), duration=1000, size=1_000_000_000)

        self.assertEqual(film.video_share, 1.0)


class FilesFfprobeCannotRead(unittest.TestCase):
    def test_no_answer_is_no_video(self):
        for answer in ({}, {"streams": []}, {"streams": [video()]}, {"format": {}}):
            with self.subTest(answer):
                with self.assertRaises(media.Unreadable):
                    media.read(answer, Path("x.mkv"), 10)


class AskingFfprobe(unittest.TestCase):
    def test_the_question(self):
        command = media.probe_command("C:/tools/ffprobe.exe", Path("D:/films/a b.mkv"))

        self.assertEqual(command[0], "C:/tools/ffprobe.exe")
        self.assertEqual(command[-1], str(Path("D:/films/a b.mkv")))
        for word in ("-show_format", "-show_streams", "-show_chapters", "json"):
            self.assertIn(word, command)

    def test_the_answer_becomes_a_video(self):
        asked = []

        def run(command):
            asked.append(command)
            return '{"streams": [{"index": 0, "codec_type": "video", "codec_name": "h264"}], ' \
                   '"format": {"format_name": "avi", "duration": "10.0"}}'

        film = media.probe("ffprobe", Path("D:/a.avi"), size=77, run=run)

        self.assertEqual((film.container, film.size, film.picture.codec), ("avi", 77, "h264"))
        self.assertEqual(asked, [media.probe_command("ffprobe", Path("D:/a.avi"))])

    def test_an_answer_that_is_not_json_is_an_unreadable_file(self):
        with self.assertRaises(media.Unreadable):
            media.probe("ffprobe", Path("D:/a.avi"), size=1, run=lambda command: "")


MASTERING = {"side_data_type": "Mastering display metadata", "red_x": "34000/50000",
             "red_y": "16000/50000", "white_point_x": "15635/50000",
             "min_luminance": "10/10000", "max_luminance": "10000000/10000"}
LEVELS = {"side_data_type": "Content light level metadata", "max_content": 783, "max_average": 67}
SCENE_BY_SCENE = {"side_data_type": "HDR Dynamic Metadata SMPTE2094-40 (HDR10+)",
                  "application version": 1}


def ffprobe_of(picture: dict, first_frame) -> tuple:
    """A stand-in for ffprobe, and the list of what it was asked."""
    asked = []

    def run(command):
        asked.append(command)
        if "-show_frames" in command:
            return first_frame if isinstance(first_frame, str) else json.dumps(
                {"frames": [{"side_data_list": first_frame}]})
        return json.dumps(told(picture, audio(1)))
    return run, asked


class TheLightAnHdrFilmWasMadeFor(unittest.TestCase):
    def probe(self, picture: dict, first_frame=()):
        run, asked = ffprobe_of(picture, list(first_frame) if not isinstance(first_frame, str)
                                else first_frame)
        return media.probe("ffprobe", Path("D:/films/a.mkv"), size=GB, run=run), asked

    def test_an_ordinary_film_is_asked_about_once(self):
        film, asked = self.probe(video())

        self.assertEqual(len(asked), 1)
        self.assertEqual((film.picture.hdr, film.picture.dynamic), ("", False))

    def test_an_hdr_film_is_asked_for_its_first_frame(self):
        film, asked = self.probe(video(2, codec_name="hevc", color_transfer="smpte2084"),
                                 [MASTERING, LEVELS])

        self.assertEqual(len(asked), 2)
        for word in ("-show_frames", "-read_intervals", "%+#1", "-select_streams", "2"):
            self.assertIn(word, asked[1])
        self.assertEqual(asked[1][-1], str(Path("D:/films/a.mkv")))
        self.assertTrue(film.picture.hdr)
        self.assertEqual(film.picture.light, "HDR10")

    def test_light_told_scene_by_scene_is_hdr10_plus(self):
        film, _asked = self.probe(video(codec_name="hevc", color_transfer="smpte2084"),
                                  [MASTERING, LEVELS, SCENE_BY_SCENE])

        self.assertTrue(film.picture.dynamic)
        self.assertEqual(film.picture.light, "HDR10+")

    def test_the_same_light_written_another_way_is_the_same(self):
        hdr = video(codec_name="hevc", color_transfer="smpte2084")
        short = dict(MASTERING, red_x="17/25", red_y="8/25", white_point_x="3127/10000",
                     min_luminance="1/1000", max_luminance="1000/1")
        other = dict(MASTERING, max_luminance="4000/1")

        one, _ = self.probe(hdr, [MASTERING, LEVELS])
        same, _ = self.probe(hdr, [LEVELS, short])
        another, _ = self.probe(hdr, [other, LEVELS])

        self.assertEqual(one.picture.hdr, same.picture.hdr)
        self.assertNotEqual(one.picture.hdr, another.picture.hdr)

    def test_dolby_vision_is_not_asked_again(self):
        dolby = video(codec_name="hevc", color_transfer="smpte2084",
                      side_data_list=[{"side_data_type": "DOVI configuration record"}])

        _film, asked = self.probe(dolby, [MASTERING])

        self.assertEqual(len(asked), 1)

    def test_a_first_frame_that_cannot_be_read_tells_nothing(self):
        film, _asked = self.probe(video(codec_name="hevc", color_transfer="smpte2084"), "")

        self.assertEqual((film.picture.hdr, film.picture.dynamic, film.picture.light),
                         ("", False, "HDR10"))


X265_SAYS = ("\x00\x00\x01N\x01\x05\ufffdx265 (build 216) - 4.2+3-3f4120d:[Windows][GCC 15.2.0]"
             "[64 bit] 10bit - H.265/HEVC codec - Copyright 2013-2018 (c) Multicoreware, Inc - "
             "Licensed under GNU GPL v2 - http://x265.org - options: cpuid=1111039 frame-threads=4 "
             "no-wpp ref=4 rc-lookahead=25 bframes=4 {how} qcomp=0.60 aq-mode=2 sao\ufffd\x00\x00\x01&")


class WhoMadeAnHevcPicture(unittest.TestCase):
    """x265 writes its settings inside the picture, where no remux removes them."""

    def probe(self, picture: dict, says: str = "", ffmpeg: str | None = "C:/t/ffmpeg.exe",
              first_frame=()):
        asked = []

        def run(command):
            asked.append(command)
            if command[0] == "C:/t/ffmpeg.exe":
                return says
            if "-show_frames" in command:
                return json.dumps({"frames": [{"side_data_list": list(first_frame)}]})
            return json.dumps(told(picture, audio(1)))
        film = media.probe("ffprobe", Path("D:/films/a.mkv"), size=GB, run=run, ffmpeg=ffmpeg)
        return film, asked

    def test_an_hevc_film_that_names_no_encoder_is_asked_what_is_written_in_it(self):
        film, asked = self.probe(video(3, codec_name="hevc"),
                                 X265_SAYS.format(how="rc=crf mbtree crf=22.0"))

        self.assertEqual(len(asked), 2)
        self.assertEqual(asked[1][0], "C:/t/ffmpeg.exe")
        for word in ("0:3", "copy", "hevc", str(Path("D:/films/a.mkv"))):
            self.assertIn(word, asked[1])
        self.assertEqual(film.picture.x265_crf, 22.0)

    def test_nothing_is_asked_when_the_answer_would_change_nothing(self):
        signed = X265_SAYS.format(how="rc=crf crf=22.0")
        for name, picture, ffmpeg in (
                ("another codec", video(), "C:/t/ffmpeg.exe"),
                ("ffmpeg says x265", video(codec_name="hevc",
                                           tags={"ENCODER": "Lavc62.28.101 libx265"}),
                 "C:/t/ffmpeg.exe"),
                ("ffmpeg says nvenc", video(codec_name="hevc",
                                            tags={"ENCODER": "Lavc62.28.101 hevc_nvenc"}),
                 "C:/t/ffmpeg.exe"),
                ("no ffmpeg at hand", video(codec_name="hevc"), None)):
            with self.subTest(name):
                film, asked = self.probe(picture, signed, ffmpeg)

                self.assertEqual(len(asked), 1)
                self.assertEqual(film.picture.x265_crf, 0.0)

    def test_a_picture_that_tells_no_crf(self):
        for name, says in (("made to a size", X265_SAYS.format(how="rc=abr bitrate=3000")),
                           ("another encoder", "\x00\x00\x01@\x01\x0c\ufffd\x00"), ("nothing", "")):
            with self.subTest(name):
                film, _asked = self.probe(video(codec_name="hevc"), says)

                self.assertEqual(film.picture.x265_crf, 0.0)

    def test_an_hdr_film_is_asked_both_things(self):
        film, asked = self.probe(video(codec_name="hevc", color_transfer="smpte2084"),
                                 X265_SAYS.format(how="rc=crf crf=16.0"), first_frame=[MASTERING])

        self.assertEqual(len(asked), 3)
        self.assertTrue(film.picture.hdr)
        self.assertEqual(film.picture.x265_crf, 16.0)

    def test_what_ffmpeg_says_it_made_the_picture_with(self):
        for encoder, codec, made in (("Lavc62.28.101 hevc_nvenc", "hevc", "NVENC"),
                                     ("Lavc60.16.101 libx265", "hevc", "x265"),
                                     ("x265 3.2.1+1-d8c36a94", "hevc", ""), ("", "hevc", ""),
                                     ("Lavc60.16.101 libx264", "h264", "")):
            with self.subTest(encoder):
                film = a_film(video(codec_name=codec, tags={"ENCODER": encoder}))

                self.assertEqual(film.picture.remade_with, made)


if __name__ == "__main__":
    unittest.main()
