"""Shared helpers of the viewer tests: synthetic frames and the optional replay file."""
import os
import struct
import unittest

import lz4.block

from example.core import ProtoCodec

_codec = None


def codec():
    global _codec
    if _codec is None:
        _codec = ProtoCodec()
    return _codec


def make_pcl_payload(points, seq=1, stamp=1000, scaler=1000, compression="lz4",
                     size=None, data=None):
    """Build an MqttCompressMsg payload. points: iterable of (x, y, z, rgbi) integers (raw wire values)."""
    c = codec()
    report = c.get_class("LioPclReport")()
    report.header.seq = seq
    report.header.stamp = stamp
    report.header.scaler = scaler
    for x, y, z, rgbi in points:
        p = report.points.add()
        p.x, p.y, p.z, p.rgbi = x, y, z, rgbi
    raw = report.SerializeToString()
    msg = c.get_class("MqttCompressMsg")()
    msg.header.seq = seq
    if compression == "lz4":
        msg.compression = msg.CompressionLz4
        body = lz4.block.compress(raw, store_size=False)
    elif compression == "zstd":
        msg.compression = msg.CompressionZstd
        body = raw
    else:
        msg.compression = int(compression)
        body = raw
    msg.compressed_size = len(raw) if size is None else size
    msg.compressed_data = body if data is None else data
    return msg.SerializeToString()


def make_pose_payload(x=0.0, y=0.0, z=0.0, q=(0.0, 0.0, 0.0, 1.0), seq=1, stamp=1000, distance=0.0):
    """Build a LioPoseReport payload; q is (x, y, z, w)."""
    report = codec().get_class("LioPoseReport")()
    report.header.seq = seq
    report.pose.stamp = stamp
    report.pose.pose.position.x = x
    report.pose.pose.position.y = y
    report.pose.pose.position.z = z
    report.pose.pose.orientation.x = q[0]
    report.pose.pose.orientation.y = q[1]
    report.pose.pose.orientation.z = q[2]
    report.pose.pose.orientation.w = q[3]
    report.distance = distance
    return report.SerializeToString()


def replay_path():
    """Path of the recorded pcl_raw.bin from XPANEL_LIO_REPLAY, or None."""
    path = os.environ.get("XPANEL_LIO_REPLAY", "")
    return path if path and os.path.isfile(path) else None


def read_replay(path):
    """Yield (timestamp, payload) from a pcl_raw.bin: repeated <dI (timestamp, length) + payload."""
    with open(path, "rb") as f:  # read only
        data = f.read()
    off = 0
    head = struct.Struct("<dI")
    while off + head.size <= len(data):
        ts, n = head.unpack_from(data, off)
        off += head.size
        yield ts, data[off:off + n]
        off += n


def require_replay(testcase):
    path = replay_path()
    if path is None:
        raise unittest.SkipTest("set XPANEL_LIO_REPLAY to a recorded pcl_raw.bin to run this case")
    return path
