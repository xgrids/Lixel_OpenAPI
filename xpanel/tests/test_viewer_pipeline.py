"""viewer.pipeline: queue, decode thread, accumulation, trajectory, and the recorded replay."""
import math
import threading
import time
import unittest

import numpy as np

from openapi_xpanel.viewer import pipeline as pipeline_mod
from openapi_xpanel.viewer.pipeline import LioPipeline, Trajectory
from tests.helpers import (
    codec,
    make_pcl_payload,
    make_pose_payload,
    read_replay,
    require_replay,
)


def pcl(seq, stamp=None, n=3, base=0):
    """A small frame whose points are far apart (one voxel each) starting at x = base meters."""
    points = [((base + i) * 1000, 0, 0, 0x10 + i) for i in range(n)]
    return make_pcl_payload(points, seq=seq, stamp=seq * 100 if stamp is None else stamp)


def wait_for(cond, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.005)
    return cond()


class PipelineSyncTest(unittest.TestCase):
    def make(self, **kw):
        self.updates = 0

        def on_update():
            self.updates += 1

        return LioPipeline(codec(), on_update=on_update, **kw)

    def test_frames_accumulate_and_update_is_called_once_per_batch(self):
        p = self.make(voxel_size=0.1, max_points=1000)
        p.submit_pcl(pcl(1, base=0))
        p.submit_pcl(pcl(2, base=10))
        p.submit_pose(make_pose_payload(1, 2, 3, seq=1, stamp=1))
        self.assertEqual(p.process_pending(), 3)
        self.assertEqual(self.updates, 1)
        st = p.stats()
        self.assertEqual((st.frames, st.poses, st.map_points, st.frame_points), (2, 1, 6, 3))
        xyz, inten, ver = p.latest_frame()
        self.assertEqual(xyz.dtype, np.float32)
        self.assertEqual(xyz[:, 0].tolist(), [10.0, 11.0, 12.0])
        self.assertEqual(inten.tolist(), [0x10, 0x11, 0x12])
        pose, _pv = p.latest_pose()
        self.assertEqual(pose.position, (1.0, 2.0, 3.0))
        self.assertGreater(st.last_data_time, 0)

    def test_nothing_queued_does_not_call_update(self):
        p = self.make()
        self.assertEqual(p.process_pending(), 0)
        self.assertEqual(self.updates, 0)
        self.assertIsNone(p.latest_frame())
        self.assertIsNone(p.latest_pose())

    def test_duplicate_seq_stamp_is_skipped(self):
        p = self.make()
        p.submit_pcl(pcl(5))
        p.submit_pcl(pcl(5))  # same (seq, stamp), as an overlapping subscription could deliver
        p.submit_pose(make_pose_payload(seq=1, stamp=7))
        p.submit_pose(make_pose_payload(seq=1, stamp=7))
        p.process_pending()
        st = p.stats()
        self.assertEqual((st.frames, st.poses, st.duplicates), (1, 1, 2))
        p.submit_pcl(pcl(6))
        p.process_pending()
        self.assertEqual(p.stats().frames, 2)

    def test_bad_and_unsupported_frames_are_counted(self):
        p = self.make()
        p.submit_pcl(b"\xff\xff\xff")
        p.submit_pcl(make_pcl_payload([(1, 2, 3, 0)], seq=2, compression="zstd"))
        p.submit_pcl(make_pcl_payload([(1, 2, 3, 0)], seq=3, scaler=-1))
        p.submit_pose(b"\xff\xff\xff")
        p.process_pending()
        st = p.stats()
        self.assertEqual((st.bad_frames, st.unsupported_frames, st.frames, st.poses), (3, 1, 0, 0))

    def test_queue_overflow_drops_oldest_and_counts(self):
        p = self.make()
        total = pipeline_mod.PCL_QUEUE_SIZE + 10
        for i in range(total):
            p.submit_pcl(pcl(i + 1))
        self.assertEqual(p.stats().queue_dropped, 10)
        p.process_pending()
        st = p.stats()
        self.assertEqual(st.frames, pipeline_mod.PCL_QUEUE_SIZE)
        self.assertEqual(p._last_pcl_key[0], total)  # newest frame survived

    def test_reset_map_clears_map_and_trajectory_but_keeps_frame(self):
        p = self.make()
        p.submit_pcl(pcl(1))
        p.submit_pose(make_pose_payload(0, 0, 0, seq=1, stamp=1))
        p.submit_pose(make_pose_payload(5, 0, 0, seq=2, stamp=2))
        p.process_pending()
        self.assertEqual((len(p.map), len(p.trajectory)), (3, 2))
        before = self.updates
        p.reset_map()
        self.assertEqual((len(p.map), len(p.trajectory)), (0, 0))
        self.assertIsNotNone(p.latest_frame())
        self.assertGreater(self.updates, before)

    def test_configure_map_clears_map_only(self):
        p = self.make()
        p.submit_pcl(pcl(1))
        p.submit_pose(make_pose_payload(0, 0, 0, seq=1, stamp=1))
        p.process_pending()
        p.configure_map(0.5, 100)
        self.assertEqual((len(p.map), p.map.voxel_size, p.map.max_points), (0, 0.5, 100))
        self.assertEqual(len(p.trajectory), 1)

    def test_map_full_flag(self):
        p = self.make(voxel_size=0.1, max_points=4)
        p.submit_pcl(pcl(1, n=3))
        p.submit_pcl(pcl(2, n=3, base=10))
        p.process_pending()
        st = p.stats()
        self.assertTrue(st.map_full)
        self.assertEqual(st.map_points, 4)

    def test_reset_all(self):
        p = self.make()
        p.submit_pcl(pcl(1))
        p.submit_pose(make_pose_payload(seq=1, stamp=1))
        p.process_pending()
        p.reset_all()
        st = p.stats()
        self.assertEqual((st.frames, st.poses, st.map_points, st.last_data_time), (0, 0, 0, 0.0))
        self.assertIsNone(p.latest_frame())
        # the same (seq, stamp) is accepted again after a reset
        p.submit_pcl(pcl(1))
        p.process_pending()
        self.assertEqual(p.stats().frames, 1)

    def test_on_update_exception_is_contained(self):
        p = LioPipeline(codec(), on_update=lambda: 1 / 0)
        p.submit_pcl(pcl(1))
        with self.assertLogs("openapi_xpanel.viewer.pipeline", level="ERROR"):
            p.process_pending()
        self.assertEqual(p.stats().frames, 1)


