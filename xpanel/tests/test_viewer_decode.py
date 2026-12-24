"""viewer.decode: lio_pcl and lio_pose payloads."""
import math
import unittest

import lz4.block
import numpy as np

from openapi_xpanel.viewer.decode import (
    MAX_UNCOMPRESSED_SIZE,
    BadFrame,
    UnsupportedFrame,
    decode_pcl,
    decode_pose,
    decompress_payload,
)
from tests.helpers import codec, make_pcl_payload, make_pose_payload


def msg_data(payload):
    msg = codec().get_class("MqttCompressMsg")()
    msg.ParseFromString(payload)
    return bytes(msg.compressed_data)


class DecodePclTest(unittest.TestCase):
    def test_round_trip(self):
        pts = [(1000, 2000, 3000, 0x11223344), (-500, 0, 1500, 0x000000FF)]
        f = decode_pcl(codec(), make_pcl_payload(pts, seq=7, stamp=123456, scaler=1000))
        self.assertEqual((f.seq, f.stamp, f.scaler), (7, 123456, 1000))
        np.testing.assert_allclose(f.xyz, [[1.0, 2.0, 3.0], [-0.5, 0.0, 1.5]])
        self.assertEqual(f.xyz.dtype, np.float64)
        self.assertEqual(f.intensity.tolist(), [0x44, 0xFF])
        self.assertEqual(f.intensity.dtype, np.uint8)

    def test_negative_coordinates(self):
        f = decode_pcl(codec(), make_pcl_payload([(-1234, -1, -1000000, 0)]))
        np.testing.assert_allclose(f.xyz, [[-1.234, -0.001, -1000.0]])

    def test_scaler_zero_does_not_scale(self):
        f = decode_pcl(codec(), make_pcl_payload([(5, 6, 7, 0)], scaler=0))
        np.testing.assert_allclose(f.xyz, [[5.0, 6.0, 7.0]])

    def test_scaler_other_than_1000(self):
        f = decode_pcl(codec(), make_pcl_payload([(100, 200, 300, 0)], scaler=100))
        np.testing.assert_allclose(f.xyz, [[1.0, 2.0, 3.0]])

    def test_negative_scaler_rejected(self):
        with self.assertRaises(BadFrame):
            decode_pcl(codec(), make_pcl_payload([(1, 2, 3, 0)], scaler=-1000))

    def test_intensity_is_lowest_byte(self):
        f = decode_pcl(codec(), make_pcl_payload([(0, 0, 0, 0xAABBCC07)]))
        self.assertEqual(int(f.intensity[0]), 0x07)

    def test_empty_frame_rejected(self):
        with self.assertRaises(BadFrame):
            decode_pcl(codec(), make_pcl_payload([]))

    def test_compressed_size_zero_rejected(self):
        with self.assertRaises(BadFrame):
            decode_pcl(codec(), make_pcl_payload([(1, 2, 3, 0)], size=0))

    def test_compressed_size_too_large_rejected(self):
        with self.assertRaises(BadFrame):
            decode_pcl(codec(), make_pcl_payload([(1, 2, 3, 0)], size=MAX_UNCOMPRESSED_SIZE + 1))

    def test_wrong_decompressed_length_rejected(self):
        payload = make_pcl_payload([(1, 2, 3, 0)] * 10)
        # claim a larger size than the real data: lz4 refuses or the length check catches it
        good = decompress_payload(codec(), payload)
        bad = make_pcl_payload([(1, 2, 3, 0)] * 10, size=len(good) + 5)
        with self.assertRaises(BadFrame):
            decode_pcl(codec(), bad)

    def test_lz4_garbage_rejected(self):
        payload = make_pcl_payload([(1, 2, 3, 0)], size=64, data=b"\xff" * 20)
        with self.assertRaises(BadFrame):
            decode_pcl(codec(), payload)

    def test_not_protobuf_rejected(self):
        with self.assertRaises(BadFrame):
            decode_pcl(codec(), b"\xff\xff\xff\xff\xff")

    def test_zstd_is_unsupported_not_crash(self):
        with self.assertRaises(UnsupportedFrame):
            decode_pcl(codec(), make_pcl_payload([(1, 2, 3, 0)], compression="zstd"))
        # UnsupportedFrame is a BadFrame, so callers that only catch BadFrame still work
        self.assertTrue(issubclass(UnsupportedFrame, BadFrame))

    def test_unknown_compression_rejected(self):
        with self.assertRaises(BadFrame):
            decode_pcl(codec(), make_pcl_payload([(1, 2, 3, 0)], compression="7"))

    def test_payload_is_lz4_block_without_size_prefix(self):
        # decompress_payload must hand back exactly the serialized report
        payload = make_pcl_payload([(1, 2, 3, 4)])
        out = decompress_payload(codec(), payload)
        report = codec().get_class("LioPclReport")()
        report.ParseFromString(out)
        self.assertEqual(len(report.points), 1)
        # the wire data is the LZ4 block format without a size prefix
        self.assertEqual(lz4.block.decompress(msg_data(payload), uncompressed_size=len(out)), out)


class DecodePoseTest(unittest.TestCase):
    def test_round_trip(self):
        s = decode_pose(codec(), make_pose_payload(1.0, 2.0, 3.0, (0.0, 0.0, 0.0, 1.0),
                                                   seq=9, stamp=555, distance=12.5))
        self.assertEqual(s.position, (1.0, 2.0, 3.0))
        self.assertEqual(s.quaternion, (0.0, 0.0, 0.0, 1.0))
        self.assertEqual((s.seq, s.stamp), (9, 555))
        self.assertAlmostEqual(s.distance, 12.5)

    def test_quaternion_is_normalized_and_keeps_xyzw_order(self):
        s = decode_pose(codec(), make_pose_payload(q=(0.0, 0.0, 2.0, 2.0)))
        self.assertAlmostEqual(s.quaternion[2], math.sqrt(0.5))
        self.assertAlmostEqual(s.quaternion[3], math.sqrt(0.5))
        self.assertEqual(s.quaternion[0], 0.0)

    def test_zero_quaternion_becomes_identity(self):
        s = decode_pose(codec(), make_pose_payload(q=(0.0, 0.0, 0.0, 0.0)))
        self.assertEqual(s.quaternion, (0.0, 0.0, 0.0, 1.0))

    def test_non_finite_quaternion_becomes_identity(self):
        s = decode_pose(codec(), make_pose_payload(q=(float("nan"), 0.0, 0.0, 1.0)))
        self.assertEqual(s.quaternion, (0.0, 0.0, 0.0, 1.0))

    def test_non_finite_position_rejected(self):
        for bad in (float("nan"), float("inf")):
            with self.assertRaises(BadFrame):
                decode_pose(codec(), make_pose_payload(x=bad))

    def test_garbage_rejected(self):
        with self.assertRaises(BadFrame):
            decode_pose(codec(), b"\xff\xff\xff\xff\xff")


if __name__ == "__main__":
    unittest.main()
