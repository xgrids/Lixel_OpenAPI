"""Decoding pipeline of the LIO 3D view: queue, decode thread, map and trajectory. No Qt.

Threads
-------
* submit_pcl() / submit_pose() are called from the MQTT network thread. They only copy the
  payload into a bounded queue and wake the decode thread; nothing is decoded there.
* The decode thread ("lio-decode") decompresses, parses and accumulates, then calls on_update()
  once per batch. on_update() runs on the decode thread; the GUI uses it to emit a payload-free
  Qt signal and pulls the data itself with the snapshot methods.
"""
from __future__ import annotations

import collections
import logging
import threading
import time
from dataclasses import dataclass

import numpy as np

from openapi_xpanel.viewer.decode import (
    BadFrame,
    PclFrame,
    PoseSample,
    UnsupportedFrame,
    decode_pcl,
    decode_pose,
)
from openapi_xpanel.viewer.voxel_map import VoxelMap

logger = logging.getLogger(__name__)

# Defaults of the accumulated map. Rationale: in a 24 s indoor handheld recording the map holds about
# 66 thousand points at 0.05 m, 22 thousand at 0.10 m and 7 thousand at 0.20 m; in a 21 minute outdoor
# recording (about 500 m across) it holds 12.8 million, 6.8 million and 2.8 million points. A limit of
# 2 million points is what a normal GPU still draws smoothly (about 36 ms per redraw on a discrete
# GPU); a long outdoor scan reaches it after a few minutes at 0.10 m. Both values can be changed in
# the 3D view.
DEFAULT_VOXEL_SIZE = 0.10
DEFAULT_MAX_POINTS = 2_000_000

PCL_QUEUE_SIZE = 64
POSE_QUEUE_SIZE = 256
TRAJECTORY_MIN_STEP = 0.05      # meters between recorded trajectory points
TRAJECTORY_MAX_POINTS = 20000
_RATE_WINDOW = 20               # frames used for the frame rate estimate


class _StopToken:
    stopped = False


class Trajectory:
    """Device trajectory: positions at least min_step apart, the oldest dropped beyond max_points."""

    def __init__(self, min_step: float = TRAJECTORY_MIN_STEP,
                 max_points: int = TRAJECTORY_MAX_POINTS) -> None:
        self._lock = threading.Lock()
        self._min_step = float(min_step)
        self._points = collections.deque(maxlen=int(max_points))
        self._version = 0

    @property
    def version(self) -> int:
        return self._version

    def __len__(self) -> int:
        return len(self._points)

    def add(self, position) -> bool:
        """Record a position. Returns True when it was stored."""
        with self._lock:
            if self._points:
                last = self._points[-1]
                d2 = sum((a - b) ** 2 for a, b in zip(position, last))
                if d2 < self._min_step ** 2:
                    return False
            self._points.append(tuple(position))
            self._version += 1
            return True

    def reset(self) -> None:
        with self._lock:
            self._points.clear()
            self._version += 1

    def snapshot(self):
        """Return ((N,3) float32 positions, version)."""
        with self._lock:
            pts = np.array(self._points, dtype=np.float32).reshape(-1, 3)
            return pts, self._version


@dataclass
class PipelineStats:
    """Counters for the status line; created by LioPipeline.stats()."""

    frames: int = 0               # point cloud frames accumulated
    poses: int = 0                # pose reports received
    frame_rate: float = 0.0       # frames per second over the last frames
    frame_points: int = 0         # points of the latest frame
    map_points: int = 0
    map_full: bool = False
    out_of_range: int = 0         # points outside the voxel index range
    bad_frames: int = 0
    unsupported_frames: int = 0   # Zstd frames
    queue_dropped: int = 0
    duplicates: int = 0
    trajectory_points: int = 0
    last_data_time: float = 0.0   # time.monotonic() of the last accepted message, 0 if none