class PipelineThreadTest(unittest.TestCase):
    def test_decode_thread_processes_and_survives_bad_frames(self):
        calls = []
        p = LioPipeline(codec(), on_update=lambda: calls.append(threading.current_thread().name))
        p.start()
        try:
            p.submit_pcl(b"garbage")
            p.submit_pcl(pcl(1))
            self.assertTrue(wait_for(lambda: p.stats().frames == 1))
            p.submit_pcl(pcl(2, base=20))
            self.assertTrue(wait_for(lambda: p.stats().frames == 2))
            self.assertEqual(p.stats().bad_frames, 1)
            self.assertTrue(all(name == "lio-decode" for name in calls))
            self.assertTrue(p._thread.is_alive())
        finally:
            p.stop()
        self.assertIsNone(p._thread)

    def test_start_is_idempotent_and_stop_joins(self):
        p = LioPipeline(codec())
        p.start()
        t = p._thread
        p.start()
        self.assertIs(p._thread, t)
        p.stop()
        self.assertFalse(t.is_alive())
        p.start()  # can be started again
        self.assertTrue(p._thread.is_alive())
        p.stop()

    def test_stop_without_start(self):
        LioPipeline(codec()).stop()

    def test_submit_from_other_thread_while_decoding(self):
        p = LioPipeline(codec(), max_points=10_000_000)
        p.start()
        try:
            n = 200

            def producer():
                for i in range(n):
                    p.submit_pcl(pcl(i + 1, base=i * 5))
                    time.sleep(0.0005)

            t = threading.Thread(target=producer)
            t.start()
            t.join()
            self.assertTrue(wait_for(
                lambda: p.stats().frames + p.stats().queue_dropped == n))
            st = p.stats()
            self.assertEqual(st.map_points, st.frames * 3)
        finally:
            p.stop()


