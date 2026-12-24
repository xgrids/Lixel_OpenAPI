"""Accumulated point cloud with voxel de-duplication. No Qt, no OpenGL."""
from __future__ import annotations

import threading

import numpy as np

_OFFSET = 1 << 20  # voxel index offset per axis
_LIMIT = 1 << 21   # 21 bits per axis


class VoxelMap:
    """Accumulated map that keeps the first point seen in every voxel.

    The voxel index of each axis is packed into one int64 key (21 bits per axis, offset 2^20,
    so points beyond +-2^20 voxels are dropped and counted). Existing keys are found with a
    binary search in a sorted key array; points and intensities are appended in arrival order
    to buffers whose capacity doubles. Once max_points is reached nothing is added until reset().
    All methods are thread safe.
    """

    def __init__(self, voxel_size: float = 0.10, max_points: int = 2_000_000) -> None:
        self._lock = threading.Lock()
        self._version = 0
        self._configure(voxel_size, max_points)

    # ---- state ------------------------------------------------------------
    def _configure(self, voxel_size, max_points) -> None:
        if not voxel_size > 0:
            raise ValueError("voxel_size must be > 0")
        if int(max_points) < 1:
            raise ValueError("max_points must be >= 1")
        self._voxel = float(voxel_size)
        self._max_points = int(max_points)
        cap = min(65536, self._max_points)
        self._skeys = np.empty(0, dtype=np.int64)
        self._pos = np.empty((cap, 3), dtype=np.float32)
        self._int = np.empty(cap, dtype=np.uint8)
        self._n = 0
        self._full = False
        self._out_of_range = 0

    @property
    def voxel_size(self) -> float:
        return self._voxel

    @property
    def max_points(self) -> int:
        return self._max_points

    @property
    def version(self) -> int:
        return self._version

    @property
    def full(self) -> bool:
        return self._full

    @property
    def dropped_out_of_range(self) -> int:
        return self._out_of_range

    def __len__(self) -> int:
        return self._n

    def reset(self) -> None:
        """Clear the map (keeps voxel size and limit) and bump the version."""
        with self._lock:
            self._configure(self._voxel, self._max_points)
            self._version += 1

    def configure(self, voxel_size: float, max_points: int) -> None:
        """Change voxel size and point limit. The accumulated map is cleared."""
        with self._lock:
            self._configure(voxel_size, max_points)
            self._version += 1

    # ---- accumulate -------------------------------------------------------
    def add(self, xyz: np.ndarray, intensity: np.ndarray):
        """Add one frame. xyz is (N, 3) in meters, intensity is (N,) uint8.

        Returns (added, hit_cap). hit_cap is True only on the call that fills the map.
        Within a frame and across frames, the first point of a voxel wins.
        """
        with self._lock:
            if self._full or len(xyz) == 0:
                return 0, False
            xyz = np.asarray(xyz)
            finite = np.isfinite(xyz).all(axis=1)
            # float64 for the voxel index so that results do not depend on float32 rounding
            safe = np.where(finite[:, None], xyz, 0.0).astype(np.float64)
            idx = np.floor(safe / self._voxel).astype(np.int64) + _OFFSET
            ok = finite & np.all((idx >= 0) & (idx < _LIMIT), axis=1)
            bad = int((~ok).sum())
            if bad:
                self._out_of_range += bad
                idx, xyz, intensity = idx[ok], xyz[ok], intensity[ok]
            if len(idx) == 0:
                return 0, False
            keys = (idx[:, 0] << 42) | (idx[:, 1] << 21) | idx[:, 2]
            uniq, first = np.unique(keys, return_index=True)  # first occurrence per voxel
            if len(self._skeys):
                where = np.searchsorted(self._skeys, uniq)
                clipped = np.minimum(where, len(self._skeys) - 1)
                exists = (where < len(self._skeys)) & (self._skeys[clipped] == uniq)
            else:
                where = np.zeros(len(uniq), dtype=np.int64)
                exists = np.zeros(len(uniq), dtype=bool)
            fresh = np.nonzero(~exists)[0]
            if len(fresh) == 0:
                return 0, False
            room = self._max_points - self._n
            hit_cap = len(fresh) >= room
            if len(fresh) > room:
                # keep the points that arrived first; keep[] stays in key order for the insert
                keep = np.sort(fresh[np.argsort(first[fresh], kind="stable")[:room]])
            else:
                keep = fresh
            sel = first[keep]
            order = np.argsort(sel, kind="stable")  # append in arrival order
            sel = sel[order]
            m = len(sel)
            need = self._n + m
            if need > len(self._pos):
                cap = len(self._pos)
                while cap < need:
                    cap *= 2
                cap = min(cap, self._max_points)
                new_pos = np.empty((cap, 3), dtype=np.float32)
                new_int = np.empty(cap, dtype=np.uint8)
                new_pos[:self._n] = self._pos[:self._n]
                new_int[:self._n] = self._int[:self._n]
                self._pos, self._int = new_pos, new_int
            self._pos[self._n:need] = xyz[sel]
            self._int[self._n:need] = intensity[sel]
            self._skeys = np.insert(self._skeys, where[keep], uniq[keep])
            self._n = need
            if hit_cap:
                self._full = True
            self._version += 1
            return m, hit_cap

    # ---- read -------------------------------------------------------------
    def snapshot(self):
        """Return (positions (N,3) float32, intensity (N,) uint8, version) as copies."""
        with self._lock:
            return self._pos[:self._n].copy(), self._int[:self._n].copy(), self._version
