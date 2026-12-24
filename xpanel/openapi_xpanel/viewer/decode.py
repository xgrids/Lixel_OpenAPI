"""Decode lio_pcl (MqttCompressMsg wrapping a LioPclReport) and lio_pose (LioPoseReport) payloads.

No Qt, no OpenGL. The protobuf classes come from the project codec (example.core.ProtoCodec).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import lz4.block
import numpy as np

# Upper bound of compressed_size (size before compression) accepted from the wire.
MAX_UNCOMPRESSED_SIZE = 64 * 1024 * 1024


class BadFrame(Exception):
    """A payload that cannot be decoded; the frame is dropped and counted."""


class UnsupportedFrame(BadFrame):
    """A well-formed frame this viewer cannot decode (Zstd compression)."""


@dataclass
class PclFrame:
    """One decoded point cloud report."""

    seq: int
    stamp: int
    scaler: int
    xyz: np.ndarray        # (N, 3) float64, meters
    intensity: np.ndarray  # (N,) uint8


@dataclass
class PoseSample:
    """One decoded device pose."""

    seq: int
    stamp: int
    position: tuple        # (x, y, z) meters
    quaternion: tuple      # (x, y, z, w), normalized
    distance: float        # traveled distance in meters


def _cls(codec, name: str):
    cls = codec.get_class(name)
    if cls is None:
        raise RuntimeError("protobuf message %s is not available" % name)
    return cls


def decompress_payload(codec, payload: bytes) -> bytes:
    """MqttCompressMsg bytes -> serialized LioPclReport bytes. Raises BadFrame."""
    msg_cls = _cls(codec, "MqttCompressMsg")
    msg = msg_cls()
    try:
        msg.ParseFromString(payload)
    except Exception as e:  # noqa: BLE001 - protobuf DecodeError
        raise BadFrame("cannot parse MqttCompressMsg: %s!" % e)
    size = msg.compressed_size
    if size == 0:
        raise BadFrame("compressed_size is 0!")
    if size > MAX_UNCOMPRESSED_SIZE:
        raise BadFrame("compressed_size %d exceeds the limit!" % size)
    kind = msg.compression
    if kind == msg_cls.CompressionLz4:
        try:
            # LZ4 block format (not the frame format); size is the length before compression.
            out = lz4.block.decompress(bytes(msg.compressed_data), uncompressed_size=size)
        except Exception as e:  # noqa: BLE001
            raise BadFrame("lz4 decompress failed: %s!" % e)
    elif kind == msg_cls.CompressionZstd:
        raise UnsupportedFrame("Zstd frames are not supported!")
    else:
        raise BadFrame("unknown compression type %d!" % kind)
    if len(out) != size:
        raise BadFrame("decompressed length %d != compressed_size %d!" % (len(out), size))
    return out


def decode_pcl(codec, payload: bytes) -> PclFrame:
    """lio_pcl payload -> PclFrame. Coordinates are the integer value divided by header.scaler.

    scaler == 0 means no scaling. A negative scaler has no known restoring formula, so the
    frame is rejected. Intensity is the lowest byte of rgbi
    (rgbi = r << 24 | g << 16 | b << 8 | intensity).
    """
    report_bytes = decompress_payload(codec, payload)
    report = _cls(codec, "LioPclReport")()
    try:
        report.ParseFromString(report_bytes)
    except Exception as e:  # noqa: BLE001
        raise BadFrame("cannot parse LioPclReport: %s!" % e)
    n = len(report.points)
    if n == 0:
        raise BadFrame("empty point cloud!")
    scaler = report.header.scaler
    if scaler < 0:
        raise BadFrame("negative scaler %d is not supported!" % scaler)
    raw = np.array([(p.x, p.y, p.z, p.rgbi) for p in report.points], dtype=np.int64)
    xyz = raw[:, 0:3].astype(np.float64)
    if scaler > 0:
        xyz /= float(scaler)
    intensity = (raw[:, 3] & 0xFF).astype(np.uint8)
    return PclFrame(seq=report.header.seq, stamp=report.header.stamp, scaler=scaler,
                    xyz=xyz, intensity=intensity)


def decode_pose(codec, payload: bytes) -> PoseSample:
    """lio_pose payload -> PoseSample. Raises BadFrame on a non-finite position."""
    report = _cls(codec, "LioPoseReport")()
    try:
        report.ParseFromString(payload)
    except Exception as e:  # noqa: BLE001
        raise BadFrame("cannot parse LioPoseReport: %s!" % e)
    pos = report.pose.pose.position
    ori = report.pose.pose.orientation
    p = (pos.x, pos.y, pos.z)
    if not all(math.isfinite(v) for v in p):
        raise BadFrame("non-finite pose position!")
    q = (ori.x, ori.y, ori.z, ori.w)
    norm = math.sqrt(sum(v * v for v in q)) if all(math.isfinite(v) for v in q) else float("nan")
    if not math.isfinite(norm) or norm < 1e-9:
        q = (0.0, 0.0, 0.0, 1.0)  # an all-zero or non-finite quaternion is treated as identity
    else:
        q = tuple(v / norm for v in q)
    return PoseSample(seq=report.header.seq, stamp=report.pose.stamp, position=p,
                      quaternion=q, distance=float(report.distance))
