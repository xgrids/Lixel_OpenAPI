"""Render check of the 3D view on a real display (not part of the unittest run).

Replays a recorded pcl_raw.bin through the pipeline into LioViewerPanel, saves a screenshot of
the GL scene and prints what is on screen. The Qt offscreen platform cannot render OpenGL
widgets, so run this with a real X display:

    DISPLAY=:1 xpanel/venv/bin/python xpanel/tests/render_check.py \\
        --replay <pcl_raw.bin> --out <screenshot.png> [--big]

--big also fills the map with 2 million random points and times one redraw of it.
Exit status 0 means: the scene was drawn, the screenshot has non-background pixels, and the
numbers on screen match the pipeline statistics.
"""
import argparse
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from openapi_xpanel.gui.controller import PanelController  # noqa: E402
from openapi_xpanel.gui.lio_viewer_panel import LioViewerPanel  # noqa: E402
from tests.helpers import make_pose_payload, read_replay  # noqa: E402

BACKGROUND = (22, 24, 30)


def pump(app, seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def count_non_background(image):
    image = image.convertToFormat(image.Format.Format_RGB32)
    ptr = image.constBits()
    arr = np.frombuffer(ptr, dtype=np.uint8).reshape(image.height(), image.bytesPerLine() // 4, 4)
    arr = arr[:, :image.width(), :]
    bgr = arr[:, :, :3]  # little endian RGB32 is B, G, R, A in memory
    bg = np.array([BACKGROUND[2], BACKGROUND[1], BACKGROUND[0]], dtype=np.uint8)
    diff = np.abs(bgr.astype(np.int16) - bg.astype(np.int16)).sum(axis=2)
    return int((diff > 30).sum())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replay", default=os.environ.get("XPANEL_LIO_REPLAY", ""))
    ap.add_argument("--out", required=True)
    ap.add_argument("--big", action="store_true")
    args = ap.parse_args()
    if not args.replay or not os.path.isfile(args.replay):
        print("RENDER_CHECK_FAIL no replay file (--replay or XPANEL_LIO_REPLAY)")
        return 2

    app = QApplication(sys.argv)
    controller = PanelController()
    panel = LioViewerPanel(controller)
    panel.resize(1000, 760)
    panel.show()
    pump(app, 0.5)
    if panel._view is None:
        print("RENDER_CHECK_FAIL no GL view: %s" % panel.unavailable_text())
        return 1

    payloads = [p for _ts, p in read_replay(args.replay)]
    pipe = panel.pipeline
    pipe.start()
    center = (2.0, 2.0)
    for i, payload in enumerate(payloads):
        pipe.submit_pcl(payload)
        a = 2 * math.pi * i / len(payloads)
        pipe.submit_pose(make_pose_payload(
            center[0] + 3.0 * math.cos(a), center[1] + 3.0 * math.sin(a), 1.0,
            q=(0.0, 0.0, math.sin(a / 2 + math.pi / 4), math.cos(a / 2 + math.pi / 4)),
            seq=i + 1, stamp=i + 1))
        pump(app, 0.01)
    end = time.monotonic() + 10
    while pipe.stats().frames < len(payloads) and time.monotonic() < end:
        pump(app, 0.02)
    pump(app, 1.5)  # let the redraw timer and throttles settle
    panel._refresh(force=True)
    pump(app, 1.0)

    st = pipe.stats()
    view = panel._view
    image = view.grab_image()
    if not image.save(args.out):
        print("RENDER_CHECK_FAIL cannot save %s" % args.out)
        return 1
    drawn = count_non_background(image)
    print("pipeline: frames=%d poses=%d map_points=%d trajectory_points=%d bad=%d dropped=%d" % (
        st.frames, st.poses, st.map_points, st.trajectory_points, st.bad_frames, st.queue_dropped))
    print("on screen: frame_points=%d map_points=%d trajectory_points=%d" % (
        view.frame_points_shown, view.map_points_shown, view.track_points_shown))
    print("screenshot: %s size=%dx%d non_background_pixels=%d" % (
        args.out, image.width(), image.height(), drawn))
    print("status: %s" % panel._status_label.text().replace("\n", " / "))

    ok = (st.frames == len(payloads) and view.map_points_shown == st.map_points
          and view.frame_points_shown == st.frame_points
          and view.track_points_shown == st.trajectory_points and view.track_points_shown > 1
          and drawn > 1000)

    # follow device and fit view must work without errors
    panel._follow_check.setChecked(True)
    panel._refresh(force=True)
    panel._fit_btn.click()
    pump(app, 0.3)
    panel._follow_check.setChecked(False)

    if args.big:
        rng = np.random.default_rng(3)
        pipe.configure_map(0.1, 2_000_000)
        pos = rng.uniform(-300.0, 300.0, size=(2_300_000, 3))
        pipe.map.add(pos, np.full(len(pos), 100, dtype=np.uint8))
        began = time.monotonic()
        panel._refresh(force=True)
        redraw = time.monotonic() - began
        began = time.monotonic()
        big_image = view.grab_image()
        render = time.monotonic() - began
        print("big map: points=%d full=%s refresh(UI thread)=%.0f ms render+readback=%.0f ms "
              "non_background_pixels=%d" % (
                  view.map_points_shown, pipe.map.full, redraw * 1000, render * 1000,
                  count_non_background(big_image)))
        ok = ok and view.map_points_shown == 2_000_000

    panel.shutdown()
    print("RENDER_CHECK_OK" if ok else "RENDER_CHECK_FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
