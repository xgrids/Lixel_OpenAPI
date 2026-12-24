"""viewer.voxel_map: voxel de-duplication."""
import threading
import unittest

import numpy as np

from openapi_xpanel.viewer.voxel_map import VoxelMap


def pts(*rows):
    return np.array(rows, dtype=np.float64)


def inten(n, value=1):
    return np.full(n, value, dtype=np.uint8)


def reference_count(xyz, voxel):
    idx = np.floor(xyz / voxel).astype(np.int64)
    return len(np.unique(idx, axis=0))


class VoxelMapTest(unittest.TestCase):
    def test_dedup_within_frame(self):
        m = VoxelMap(0.1, 1000)
        added, hit = m.add(pts([0.01, 0.01, 0.01], [0.02, 0.03, 0.04], [0.5, 0.5, 0.5]), inten(3))
        self.assertEqual((added, hit), (2, False))
        self.assertEqual(len(m), 2)

    def test_dedup_across_frames_first_point_wins(self):
        m = VoxelMap(0.1, 1000)
        m.add(pts([0.01, 0.01, 0.01]), inten(1, 10))
        added, _ = m.add(pts([0.09, 0.09, 0.09], [0.55, 0.55, 0.55]), np.array([20, 30], np.uint8))
        self.assertEqual(added, 1)
        pos, it, _v = m.snapshot()
        self.assertEqual(len(pos), 2)
        np.testing.assert_allclose(pos[0], [0.01, 0.01, 0.01], atol=1e-6)
        self.assertEqual(it.tolist(), [10, 30])

    def test_negative_coordinates_do_not_collide(self):
        m = VoxelMap(0.1, 1000)
        # -0.01 is voxel -1 and +0.01 is voxel 0, so these four points are four different voxels
        added, _ = m.add(pts([-0.01, 0, 0], [0.01, 0, 0], [-0.01, -0.01, -0.01], [0.01, 0.01, -0.01]), inten(4))
        self.assertEqual(added, 4)

    def test_voxel_boundary(self):
        m = VoxelMap(0.1, 1000)
        added, _ = m.add(pts([0.0999, 0, 0], [0.1001, 0, 0]), inten(2))
        self.assertEqual(added, 2)

    def test_matches_reference_on_random_data(self):
        rng = np.random.default_rng(1)
        data = rng.uniform(-5, 5, size=(20000, 3))
        m = VoxelMap(0.1, 10_000_000)
        for chunk in np.array_split(data, 17):
            m.add(chunk, inten(len(chunk)))
        self.assertEqual(len(m), reference_count(data, 0.1))
        pos, _it, _v = m.snapshot()
        # every stored point is unique per voxel
        idx = np.floor(pos.astype(np.float64) / 0.1).astype(np.int64)
        self.assertEqual(len(np.unique(idx, axis=0)), len(pos))

    def test_cap_stops_adding_and_reports_once(self):
        m = VoxelMap(0.1, 5)
        a, hit = m.add(pts(*[[i, 0, 0] for i in range(3)]), inten(3))
        self.assertEqual((a, hit, m.full), (3, False, False))
        a, hit = m.add(pts(*[[10 + i, 0, 0] for i in range(10)]), inten(10))
        self.assertEqual((a, hit, m.full), (2, True, True))
        self.assertEqual(len(m), 5)
        a, hit = m.add(pts([50, 0, 0]), inten(1))
        self.assertEqual((a, hit), (0, False))
        self.assertEqual(len(m), 5)

    def test_cap_keeps_first_arrived_points(self):
        m = VoxelMap(0.1, 2)
        m.add(pts([9, 0, 0], [1, 0, 0], [5, 0, 0]), np.array([1, 2, 3], np.uint8))
        _pos, it, _v = m.snapshot()
        self.assertEqual(it.tolist(), [1, 2])

    def test_exact_fit_reports_hit_cap(self):
        m = VoxelMap(0.1, 3)
        a, hit = m.add(pts([0, 0, 0], [1, 0, 0], [2, 0, 0]), inten(3))
        self.assertEqual((a, hit, m.full), (3, True, True))

    def test_buffer_grows_beyond_initial_capacity(self):
        m = VoxelMap(0.1, 1_000_000)
        n = 70000  # initial buffer is 65536 points
        x = np.arange(n, dtype=np.float64)
        m.add(np.stack([x, np.zeros(n), np.zeros(n)], axis=1), inten(n, 7))
        self.assertEqual(len(m), n)
        pos, it, _v = m.snapshot()
        self.assertEqual(pos.shape, (n, 3))
        self.assertTrue((it == 7).all())
        np.testing.assert_allclose(pos[:, 0], x.astype(np.float32))

    def test_reset_clears_and_bumps_version(self):
        m = VoxelMap(0.1, 3)
        m.add(pts([0, 0, 0], [1, 0, 0], [2, 0, 0]), inten(3))
        v = m.version
        m.reset()
        self.assertEqual((len(m), m.full), (0, False))
        self.assertGreater(m.version, v)
        self.assertEqual(m.add(pts([0, 0, 0]), inten(1))[0], 1)
        self.assertEqual(m.voxel_size, 0.1)
        self.assertEqual(m.max_points, 3)

    def test_out_of_range_points_dropped_and_counted(self):
        m = VoxelMap(0.1, 100)
        far = (1 << 20) * 0.1 + 1.0  # beyond the +2^20 voxel limit
        added, _ = m.add(pts([0, 0, 0], [far, 0, 0], [0, -far, 0]), inten(3))
        self.assertEqual(added, 1)
        self.assertEqual(m.dropped_out_of_range, 2)

    def test_non_finite_points_dropped(self):
        m = VoxelMap(0.1, 100)
        added, _ = m.add(pts([0, 0, 0], [float("nan"), 0, 0], [0, float("inf"), 0]), inten(3))
        self.assertEqual(added, 1)

    def test_empty_frame(self):
        m = VoxelMap(0.1, 100)
        self.assertEqual(m.add(np.empty((0, 3)), np.empty(0, np.uint8)), (0, False))

    def test_snapshot_is_a_copy(self):
        m = VoxelMap(0.1, 100)
        m.add(pts([0, 0, 0]), inten(1, 5))
        pos, it, _v = m.snapshot()
        pos[:] = 99
        it[:] = 99
        pos2, it2, _v2 = m.snapshot()
        self.assertEqual(float(pos2[0, 0]), 0.0)
        self.assertEqual(int(it2[0]), 5)

    def test_configure_clears(self):
        m = VoxelMap(0.1, 100)
        m.add(pts([0, 0, 0], [1, 1, 1]), inten(2))
        v = m.version
        m.configure(0.5, 10)
        self.assertEqual((len(m), m.voxel_size, m.max_points), (0, 0.5, 10))
        self.assertGreater(m.version, v)

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):
            VoxelMap(0.0, 10)
        with self.assertRaises(ValueError):
            VoxelMap(0.1, 0)
        m = VoxelMap(0.1, 10)
        with self.assertRaises(ValueError):
            m.configure(-1.0, 10)

    def test_concurrent_add_and_snapshot(self):
        m = VoxelMap(0.1, 1_000_000)
        errors = []
        stop = threading.Event()

        def writer(seed):
            rng = np.random.default_rng(seed)
            try:
                for _ in range(100):
                    d = rng.uniform(-20, 20, size=(500, 3))
                    m.add(d, inten(500))
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        def reader():
            try:
                while not stop.is_set():
                    pos, it, _v = m.snapshot()
                    if len(pos) != len(it):
                        errors.append(AssertionError("length mismatch"))
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        r = threading.Thread(target=reader)
        r.start()
        ws = [threading.Thread(target=writer, args=(i,)) for i in range(3)]
        for w in ws:
            w.start()
        for w in ws:
            w.join()
        stop.set()
        r.join()
        self.assertEqual(errors, [])
        pos, _it, _v = m.snapshot()
        idx = np.floor(pos.astype(np.float64) / 0.1).astype(np.int64)
        self.assertEqual(len(np.unique(idx, axis=0)), len(pos))


if __name__ == "__main__":
    unittest.main()
