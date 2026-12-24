"""protobuf runs on upb (C implementation) unless the environment asks otherwise."""
import os
import subprocess
import sys
import unittest

from tests.helpers import replay_path

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_CODE = """
import sys
from example.core import ProtoCodec
from google.protobuf.internal import api_implementation
print("IMPL=" + api_implementation.Type())
path = sys.argv[1] if len(sys.argv) > 1 else ""
if path:
    from tests.helpers import read_replay
    from openapi_xpanel.viewer.decode import decode_pcl
    codec = ProtoCodec()
    n = 0
    for i, (_ts, payload) in enumerate(read_replay(path)):
        if i == 5:
            break
        n += len(decode_pcl(codec, payload).xyz)
    print("POINTS=%d" % n)
"""


def run_child(*args):
    env = dict(os.environ)
    env.pop("PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION", None)
    env.pop("PYTHONPATH", None)
    env["PYTHONPATH"] = _ROOT
    out = subprocess.run([sys.executable, "-c", _CODE, *args], cwd=_ROOT, env=env,
                         capture_output=True, text=True, timeout=120)
    return out


class UpbDefaultTest(unittest.TestCase):
    def test_no_forced_pure_python(self):
        out = run_child()
        self.assertEqual(out.returncode, 0, out.stderr)
        impl = [ln for ln in out.stdout.splitlines() if ln.startswith("IMPL=")][0][5:]
        print("\nprotobuf implementation without the environment variable: %s" % impl)
        try:
            import google._upb._message  # noqa: F401
        except ImportError:
            self.skipTest("this protobuf has no upb extension; implementation is %s" % impl)
        self.assertEqual(impl, "upb")

    def test_environment_variable_still_falls_back(self):
        env = dict(os.environ, PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION="python",
                   PYTHONPATH=_ROOT)
        out = subprocess.run([sys.executable, "-c", _CODE], cwd=_ROOT, env=env,
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("IMPL=python", out.stdout)

    def test_replay_frames_decode_in_child(self):
        path = replay_path()
        if path is None:
            self.skipTest("set XPANEL_LIO_REPLAY to a recorded pcl_raw.bin to run this case")
        out = run_child(path)
        self.assertEqual(out.returncode, 0, out.stderr)
        points = [ln for ln in out.stdout.splitlines() if ln.startswith("POINTS=")][0]
        self.assertGreater(int(points[7:]), 0)


if __name__ == "__main__":
    unittest.main()