class LioPipeline:
    """Queue + decode thread + voxel map + trajectory for lio_pcl and lio_pose."""

    def __init__(self, codec, voxel_size: float = DEFAULT_VOXEL_SIZE,
                 max_points: int = DEFAULT_MAX_POINTS, on_update=None) -> None:
        self._codec = codec
        self.on_update = on_update
        self.map = VoxelMap(voxel_size, max_points)
        self.trajectory = Trajectory()

        self._cond = threading.Condition()
        self._pcl_q = collections.deque()
        self._pose_q = collections.deque()
        self._thread = None
        self._token = None  # stop flag of the running decode thread

        self._state = threading.Lock()  # guards the fields below
        self._frame = None              # latest PclFrame (xyz converted to float32)
        self._frame_xyz = None
        self._pose = None               # latest PoseSample
        self._frame_version = 0
        self._pose_version = 0
        self._frames = 0
        self._poses = 0
        self._bad = 0
        self._unsupported = 0
        self._queue_dropped = 0
        self._duplicates = 0
        self._last_pcl_key = None
        self._last_pose_key = None
        self._last_data = 0.0
        self._frame_times = collections.deque(maxlen=_RATE_WINDOW)

    # ---- network thread ---------------------------------------------------
    def submit_pcl(self, payload: bytes) -> None:
        self._submit(self._pcl_q, PCL_QUEUE_SIZE, payload)

    def submit_pose(self, payload: bytes) -> None:
        self._submit(self._pose_q, POSE_QUEUE_SIZE, payload)

    def _submit(self, queue, limit: int, payload: bytes) -> None:
        data = bytes(payload)
        dropped = 0
        with self._cond:
            if len(queue) >= limit:
                queue.popleft()
                dropped = 1
            queue.append(data)
            self._cond.notify()
        if dropped:
            with self._state:
                self._queue_dropped += 1

    # ---- thread control ---------------------------------------------------
    def start(self) -> None:
        """Start the decode thread (no-op when it is already running)."""
        with self._cond:
            if self._thread is not None and self._thread.is_alive():
                return
            # every thread gets its own stop flag, so a thread that outlived a stop() timeout
            # still ends instead of being revived by the next start()
            token = _StopToken()
            self._token = token
            self._thread = threading.Thread(target=self._run, args=(token,),
                                            name="lio-decode", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 1.0) -> None:
        """Stop the decode thread. Queued payloads that were not processed are discarded."""
        with self._cond:
            token, thread = self._token, self._thread
            if token is not None:
                token.stopped = True
            self._cond.notify_all()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)
        with self._cond:
            self._pcl_q.clear()
            self._pose_q.clear()
            if self._thread is thread:
                self._thread = None
                self._token = None

    def _run(self, token) -> None:
        while True:
            with self._cond:
                while not token.stopped and not self._pcl_q and not self._pose_q:
                    self._cond.wait()
                if token.stopped:
                    return
            try:
                self.process_pending()
            except Exception:  # noqa: BLE001 - the decode thread must survive any single frame
                logger.exception("lio pipeline: processing failed")

    # ---- decode (decode thread, or the caller's thread in tests) ----------
    def process_pending(self) -> int:
        """Decode everything queued so far. Returns the number of payloads taken from the queues."""
        with self._cond:
            pose_items = list(self._pose_q)
            pcl_items = list(self._pcl_q)
            self._pose_q.clear()
            self._pcl_q.clear()
        changed = False
        for payload in pose_items:
            changed |= self._handle_pose(payload)
        for payload in pcl_items:
            changed |= self._handle_pcl(payload)
        if changed and self.on_update is not None:
            try:
                self.on_update()
            except Exception:  # noqa: BLE001
                logger.exception("lio pipeline: on_update failed")
        return len(pose_items) + len(pcl_items)

    def _handle_pcl(self, payload: bytes) -> bool:
        try:
            frame = decode_pcl(self._codec, payload)
        except UnsupportedFrame:
            with self._state:
                self._unsupported += 1
            return True
        except BadFrame as e:
            logger.warning("lio_pcl frame dropped: %s", e)
            with self._state:
                self._bad += 1
            return True
        key = (frame.seq, frame.stamp)
        with self._state:
            if key == self._last_pcl_key:
                self._duplicates += 1
                return False
            self._last_pcl_key = key
        self.map.add(frame.xyz, frame.intensity)
        now = time.monotonic()
        with self._state:
            self._frame = frame
            self._frame_xyz = frame.xyz.astype(np.float32)
            self._frame_version += 1
            self._frames += 1
            self._last_data = now
            self._frame_times.append(now)
        return True

    def _handle_pose(self, payload: bytes) -> bool:
        try:
            pose = decode_pose(self._codec, payload)
        except BadFrame as e:
            logger.warning("lio_pose report dropped: %s", e)
            with self._state:
                self._bad += 1
            return True
        key = (pose.seq, pose.stamp)
        with self._state:
            if key == self._last_pose_key:
                self._duplicates += 1
                return False
            self._last_pose_key = key
        self.trajectory.add(pose.position)
        with self._state:
            self._pose = pose
            self._pose_version += 1
            self._poses += 1
            self._last_data = time.monotonic()
        return True

    # ---- read side (UI thread) ---------------------------------------------
    def latest_frame(self):
        """Return (xyz (N,3) float32, intensity (N,) uint8, version) of the latest frame, or None."""
        with self._state:
            if self._frame is None:
                return None
            return self._frame_xyz, self._frame.intensity, self._frame_version

    def latest_pose(self):
        """Return (PoseSample, version) of the latest pose, or None."""
        with self._state:
            if self._pose is None:
                return None
            return self._pose, self._pose_version

    def stats(self) -> PipelineStats:
        with self._state:
            times = list(self._frame_times)
            rate = 0.0
            if len(times) >= 2 and times[-1] > times[0]:
                rate = (len(times) - 1) / (times[-1] - times[0])
            return PipelineStats(
                frames=self._frames, poses=self._poses, frame_rate=rate,
                frame_points=0 if self._frame is None else len(self._frame.xyz),
                map_points=len(self.map), map_full=self.map.full,
                out_of_range=self.map.dropped_out_of_range,
                bad_frames=self._bad, unsupported_frames=self._unsupported,
                queue_dropped=self._queue_dropped, duplicates=self._duplicates,
                trajectory_points=len(self.trajectory), last_data_time=self._last_data)

    # ---- control (UI thread) ----------------------------------------------
    def reset_map(self) -> None:
        """Clear the accumulated map and the trajectory; the current frame stays."""
        self.map.reset()
        self.trajectory.reset()
        self._notify()

    def configure_map(self, voxel_size: float, max_points: int) -> None:
        """Change voxel size and point limit; this clears the accumulated map."""
        self.map.configure(voxel_size, max_points)
        self._notify()

    def reset_all(self) -> None:
        """Forget everything (map, trajectory, latest frame and pose, counters)."""
        self.map.reset()
        self.trajectory.reset()
        with self._state:
            self._frame = None
            self._frame_xyz = None
            self._pose = None
            self._frame_version += 1
            self._pose_version += 1
            self._frames = self._poses = self._bad = self._unsupported = 0
            self._queue_dropped = self._duplicates = 0
            self._last_pcl_key = self._last_pose_key = None
            self._last_data = 0.0
            self._frame_times.clear()
        self._notify()

    def _notify(self) -> None:
        if self.on_update is not None:
            try:
                self.on_update()
            except Exception:  # noqa: BLE001
                logger.exception("lio pipeline: on_update failed")