class TrajectoryTest(unittest.TestCase):
    def test_min_step(self):
        t = Trajectory(min_step=0.05, max_points=100)
        self.assertTrue(t.add((0, 0, 0)))
        self.assertFalse(t.add((0.01, 0, 0)))
        self.assertTrue(t.add((0.06, 0, 0)))
        pts, _v = t.snapshot()
        self.assertEqual(pts.shape, (2, 3))

    def test_max_points_drops_oldest(self):
        t = Trajectory(min_step=0.05, max_points=5)
        for i in range(8):
            t.add((i, 0, 0))
        pts, _v = t.snapshot()
        self.assertEqual(pts[:, 0].tolist(), [3, 4, 5, 6, 7])

    def test_empty_snapshot_shape(self):
        pts, _v = Trajectory().snapshot()
        self.assertEqual(pts.shape, (0, 3))

    def test_reset_bumps_version(self):
        t = Trajectory()
        t.add((0, 0, 0))
        _p, v = t.snapshot()
        t.reset()
        pts, v2 = t.snapshot()
        self.assertEqual(len(pts), 0)
        self.assertGreater(v2, v)

    def test_circular_pose_stream_through_pipeline(self):
        p = LioPipeline(codec())
        for i in range(360):
            a = math.radians(i)
            p.submit_pose(make_pose_payload(2 * math.cos(a), 2 * math.sin(a), 0.0,
                                            q=(0, 0, math.sin(a / 2), math.cos(a / 2)),
                                            seq=i + 1, stamp=i + 1))
            if i % 100 == 99:  # the pose queue holds 256 entries
                p.process_pending()
        p.process_pending()
        # circle of radius 2 m, a point at least every 0.05 m of chord
        self.assertGreater(len(p.trajectory), 100)
        self.assertEqual(p.stats().poses, 360)


class ReplayTest(unittest.TestCase):
    """The recorded L3 capture (24 s, 106 frames). Skipped without XPANEL_LIO_REPLAY."""

    @classmethod
    def setUpClass(cls):
        cls.path = require_replay(cls)
        cls.payloads = [payload for _ts, payload in read_replay(cls.path)]

    def feed(self, voxel):
        """Push every recorded frame through the pipeline, like the decode thread would."""
        p = LioPipeline(codec(), voxel_size=voxel, max_points=10_000_000)
        for payload in self.payloads:
            p.submit_pcl(payload)
            p.process_pending()
        return p

    def test_all_frames_go_through_the_pipeline(self):
        p = self.feed(0.10)
        st = p.stats()
        print("\nreplay: payloads=%d frames=%d map_points=%d last_frame_points=%d" % (
            len(self.payloads), st.frames, st.map_points, st.frame_points))
        self.assertEqual(len(self.payloads), 106)
        self.assertEqual(
            (st.frames, st.bad_frames, st.unsupported_frames, st.duplicates, st.queue_dropped,
             st.out_of_range, st.map_full),
            (106, 0, 0, 0, 0, 0, False))
        self.assertEqual(st.map_points, 22452)

    def test_independent_voxel_count_and_known_values(self):
        from openapi_xpanel.viewer.decode import decode_pcl
        frames = [decode_pcl(codec(), payload) for payload in self.payloads]
        self.assertEqual(len(frames), 106)
        self.assertEqual(sum(len(f.xyz) for f in frames), 270185)
        seqs = [f.seq for f in frames]
        self.assertEqual(seqs, list(range(seqs[0], seqs[0] + 106)))  # no lost frame
        allxyz = np.concatenate([f.xyz for f in frames])
        expected_known = {0.05: 65816, 0.10: 22452, 0.20: 6741}
        for voxel, known in expected_known.items():
            # independent reference: float64 floor(xyz / voxel) with np.unique
            ref = len(np.unique(np.floor(allxyz / voxel).astype(np.int64), axis=0))
            from openapi_xpanel.viewer.voxel_map import VoxelMap
            m = VoxelMap(voxel, 10_000_000)
            for f in frames:
                m.add(f.xyz, f.intensity)
            self.assertEqual(len(m), ref, "voxel %.2f differs from the reference" % voxel)
            self.assertEqual(len(m), known, "voxel %.2f differs from the measured value" % voxel)

    def test_snapshot_values_inside_recorded_extent(self):
        from openapi_xpanel.viewer.decode import decode_pcl
        frames = [decode_pcl(codec(), payload) for payload in self.payloads]
        allxyz = np.concatenate([f.xyz for f in frames])
        p = LioPipeline(codec(), voxel_size=0.1, max_points=10_000_000)
        for f in frames:
            p.map.add(f.xyz, f.intensity)
        pos, inten, _v = p.map.snapshot()
        self.assertEqual(len(pos), len(inten))
        self.assertTrue((pos.min(0) >= allxyz.min(0) - 1e-3).all())
        self.assertTrue((pos.max(0) <= allxyz.max(0) + 1e-3).all())


if __name__ == "__main__":
    unittest.main()
