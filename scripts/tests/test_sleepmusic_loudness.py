"""Risk, naming, processing and file protection."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sleepmusic_loudness as music


def reading(i=-38.6, tp=-22.12, lra=10.6):
    return dict(input_i=str(i), input_tp=str(tp), input_lra=str(lra))


class RiskTests(unittest.TestCase):
    def test_high_takes_precedence(self):
        for values in (reading(-55), reading(-50), reading(lra=1.5), reading(tp="nan"), {}):
            self.assertEqual(music.assess_risk(values, "mix"), "high")
        self.assertEqual(music.assess_risk(reading(), "stem"), "high")

    def test_uncertain_and_near_target_require_review(self):
        for values in (reading(-30), reading(-35), reading(-23.72, -7.84, 18),
                       reading(lra=15.9), reading(tp=-10), reading(lra=3)):
            self.assertEqual(music.assess_risk(values, "mix"), "medium")
        self.assertEqual(music.assess_risk(reading()), "medium")
        self.assertEqual(music.assess_risk(reading(), "mix", quiet_edges=True), "medium")

    def test_verified_quiet_mix(self):
        for values in (reading(), reading(-49.99, -10.01, 6), reading(lra=14)):
            self.assertEqual(music.assess_risk(values, "mix"), "low")

    def test_titles(self):
        stamp = "202612141900"
        for src, name in (("_scratch/proof/Spring.wav", "Spring"),
                          ("_scratch/proof/Winter.wav", "Winter"),
                          ("待处理音频/Rain-20260618.wav", "Rain"),
                          ("exports/Rain-202606181200.wav", "Rain"),
                          ("audio_generation/sleepmusic/lofi/Valley/Final.wav", "Valley")):
            self.assertEqual(music.output_name(Path(src), stamp).name, f"{name}-{stamp}.mp3")


class RenderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.src = Path(folder.name) / "Rain.wav"
        self.src.write_bytes(b"source")
        self.out = self.src.with_suffix(".mp3")
        self.run = self.mock("run")
        self.src_read = self.mock("measure", reading())
        self.mock("find_exe", "ffmpeg")
        self.mock("probe", {"streams": [{"channels": 2}]})
        self.mock("print_report")

    def mock(self, name, response=None):
        target = patch.object(music, name, return_value=response)
        self.addCleanup(target.stop)
        return target.start()

    def render(self, **kwargs):
        return music.render(self.src, -20, -2, 11, 44100, self.out, None, False, **kwargs)

    def test_only_low_mix_auto_renders(self):
        for kwargs in ({}, {"kind": "stem"}, {"kind": "mix", "quiet_edges": True},
                       {"kind": "mix", "gain_db": 1}):
            with self.assertRaises(SystemExit):
                self.render(**kwargs)
        self.src_read.return_value = reading(-55)
        with self.assertRaises(SystemExit):
            self.render(kind="mix")
        self.run.assert_not_called()
        self.src_read.return_value = reading()
        self.render(kind="mix")
        args = self.run.call_args.args[0]
        self.assertIn("-n", args)
        self.assertTrue(args[args.index("-af") + 1].startswith("loudnorm="))

    def test_confirmed_linear_gain(self):
        self.render(confirmed=True, gain_db=1.5)
        args = self.run.call_args.args[0]
        self.assertEqual(args[args.index("-af") + 1], "volume=1.5dB")
        self.assertNotIn("-y", args)

    def test_gain_ceiling(self):
        self.src_read.return_value = reading(-23, -3, 18)
        for gain in (1.5, float("nan"), float("inf")):
            with self.assertRaises(SystemExit):
                self.render(confirmed=True, gain_db=gain)
        self.run.assert_not_called()

    def test_protect_files(self):
        self.out.write_bytes(b"earlier")
        with self.assertRaises(SystemExit):
            self.render(confirmed=True)
        for out in (None, self.src):
            with self.assertRaises(SystemExit):
                music.render(self.src, -20, -2, 11, 44100, out, None, True, confirmed=True)
        self.run.assert_not_called()
        self.assertEqual(self.src.read_bytes(), b"source")
        self.assertEqual(self.out.read_bytes(), b"earlier")
