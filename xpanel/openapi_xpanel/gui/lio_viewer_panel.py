"""
3D view panel: live LIO point cloud, accumulated map, trajectory and device pose.

Subscribes (read only) to lixel/application/report/lio_pcl and lixel/application/report/lio_pose
and never publishes anything. Messages arrive on the MQTT network thread; decoding and
accumulation run on the "lio-decode" thread of LioPipeline; this panel only draws. The decode
thread tells the UI thread "new data is ready" with a payload-free Qt signal that is coalesced,
and the UI thread then pulls snapshots at its own pace.

All user-visible text is wrapped with self.tr() for .ts/.qm localization.
"""
import threading
import time

from PySide6.QtCore import QEvent, QTimer, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from openapi_xpanel.viewer.pipeline import (
    DEFAULT_MAX_POINTS,
    DEFAULT_VOXEL_SIZE,
    LioPipeline,
)
from openapi_xpanel.viewer.view_widget import LioViewWidget, probe_opengl

TOPIC_PCL = "lixel/application/report/lio_pcl"
TOPIC_POSE = "lixel/application/report/lio_pose"

FRAME_REFRESH_INTERVAL = 1.0 / 15   # seconds between redraws of the current frame and pose
TRACK_REFRESH_INTERVAL = 0.5        # seconds between redraws of the trajectory
MAP_REFRESH_MIN_INTERVAL = 1.0      # seconds between redraws of the accumulated map (at least)
MAP_REFRESH_COST_FACTOR = 20.0      # the map interval is at least this many times the last redraw cost
NO_DATA_SECONDS = 5.0               # report "no data" after this long without a message
TICK_MS = 500                       # housekeeping timer: last refresh, status text, no-data check


