import ctypes
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from h265_compressor.core import process
from h265_compressor.core.process import Control, Progress, Stopped, ToolFailed


def python(script: str) -> list[str]:
    """A command that stands in for ffmpeg."""
    return [sys.executable, "-I", "-u", "-c", script]


TICKING = ("import time\n"
           "n = 0\n"
           "while True:\n"
           "    n += 1\n"
           "    print(f'frame={n}')\n"
           "    print('progress=continue')\n"
           "    time.sleep(0.02)\n")


class ReadingWhatFfmpegTellsOfItsProgress(unittest.TestCase):
    def test_a_block_becomes_one_report(self):
        reader = process.ProgressReader()
        reports = [reader.feed(line) for line in (
            "frame=120", "fps=14.25", "bitrate=3420.1kbits/s", "total_size=2137500",
            "out_time_us=5005000", "out_time=00:00:05.005000", "dup_frames=0", "drop_frames=2",
            "speed=0.594x", "progress=continue")]

        self.assertEqual(reports[:-1], [None] * 9)
        self.assertEqual(reports[-1], Progress(frame=120, fps=14.25, seconds=5.005, size=2137500,
                                               dup=0, drop=2, speed=0.594, done=False))

    def test_the_last_block_says_it_is_the_last(self):
        reader = process.ProgressReader()
        reader.feed("frame=7")

        self.assertTrue(reader.feed("progress=end").done)

    def test_what_ffmpeg_does_not_know_yet_counts_as_nothing(self):
        reader = process.ProgressReader()
        for line in ("frame=3", "fps=0.00", "total_size=N/A", "out_time_us=N/A", "speed=N/A",
                     "garbage", ""):
            reader.feed(line)

        self.assertEqual(reader.feed("progress=continue"),
                         Progress(frame=3, fps=0.0, seconds=0.0, size=0, dup=0, drop=0, speed=0.0,
                                  done=False))

    def test_each_block_keeps_what_the_one_before_knew(self):
        reader = process.ProgressReader()
        reader.feed("frame=3")
        reader.feed("total_size=100")
        reader.feed("progress=continue")
        reader.feed("frame=9")

        self.assertEqual(reader.feed("progress=continue").size, 100)


