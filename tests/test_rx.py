"""Tests without the adapter:  python3 -m unittest discover tests
The end-to-end tests need the built tools (python3 build.py); they are skipped without them."""
import io, json, os, subprocess, sys, tempfile, threading, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rank, rx  # noqa: E402

BUILT = all(os.path.exists(os.path.join(rx.BIN, n + rx.EXE)) for n in ("kp_sim", "kp_gen"))


def spectrum_line(busy_mhz=None):
    """A sweep line 5635..5955 MHz, flat except around busy_mhz."""
    db = [0.0 if busy_mhz is None or abs(5635 + k * 0.5 - busy_mhz) > 8 else 30.0 for k in range(641)]
    return "spectrum: " + json.dumps({"first_mhz": 5635.0, "bin_mhz": 0.5, "db": db})


class Rank(unittest.TestCase):
    def test_busy_channel_ranks_last(self):
        rows = rank.rank([spectrum_line(5769)])
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[-1][0], "R4")

    def test_unmeasured_bins_are_skipped(self):
        line = "spectrum: " + json.dumps({"first_mhz": 5650.0, "bin_mhz": 0.5, "db": [None, 1.0, 2.0] * 6})
        self.assertEqual([r[0] for r in rank.rank([line])], ["R1"])

    def test_no_spectrum(self):
        self.assertEqual(rank.rank(["nothing here", "spectrum: {broken"]), [])


class Adapter(unittest.TestCase):
    def test_finds_known_id_only(self):
        with tempfile.TemporaryDirectory() as root:
            for name, vid, pid in (("1-1", "046d", "c548"), ("2-4", "2357", "012d")):
                os.makedirs(os.path.join(root, name))
                for f, v in (("idVendor", vid), ("idProduct", pid)):
                    with open(os.path.join(root, name, f), "w") as out:
                        out.write(v + "\n")
            self.assertEqual(os.path.basename(rx.find_adapter(root)), "2-4")
        self.assertIsNone(rx.find_adapter("/nonexistent"))


class FakeRecorder:
    made = []

    def __init__(self, *size):
        self.frames, self.closed = [], False
        FakeRecorder.made.append(self)

    def add(self, frame):
        self.frames.append(bytes(frame))

    def close(self):
        self.closed = True


class Pump(unittest.TestCase):
    W, H = 4, 2  # 32 bytes a frame

    def pump(self, data, flag):
        FakeRecorder.made = []
        out = io.BytesIO()
        with mock.patch.object(rx, "REC_FLAG", flag):
            rx.pump(io.BytesIO(data), out, self.W, self.H, 60, recorder=FakeRecorder)
        return out.getvalue()

    def test_passes_whole_frames_only(self):
        self.assertEqual(self.pump(bytes(32 * 3 + 5), "/nonexistent"), bytes(32 * 3))
        self.assertEqual(FakeRecorder.made, [])

    def test_records_while_flag_exists(self):
        with tempfile.NamedTemporaryFile() as flag:
            self.pump(bytes(32 * 2), flag.name)
        rec, = FakeRecorder.made
        self.assertEqual(len(rec.frames), 2)
        self.assertTrue(rec.closed)


class Commands(unittest.TestCase):
    def test_rec_on_off(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rx, "RECDIR", d), \
                mock.patch.object(rx, "REC_FLAG", os.path.join(d, ".on")):
            self.assertEqual(rx.main(["rec", "on"]), 0)
            self.assertTrue(os.path.exists(rx.REC_FLAG))
            self.assertEqual(rx.main(["rec", "off"]), 0)
            self.assertFalse(os.path.exists(rx.REC_FLAG))

    def test_watch_arguments(self):
        with mock.patch.object(rx, "show", return_value=0) as show:
            rx.main(["watch", "5769", "pal", "--comb"])
            show.assert_called_with(["--watch", "5769", "--comb"], True)
            rx.main(["scan"])
            show.assert_called_with(["--scan"], False)

    def test_watch_needs_a_frequency(self):
        self.assertEqual(rx.main(["watch"]), 2)


@unittest.skipUnless(BUILT, "tools not built")
class Simulator(unittest.TestCase):
    """A made-up transmitter on R4, played back through the real radio code."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        prefix = os.path.join(cls.dir.name, "r4")
        subprocess.run([rx.tool("kp_gen"), prefix, "--frames", "30", "--cnr", "35"], check=True,
                       capture_output=True)
        cls.env = dict(os.environ, KP_SIM_FILE=prefix + ".cs16")

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_watch_gives_colour_frames(self):
        frame = 720 * 484 * 4
        kp = subprocess.Popen([rx.tool("kp_sim"), "--watch", "5769", "--frames"], env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        guard = threading.Timer(60, kp.kill); guard.start()
        data = kp.stdout.read(frame * 60)
        kp.stdout.close(); rx.stop(kp); guard.cancel()
        self.assertEqual(len(data), frame * 60)
        last = data[-frame:]
        self.assertTrue(any(last[i] != last[i + 1] for i in range(0, frame, 4)), "picture is grey")

    def test_sweep_ranks_r4_as_busy(self):
        kp = subprocess.Popen([rx.tool("kp_sim"), "--sweep", "5635", "5955"], env=self.env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        timer = threading.Timer(8, rx.stop, [kp]); timer.start()
        rows = rank.rank(list(kp.stdout))
        timer.cancel(); kp.stdout.close()
        self.assertIn("R4", [r[0] for r in rows[-2:]])


if __name__ == "__main__":
    unittest.main()
