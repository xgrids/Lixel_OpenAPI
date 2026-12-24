"""OpenGL scene of the LIO 3D view (pyqtgraph.opengl).

pyqtgraph.opengl and PyOpenGL are imported lazily, after the Qt platform is known, because
PyOpenGL picks its backend (GLX or EGL) when OpenGL is first imported. They are imported with
plain import statements so that the Nuitka packaging finds them.
"""
from __future__ import annotations

import ctypes
import math
import os

import numpy as np
from PySide6.QtGui import QGuiApplication, QOffscreenSurface, QOpenGLContext, QVector3D
from PySide6.QtWidgets import QVBoxLayout, QWidget

# Qt platform plugins that cannot host an OpenGL widget.
_NO_GL_PLATFORMS = ("offscreen", "minimal")

_gl = None  # the pyqtgraph.opengl module once loaded


def choose_pyopengl_platform(platform_name: str, environ=None):
    """Pick the PyOpenGL backend that matches the Qt platform plugin.

    With the xcb plugin PyOpenGL may choose EGL (for example when XDG_SESSION_TYPE is wayland), and
    drawing then fails; GLX is the right backend. With a wayland plugin EGL is the right one.
    A value set by the user is never overridden. Returns the value that was set, or None.
    """
    env = os.environ if environ is None else environ
    if env.get("PYOPENGL_PLATFORM"):
        return None
    name = (platform_name or "").lower()
    if name == "xcb":
        value = "glx"
    elif name.startswith("wayland"):
        value = "egl"
    else:
        return None
    env["PYOPENGL_PLATFORM"] = value
    return value


def load_gl_modules():
    """Import and return pyqtgraph.opengl (after choosing the PyOpenGL backend)."""
    global _gl
    if _gl is None:
        app = QGuiApplication.instance()
        choose_pyopengl_platform(app.platformName() if app is not None else "")
        import pyqtgraph.opengl as gl  # noqa: PLC0415 - must come after the backend choice
        _gl = gl
    return _gl


def probe_gl_modules() -> str:
    """Return "ok" when the OpenGL modules import, otherwise a short error text (for --self-test)."""
    try:
        load_gl_modules()
    except Exception as e:  # noqa: BLE001 - missing libGL surfaces as ImportError/OSError
        return "unavailable (%s: %s)" % (type(e).__name__, e)
    return "ok"


def current_context_backend():
    """Return "glx" or "egl" for the OpenGL context that is current on this thread, else None.

    Qt on X11 uses GLX when the X server has it and falls back to EGL otherwise; Qt on Wayland
    always uses EGL. PyOpenGL must use the same API (GLX or EGL) to find the context that Qt made
    current, otherwise every draw call of the 3D view fails with "Attempt to retrieve context when
    no valid context" and only the grid is visible. Asking both libraries which one has a current
    context avoids guessing from the platform name.
    """
    for backend, library, function in (("egl", "libEGL.so.1", "eglGetCurrentContext"),
                                       ("glx", "libGL.so.1", "glXGetCurrentContext")):
        try:
            fn = getattr(ctypes.CDLL(library), function)
            fn.restype = ctypes.c_void_p
            fn.argtypes = []
            if fn():
                return backend
        except (OSError, AttributeError):
            continue
    return None


# probe results by Qt platform name: (code, detail); code "" means the 3D view can be tried
_probe_cache = {}


def _run_probe(platform_name: str):
    """Create a throw-away OpenGL context to see whether the 3D view can work at all.

    Without this, the widget would be created and Qt would only fail when the window is shown:
    on the xcb platform that leaves the whole main window black.
    """
    if (platform_name or "").lower() in _NO_GL_PLATFORMS:
        return ("platform", platform_name)
    ctx = QOpenGLContext()
    if not ctx.create() or not ctx.isValid():
        return ("no_context", "")
    surface = QOffscreenSurface()
    surface.setFormat(ctx.format())
    surface.create()
    if not surface.isValid() or not ctx.makeCurrent(surface):
        return ("make_current", "")
    try:
        if ctx.isOpenGLES():
            return ("gles", "")
        fmt = ctx.format()
        if (fmt.majorVersion(), fmt.minorVersion()) < (2, 0):
            return ("version", "%d.%d" % (fmt.majorVersion(), fmt.minorVersion()))
        backend = current_context_backend()
        if backend and not os.environ.get("PYOPENGL_PLATFORM"):
            os.environ["PYOPENGL_PLATFORM"] = backend
    finally:
        ctx.doneCurrent()
    try:
        load_gl_modules()
    except Exception as e:  # noqa: BLE001
        return ("modules", "%s: %s" % (type(e).__name__, e))
    return ("", "")