class RunningATool(unittest.TestCase):
    def test_a_command_that_ends_well(self):
        told = []

        last = process.run(python("print('frame=5'); print('progress=end')"), on_progress=told.append)

        self.assertEqual(last.frame, 5)
        self.assertEqual([report.frame for report in told], [5])

    def test_a_command_that_tells_nothing(self):
        self.assertIsNone(process.run(python("pass")))

    def test_a_command_that_fails_says_what_ffmpeg_said(self):
        script = "import sys; sys.stderr.write('No such file or directory\\n'); sys.exit(3)"

        with self.assertRaises(ToolFailed) as raised:
            process.run(python(script))

        self.assertEqual(raised.exception.code, 3)
        self.assertIn("No such file or directory", raised.exception.said)

    def test_only_the_end_of_a_long_complaint_is_kept(self):
        script = ("import sys\n"
                  "for n in range(5000): sys.stderr.write(f'line {n} ' + 'x' * 80 + '\\n')\n"
                  "sys.exit(1)")

        with self.assertRaises(ToolFailed) as raised:
            process.run(python(script))

        self.assertIn("line 4999", raised.exception.said)
        self.assertNotIn("line 10 ", raised.exception.said)
        self.assertLess(len(raised.exception.said), 5000)

    def test_it_runs_in_the_folder_asked(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            process.run(python("open('here.txt', 'w').close()"), cwd=folder)

            import os
            self.assertTrue(os.path.exists(os.path.join(folder, "here.txt")))

    def test_a_program_that_is_not_there(self):
        with self.assertRaises(ToolFailed) as raised:
            process.run(["Z:/no/such/ffmpeg.exe", "-version"])

        self.assertIn("ffmpeg.exe", raised.exception.said)


class StoppingAndPausing(unittest.TestCase):
    def run_ticking(self, control, told):
        def work():
            try:
                process.run(python(TICKING), on_progress=told.append, control=control)
            except Stopped:
                told.append("stopped")
        thread = threading.Thread(target=work)
        thread.start()
        return thread

    def wait_for_reports(self, told, at_least=3):
        limit = time.monotonic() + 10
        while len(told) < at_least and time.monotonic() < limit:
            time.sleep(0.01)
        self.assertGreaterEqual(len(told), at_least)

    def test_stopping_ends_the_tool_at_once(self):
        control, told = Control(), []
        thread = self.run_ticking(control, told)
        self.wait_for_reports(told)

        control.stop()
        thread.join(5)

        self.assertFalse(thread.is_alive())
        self.assertEqual(told[-1], "stopped")

    def test_a_stop_asked_before_the_tool_starts_is_kept(self):
        control = Control()
        control.stop()

        with self.assertRaises(Stopped):
            process.run(python("print('frame=1'); print('progress=end')"), control=control)

    def test_a_stop_is_forgotten_when_cleared(self):
        control = Control()
        control.stop()
        control.clear()

        self.assertEqual(process.run(python("print('frame=1'); print('progress=end')"),
                                     control=control).frame, 1)

    def test_a_paused_tool_does_nothing_until_resumed(self):
        control, told = Control(), []
        thread = self.run_ticking(control, told)
        try:
            self.wait_for_reports(told)

            control.pause()
            time.sleep(0.2)  # what was already on its way arrives
            seen = len(told)
            time.sleep(0.4)
            self.assertLessEqual(len(told) - seen, 1)
            self.assertTrue(control.paused)

            control.resume()
            self.wait_for_reports(told, seen + 5)
            self.assertFalse(control.paused)
        finally:
            control.stop()
            thread.join(5)

    def test_a_paused_tool_can_be_stopped(self):
        control, told = Control(), []
        thread = self.run_ticking(control, told)
        self.wait_for_reports(told)

        control.pause()
        control.stop()
        thread.join(5)

        self.assertFalse(thread.is_alive())

    def test_a_pause_asked_between_two_tools_holds_the_next_one(self):
        control = Control()
        control.pause()
        told = []
        thread = self.run_ticking(control, told)
        try:
            time.sleep(0.6)
            self.assertLessEqual(len(told), 1)

            control.resume()
            self.wait_for_reports(told)
        finally:
            control.stop()
            thread.join(5)


def alive(pid: int) -> bool:
    synchronize, still_running = 0x100000, 258
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = kernel32.OpenProcess(synchronize, False, pid)
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == still_running
    finally:
        kernel32.CloseHandle(handle)


@unittest.skipUnless(sys.platform == "win32", "only Windows ties a tool to its program")
class WhenTheProgramIsKilled(unittest.TestCase):
    def test_the_tool_it_was_running_dies_with_it(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        told = Path(folder.name) / "pid"
        tool = ("import os, time\n"
                f"open({str(told)!r}, 'w').write(str(os.getpid()))\n"
                "time.sleep(60)\n")
        program = subprocess.Popen([sys.executable, "-c",
                                    "import sys\n"
                                    "from h265_compressor.core import process\n"
                                    f"process.run([sys.executable, '-I', '-c', {tool!r}])\n"])
        self.addCleanup(program.kill)
        limit = time.monotonic() + 10
        while not (told.exists() and told.read_text().strip()) and time.monotonic() < limit:
            time.sleep(0.05)
        pid = int(told.read_text())
        self.addCleanup(subprocess.run, ["taskkill", "/F", "/PID", str(pid)],
                        capture_output=True)

        program.kill()
        program.wait()
        limit = time.monotonic() + 5
        while alive(pid) and time.monotonic() < limit:
            time.sleep(0.05)

        self.assertFalse(alive(pid))


if __name__ == "__main__":
    unittest.main()