class LioViewerPanel(QWidget):
    """3D view tab."""

    # decode thread -> UI thread; carries no data, the UI thread pulls from the pipeline
    data_ready = Signal()
    # short messages for the main window status bar (for example "map is full")
    status_message = Signal(str)

    def __init__(self, controller, parent=None):
        super().__init__(parent)
        self._controller = controller
        self._receiving = False
        self._shut_down = False

        self._notify_lock = threading.Lock()
        self._notified = False

        self._pipeline = LioPipeline(controller.codec(), DEFAULT_VOXEL_SIZE, DEFAULT_MAX_POINTS,
                                     on_update=self._on_pipeline_update)

        # redraw bookkeeping (UI thread only)
        self._frame_version = 0
        self._pose_version = 0
        self._map_version = -1
        self._track_version = -1
        self._last_frame_draw = 0.0
        self._last_track_draw = 0.0
        self._last_map_draw = 0.0
        self._map_interval = MAP_REFRESH_MIN_INTERVAL
        self._map_full_reported = False

        self._build_ui()
        self.retranslate_ui()
        self.data_ready.connect(self._on_data_ready)
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

    # ---- UI ---------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        bar = QHBoxLayout()
        self._start_btn = QPushButton()
        self._start_btn.setCheckable(True)
        self._start_btn.clicked.connect(self._on_start_clicked)
        bar.addWidget(self._start_btn)
        self._clear_btn = QPushButton()
        self._clear_btn.clicked.connect(self._on_clear_clicked)
        bar.addWidget(self._clear_btn)
        self._fit_btn = QPushButton()
        self._fit_btn.clicked.connect(self._on_fit_clicked)
        bar.addWidget(self._fit_btn)
        self._follow_check = QCheckBox()
        bar.addWidget(self._follow_check)

        self._voxel_label = QLabel()
        bar.addWidget(self._voxel_label)
        self._voxel_spin = QDoubleSpinBox()
        self._voxel_spin.setDecimals(2)
        self._voxel_spin.setRange(0.02, 1.00)
        self._voxel_spin.setSingleStep(0.01)
        self._voxel_spin.setValue(DEFAULT_VOXEL_SIZE)
        self._voxel_spin.setKeyboardTracking(False)
        self._voxel_spin.valueChanged.connect(self._on_map_params_changed)
        bar.addWidget(self._voxel_spin)

        self._max_label = QLabel()
        bar.addWidget(self._max_label)
        self._max_spin = QSpinBox()
        self._max_spin.setRange(100_000, 10_000_000)
        self._max_spin.setSingleStep(100_000)
        self._max_spin.setValue(DEFAULT_MAX_POINTS)
        self._max_spin.setKeyboardTracking(False)
        self._max_spin.valueChanged.connect(self._on_map_params_changed)
        bar.addWidget(self._max_spin)
        bar.addStretch(1)
        layout.addLayout(bar)

        # The scene. A throw-away OpenGL context is tried first: without a usable context (offscreen
        # or minimal platform, no GLX/EGL driver, OpenGL below 2.0, no OpenGL modules) the widget is
        # not created at all, because on the xcb platform a failing QOpenGLWidget blacks out the
        # whole window. A text explains why instead; the data pipeline works either way.
        self._view = None
        self._placeholder = None
        self._unavailable = probe_opengl(QGuiApplication.platformName())
        if not self._unavailable[0]:
            try:
                self._view = LioViewWidget()
            except Exception as e:  # noqa: BLE001 - GL context or driver problems
                self._unavailable = ("modules", "%s: %s" % (type(e).__name__, e))
        if self._view is not None:
            layout.addWidget(self._view, 1)
        else:
            self._placeholder = QLabel()
            self._placeholder.setAlignment(Qt.AlignCenter)
            self._placeholder.setWordWrap(True)
            layout.addWidget(self._placeholder, 1)

        self._status_label = QLabel()
        self._status_label.setWordWrap(True)
        layout.addWidget(self._status_label)

    # ---- Retranslate ------------------------------------------------------
    def changeEvent(self, event):  # noqa: N802
        if event.type() == QEvent.LanguageChange:
            self.retranslate_ui()
        super().changeEvent(event)

    def retranslate_ui(self) -> None:
        self._set_start_text()
        self._clear_btn.setText(self.tr("Clear map"))
        self._fit_btn.setText(self.tr("Fit view"))
        self._follow_check.setText(self.tr("Follow device"))
        self._voxel_label.setText(self.tr("Voxel size (m):"))
        self._max_label.setText(self.tr("Max points:"))
        tip = self.tr("Changing the voxel size or the point limit clears the accumulated map.")
        for w in (self._voxel_label, self._voxel_spin, self._max_label, self._max_spin):
            w.setToolTip(tip)
        if self._placeholder is not None:
            self._placeholder.setText(self.unavailable_text())
        self._update_status()

    def unavailable_text(self) -> str:
        """Why the 3D scene cannot be shown (translated), or "" when it is shown."""
        if self._view is not None:
            return ""
        code, detail = self._unavailable
        if code == "platform":
            reason = self.tr('the Qt platform "{platform}" cannot host an OpenGL widget').format(
                platform=detail)
        elif code == "no_context":
            reason = self.tr("Qt cannot create an OpenGL context (no usable GLX or EGL driver)")
        elif code == "make_current":
            reason = self.tr("Qt cannot activate its OpenGL context")
        elif code == "gles":
            reason = self.tr(
                "only OpenGL ES is available, the 3D view needs desktop OpenGL 2.0 or newer")
        elif code == "version":
            reason = self.tr("OpenGL {version} was found, the 3D view needs OpenGL 2.0 or newer"
                             ).format(version=detail)
        else:
            reason = detail
        return self.tr("3D view is not available: {reason}").format(reason=reason)

    def _set_start_text(self) -> None:
        self._start_btn.setText(
            self.tr("Stop receiving") if self._receiving else self.tr("Start receiving"))

    # ---- Receive control --------------------------------------------------
    def _on_start_clicked(self, checked: bool) -> None:
        if checked:
            self._start_receiving()
        else:
            self._stop_receiving()

    def _start_receiving(self) -> None:
        if not self._controller.is_connected():
            self._start_btn.setChecked(False)
            self._set_status_text(self.tr("Device not connected. Please connect first."))
            return
        self._pipeline.start()
        self._controller.subscribe_raw(TOPIC_PCL, self._on_pcl_raw)
        self._controller.subscribe_raw(TOPIC_POSE, self._on_pose_raw)
        self._receiving = True
        self._set_start_text()
        self._update_status()

    def _stop_receiving(self) -> None:
        # only this panel's callbacks are removed: the subscribe panel may use the same topics
        self._controller.unsubscribe(TOPIC_PCL, self._on_pcl_raw)
        self._controller.unsubscribe(TOPIC_POSE, self._on_pose_raw)
        self._receiving = False
        self._start_btn.setChecked(False)
        self._set_start_text()
        self._update_status()

    def on_connected(self) -> None:
        """Called by the main window after a new connection was made (it has no subscriptions)."""
        self.on_disconnected()

    def on_disconnected(self) -> None:
        """Called by the main window after the connection was closed (subscriptions are gone)."""
        self._receiving = False
        self._start_btn.setChecked(False)
        self._set_start_text()
        self._update_status()

    def _on_pcl_raw(self, topic: str, payload: bytes) -> None:
        """MQTT network thread: hand over to the decode thread, nothing else."""
        self._pipeline.submit_pcl(payload)

    def _on_pose_raw(self, topic: str, payload: bytes) -> None:
        self._pipeline.submit_pose(payload)

    # ---- Decode thread -> UI thread ----------------------------------------
    def _on_pipeline_update(self) -> None:
        """Decode thread. At most one signal is in flight until the UI thread has handled it."""
        with self._notify_lock:
            if self._notified or self._shut_down:
                return
            self._notified = True
        try:
            self.data_ready.emit()
        except RuntimeError:  # the widget is already deleted (window closing)
            pass

    def _on_data_ready(self) -> None:
        with self._notify_lock:
            self._notified = False
        self._refresh()

    def _on_tick(self) -> None:
        self._refresh()
        self._update_status()

    # ---- Redraw -------------------------------------------------------------
    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        # a hidden tab skips redraws; catch up when it becomes visible
        self._refresh(force=True)

    def _refresh(self, force: bool = False) -> None:
        if self._view is None or not self.isVisible():
            return
        now = time.monotonic()
        pipe = self._pipeline

        if force or now - self._last_frame_draw >= FRAME_REFRESH_INTERVAL:
            frame = pipe.latest_frame()
            if frame is not None and (force or frame[2] != self._frame_version):
                self._frame_version = frame[2]
                self._view.set_frame(frame[0], frame[1])
            pose = pipe.latest_pose()
            if pose is not None and (force or pose[1] != self._pose_version):
                self._pose_version = pose[1]
                self._view.set_pose(pose[0].position, pose[0].quaternion)
            if pose is not None and self._follow_check.isChecked():
                self._view.follow(pose[0].position)
            self._last_frame_draw = now

        if force or now - self._last_track_draw >= TRACK_REFRESH_INTERVAL:
            if force or pipe.trajectory.version != self._track_version:
                pts, version = pipe.trajectory.snapshot()
                self._track_version = version
                self._view.set_trajectory(pts)
            self._last_track_draw = now

        if (force or now - self._last_map_draw >= self._map_interval) and (
                force or pipe.map.version != self._map_version):
            began = time.monotonic()
            pos, inten, version = pipe.map.snapshot()
            self._map_version = version
            self._view.set_map(pos, inten)
            cost = time.monotonic() - began
            self._map_interval = max(MAP_REFRESH_MIN_INTERVAL, MAP_REFRESH_COST_FACTOR * cost)
            self._last_map_draw = time.monotonic()

    # ---- Toolbar actions ----------------------------------------------------
    def _on_clear_clicked(self) -> None:
        self._pipeline.reset_map()
        self._map_full_reported = False
        if self._view is not None:
            self._view.clear_map()
        # data may have arrived between the reset and now: redraw from a fresh snapshot
        self._map_version = -1
        self._track_version = -1
        self._update_status()

    def _on_fit_clicked(self) -> None:
        if self._view is not None:
            self._view.fit_view()

    def _on_map_params_changed(self, _value) -> None:
        self._pipeline.configure_map(self._voxel_spin.value(), self._max_spin.value())
        self._map_full_reported = False
        if self._view is not None:
            self._view.clear_map()
        self._map_version = -1
        self._track_version = -1  # the map reset hides the trajectory too: redraw it
        self._update_status()

    # ---- Status -------------------------------------------------------------
    def _set_status_text(self, text: str) -> None:
        self._status_label.setText(text)

    def _update_status(self) -> None:
        st = self._pipeline.stats()
        if st.map_full and not self._map_full_reported:
            self._map_full_reported = True
            self.status_message.emit(self._map_full_text(st.map_points))
        if st.frames == 0 and st.poses == 0:
            if self._receiving:
                text = self.tr("Waiting for data...")
            else:
                text = self.tr("Not receiving.")
            self._set_status_text(text)
            return
        map_text = (self.tr("{n} pts (full)") if st.map_full else self.tr("{n} pts")).format(
            n=st.map_points)
        dropped = st.bad_frames + st.unsupported_frames + st.queue_dropped
        parts = [self.tr(
            "{rate:.1f} frames/s | frame: {frame_points} pts | map: {map} | "
            "poses: {poses} | dropped: {dropped}").format(
                rate=st.frame_rate, frame_points=st.frame_points, map=map_text,
                poses=st.poses, dropped=dropped)]
        if st.map_full:
            parts.append(self._map_full_text(st.map_points))
        if st.unsupported_frames:
            parts.append(self.tr("Zstd frames are not supported."))
        if self._receiving and st.last_data_time and \
                time.monotonic() - st.last_data_time >= NO_DATA_SECONDS:
            secs = int(time.monotonic() - st.last_data_time)
            parts.append(self.tr("No data for {n} s. Check the connection and scan state.")
                         .format(n=secs))
        self._set_status_text("\n".join(parts))

    def _map_full_text(self, points: int) -> str:
        return self.tr(
            "Map is full ({n} points): new points are not added until the map is cleared."
        ).format(n=points)

    # ---- Lifecycle ----------------------------------------------------------
    @property
    def pipeline(self) -> LioPipeline:
        return self._pipeline

    def shutdown(self) -> None:
        """Stop receiving and the decode thread (called when the window closes)."""
        if self._shut_down:
            return
        self._shut_down = True
        self._timer.stop()
        self._pipeline.on_update = None
        if self._receiving:
            self._controller.unsubscribe(TOPIC_PCL, self._on_pcl_raw)
            self._controller.unsubscribe(TOPIC_POSE, self._on_pose_raw)
            self._receiving = False
        self._pipeline.stop()