def probe_opengl(platform_name: str):
    """Return (code, detail) telling whether the OpenGL 3D view can be used; code "" means yes.

    Codes: "platform" (the Qt platform cannot host OpenGL), "no_context" (Qt cannot create an
    OpenGL context), "make_current", "gles" (OpenGL ES only), "version" (below OpenGL 2.0; detail
    is the version) and "modules" (PyOpenGL / pyqtgraph.opengl do not import; detail is the error).
    The result is computed once per platform. As a side effect it sets PYOPENGL_PLATFORM to the
    API that Qt really uses, before PyOpenGL is imported.
    """
    key = (platform_name or "").lower()
    if key not in _probe_cache:
        try:
            _probe_cache[key] = _run_probe(platform_name)
        except Exception as e:  # noqa: BLE001 - never let the probe take the window down
            _probe_cache[key] = ("modules", "%s: %s" % (type(e).__name__, e))
    return _probe_cache[key]


def describe_unavailable(code: str, detail: str) -> str:
    """English text for a probe result (the GUI translates the same cases with tr())."""
    if code == "platform":
        return 'the Qt platform "%s" cannot host an OpenGL widget' % detail
    if code == "no_context":
        return "Qt cannot create an OpenGL context (no usable GLX or EGL driver)"
    if code == "make_current":
        return "Qt cannot activate its OpenGL context"
    if code == "gles":
        return "only OpenGL ES is available, the 3D view needs desktop OpenGL 2.0 or newer"
    if code == "version":
        return "OpenGL %s was found, the 3D view needs OpenGL 2.0 or newer" % detail
    return detail


def gl_unavailable_reason(platform_name: str):
    """Return why no OpenGL view can be created (English text), or None when it can be tried."""
    code, detail = probe_opengl(platform_name)
    return describe_unavailable(code, detail) if code else None


def make_gradient(stops, size: int = 256) -> np.ndarray:
    """(size, 4) float32 RGBA table interpolated from [(position 0..1, (r, g, b)), ...]."""
    pos = [s[0] for s in stops]
    table = np.ones((size, 4), dtype=np.float32)
    x = np.linspace(0.0, 1.0, size)
    for c in range(3):
        table[:, c] = np.interp(x, pos, [s[1][c] for s in stops])
    return table


# blue -> cyan -> green -> yellow -> red
_RAINBOW = [(0.0, (0.10, 0.20, 0.95)), (0.25, (0.10, 0.85, 0.95)), (0.5, (0.15, 0.90, 0.25)),
            (0.75, (0.95, 0.90, 0.10)), (1.0, (0.95, 0.15, 0.10))]
# dark blue -> teal -> light yellow, for the height of the accumulated map
_HEIGHT = [(0.0, (0.25, 0.30, 0.85)), (0.35, (0.20, 0.70, 0.80)), (0.7, (0.65, 0.90, 0.45)),
           (1.0, (0.98, 0.95, 0.60))]
INTENSITY_LUT = make_gradient(_RAINBOW)
HEIGHT_LUT = make_gradient(_HEIGHT)


def intensity_colors(intensity: np.ndarray) -> np.ndarray:
    """(N,) uint8 intensity -> (N, 4) float32 colors."""
    return INTENSITY_LUT[intensity]


def height_colors(z: np.ndarray) -> np.ndarray:
    """(N,) heights -> (N, 4) float32 colors, scaled between the lowest and the highest point."""
    if len(z) == 0:
        return np.empty((0, 4), dtype=np.float32)
    lo = float(z.min())
    span = float(z.max()) - lo
    if span < 1e-6:
        idx = np.zeros(len(z), dtype=np.intp)
    else:
        idx = ((z - lo) * (255.0 / span)).astype(np.intp)
    return HEIGHT_LUT[idx]


def pose_matrix(position, quaternion) -> np.ndarray:
    """4x4 row-major transform from a position and a normalized (x, y, z, w) quaternion."""
    x, y, z, w = quaternion
    m = np.eye(4)
    m[0, 0] = 1 - 2 * (y * y + z * z)
    m[0, 1] = 2 * (x * y - z * w)
    m[0, 2] = 2 * (x * z + y * w)
    m[1, 0] = 2 * (x * y + z * w)
    m[1, 1] = 1 - 2 * (x * x + z * z)
    m[1, 2] = 2 * (y * z - x * w)
    m[2, 0] = 2 * (x * z - y * w)
    m[2, 1] = 2 * (y * z + x * w)
    m[2, 2] = 1 - 2 * (x * x + y * y)
    m[0:3, 3] = position
    return m


class LioViewWidget(QWidget):
    """The 3D scene: grid, world axes, current frame, accumulated map, trajectory, device axes."""

    FRAME_POINT_SIZE = 2
    MAP_POINT_SIZE = 1

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        gl = load_gl_modules()
        self._gl = gl
        self._view = gl.GLViewWidget()
        self._view.setBackgroundColor((22, 24, 30))
        self._view.setCameraPosition(distance=20, elevation=30, azimuth=-60)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._view)

        grid = gl.GLGridItem()
        grid.setSize(40, 40)
        grid.setSpacing(1, 1)
        grid.setColor((255, 255, 255, 45))
        self._view.addItem(grid)
        world_axes = gl.GLAxisItem()
        world_axes.setSize(1.0, 1.0, 1.0)
        self._view.addItem(world_axes)

        self._map_item = gl.GLScatterPlotItem(size=self.MAP_POINT_SIZE, pxMode=True)
        self._frame_item = gl.GLScatterPlotItem(size=self.FRAME_POINT_SIZE, pxMode=True)
        self._track_item = gl.GLLinePlotItem(width=2, antialias=True, mode="line_strip",
                                             color=(1.0, 0.75, 0.1, 1.0))
        self._pose_item = gl.GLAxisItem()
        self._pose_item.setSize(0.6, 0.6, 0.6)
        for item in (self._map_item, self._frame_item, self._track_item, self._pose_item):
            item.setVisible(False)
            self._view.addItem(item)

        self._map_pos = None
        self._frame_pos = None
        self.map_points_shown = 0
        self.frame_points_shown = 0
        self.track_points_shown = 0

    # ---- data -------------------------------------------------------------
    def set_frame(self, xyz: np.ndarray, intensity: np.ndarray) -> None:
        """Show the latest frame, colored by intensity."""
        self._frame_pos = xyz
        self.frame_points_shown = len(xyz)
        if len(xyz) == 0:
            self._frame_item.setVisible(False)
            return
        self._frame_item.setData(pos=xyz, color=intensity_colors(intensity))
        self._frame_item.setVisible(True)

    def set_map(self, pos: np.ndarray, intensity: np.ndarray) -> None:
        """Show the accumulated map, colored by height."""
        self._map_pos = pos
        self.map_points_shown = len(pos)
        if len(pos) == 0:
            self._map_item.setVisible(False)
            return
        self._map_item.setData(pos=pos, color=height_colors(pos[:, 2]))
        self._map_item.setVisible(True)

    def set_trajectory(self, pts: np.ndarray) -> None:
        self.track_points_shown = len(pts)
        if len(pts) < 2:
            self._track_item.setVisible(False)
            return
        self._track_item.setData(pos=pts)
        self._track_item.setVisible(True)

    def set_pose(self, position, quaternion) -> None:
        """Place the device axes (x red, y green, z blue)."""
        self._pose_item.setTransform(pose_matrix(position, quaternion))
        self._pose_item.setVisible(True)

    def clear_map(self) -> None:
        self.set_map(np.empty((0, 3), dtype=np.float32), np.empty(0, dtype=np.uint8))
        self.set_trajectory(np.empty((0, 3), dtype=np.float32))

    def clear_all(self) -> None:
        self.clear_map()
        self.set_frame(np.empty((0, 3), dtype=np.float32), np.empty(0, dtype=np.uint8))
        self._pose_item.setVisible(False)

    # ---- camera -----------------------------------------------------------
    def fit_view(self) -> None:
        """Center the camera on the map (or the current frame) and back off to see all of it."""
        data = self._map_pos if self._map_pos is not None and len(self._map_pos) else self._frame_pos
        if data is None or len(data) == 0:
            self._view.setCameraPosition(pos=QVector3D(0, 0, 0), distance=20)
            return
        lo = data.min(axis=0).astype(np.float64)
        hi = data.max(axis=0).astype(np.float64)
        center = (lo + hi) / 2.0
        extent = float(np.max(hi - lo))
        distance = max(extent * 1.6, 3.0)
        if not math.isfinite(distance):
            return
        self._view.setCameraPosition(
            pos=QVector3D(float(center[0]), float(center[1]), float(center[2])), distance=distance)

    def follow(self, position) -> None:
        """Move the camera center to the device position, keeping distance and angles."""
        self._view.opts["center"] = QVector3D(float(position[0]), float(position[1]),
                                              float(position[2]))
        self._view.update()

    def grab_image(self):
        """Render the scene into a QImage (needs a visible widget with a GL context)."""
        return self._view.grabFramebuffer()
