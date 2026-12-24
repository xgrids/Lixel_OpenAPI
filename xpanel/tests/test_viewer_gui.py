"""GUI wiring of the 3D view on the Qt offscreen platform (the scene itself is not drawn there)."""
import os

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import threading  # noqa: E402
import unittest  # noqa: E402
from unittest import mock  # noqa: E402

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from openapi_xpanel.gui.control_panel import ControlPanel  # noqa: E402
from openapi_xpanel.gui.controller import PanelController  # noqa: E402
from openapi_xpanel.gui.lio_viewer_panel import (  # noqa: E402
    TOPIC_PCL,
    TOPIC_POSE,
    LioViewerPanel,
)
from openapi_xpanel.gui.subscribe_panel import SubscribePanel  # noqa: E402
from tests.helpers import codec, make_pcl_payload, make_pose_payload  # noqa: E402
from tests.test_controller_mux import FakeClient  # noqa: E402

_app = None


def setUpModule():
    global _app
    _app = QApplication.instance() or QApplication([])


class ConnectedFakeClient(FakeClient):
    is_connected = True


class FakeController:
    """Just what LioViewerPanel needs from PanelController."""

    def __init__(self, connected=True):
        self.connected = connected
        self.subscribed = []
        self.unsubscribed = []

    def codec(self):
        return codec()

    def is_connected(self):
        return self.connected

    def subscribe_raw(self, topic_filter, callback):
        self.subscribed.append((topic_filter, callback))

    def unsubscribe(self, topic, callback=None):
        self.unsubscribed.append((topic, callback))


class FakeView:
    """Stands in for LioViewWidget (no OpenGL on the offscreen platform); records trajectory draws."""

    def __init__(self):
        self.trajectory_sizes = []  # point count of every set_trajectory call, in order

    def set_trajectory(self, pts):
        self.trajectory_sizes.append(len(pts))

    def clear_map(self):  # the real widget hides the trajectory here too
        self.trajectory_sizes.append(0)

    def set_frame(self, *_a):
        pass

    def set_map(self, *_a):
        pass

    def set_pose(self, *_a):
        pass

    def follow(self, *_a):
        pass


def frame(seq, n=3, base=0):
    return make_pcl_payload([((base + i) * 1000, 0, 0, 7) for i in range(n)],
                            seq=seq, stamp=seq * 10)


class MainWindowTest(unittest.TestCase):
    def setUp(self):
        self.window = ControlPanel()

    def tearDown(self):
        self.window.close()

    def test_two_tabs(self):
        self.assertEqual(self.window._tabs.count(), 2)
        self.assertEqual(self.window._tabs.tabText(0), "Control")
        self.assertEqual(self.window._tabs.tabText(1), "3D View")
        self.assertIs(self.window._tabs.widget(1), self.window._viewer_panel)

    def test_publish_and_subscribe_panels_are_in_the_first_tab(self):
        first = self.window._tabs.widget(0)
        self.assertTrue(first.isAncestorOf(self.window._publish_panel))
        self.assertTrue(first.isAncestorOf(self.window._subscribe_panel))

    def test_offscreen_uses_placeholder_and_does_not_crash(self):
        panel = self.window._viewer_panel
        self.assertIsNone(panel._view)
        self.assertIn("3D view is not available", panel._placeholder.text())
        self.assertIn("offscreen", panel._placeholder.text())

    def test_chinese_titles(self):
        self.window.set_language("zh")
        QApplication.processEvents()
        try:
            self.assertEqual(self.window._tabs.tabText(0), "控制")
            self.assertEqual(self.window._tabs.tabText(1), "3D 视图")
            self.assertEqual(self.window._viewer_panel._clear_btn.text(), "清空地图")
            self.assertEqual(self.window._viewer_panel._start_btn.text(), "开始接收")
            self.assertIn("3D 视图不可用", self.window._viewer_panel._placeholder.text())
        finally:
            self.window.set_language("en")
            QApplication.processEvents()
        self.assertEqual(self.window._tabs.tabText(1), "3D View")

    def test_map_full_message_reaches_the_status_bar(self):
        panel = self.window._viewer_panel
        panel.pipeline.configure_map(0.1, 2)
        panel.pipeline.submit_pcl(frame(1, n=5))
        panel.pipeline.process_pending()
        panel._update_status()
        self.assertIn("Map is full", self.window.statusBar().currentMessage())

    def test_close_stops_decode_thread(self):
        panel = self.window._viewer_panel
        panel.pipeline.start()
        self.assertTrue(panel.pipeline._thread.is_alive())
        thread = panel.pipeline._thread
        self.window.close()
        self.assertFalse(thread.is_alive())


class ViewerPanelTest(unittest.TestCase):
    def make(self, connected=True):
        self.ctrl = FakeController(connected)
        self.panel = LioViewerPanel(self.ctrl)
        self.addCleanup(self.panel.shutdown)
        return self.panel

    def test_start_when_not_connected_does_nothing(self):
        panel = self.make(connected=False)
        panel._start_btn.click()
        self.assertFalse(panel._start_btn.isChecked())
        self.assertEqual(self.ctrl.subscribed, [])
        self.assertIn("not connected", panel._status_label.text())

    def test_start_and_stop_subscribe_and_unsubscribe_own_callbacks(self):
        panel = self.make()
        panel._start_btn.click()
        self.assertTrue(panel._start_btn.isChecked())
        self.assertEqual(panel._start_btn.text(), "Stop receiving")
        self.assertEqual([t for t, _cb in self.ctrl.subscribed], [TOPIC_PCL, TOPIC_POSE])
        self.assertEqual(TOPIC_PCL, "lixel/application/report/lio_pcl")
        self.assertEqual(TOPIC_POSE, "lixel/application/report/lio_pose")
        self.assertIn("Waiting for data", panel._status_label.text())
        panel._start_btn.click()
        self.assertEqual(panel._start_btn.text(), "Start receiving")
        self.assertEqual(self.ctrl.unsubscribed,
                         [(TOPIC_PCL, panel._on_pcl_raw), (TOPIC_POSE, panel._on_pose_raw)])

    def test_viewer_only_subscribes_never_publishes(self):
        panel = self.make()
        self.assertFalse(hasattr(self.ctrl, "publish"))
        panel._start_btn.click()  # would raise AttributeError if the panel published

    def test_disconnect_resets_receiving_state(self):
        panel = self.make()
        panel._start_btn.click()
        panel.on_disconnected()
        self.assertFalse(panel._start_btn.isChecked())
        self.assertEqual(panel._start_btn.text(), "Start receiving")

    def test_pipeline_data_shows_in_status(self):
        panel = self.make()
        panel.pipeline.submit_pcl(frame(1))
        panel.pipeline.submit_pose(make_pose_payload(1, 2, 3, seq=1, stamp=1))
        panel.pipeline.process_pending()
        panel._update_status()
        text = panel._status_label.text()
        self.assertIn("frame: 3 pts", text)
        self.assertIn("map: 3 pts", text)
        self.assertIn("poses: 1", text)

    def test_signal_is_coalesced_until_the_ui_handled_it(self):
        panel = self.make()
        hits = []
        panel.data_ready.connect(lambda: hits.append(1))

        def decode_thread():
            for _ in range(5):
                panel._on_pipeline_update()

        t = threading.Thread(target=decode_thread)
        t.start()
        t.join()
        QApplication.processEvents()
        self.assertEqual(len(hits), 1)
        # the slot ran, so the next update may signal again
        t = threading.Thread(target=decode_thread)
        t.start()
        t.join()
        QApplication.processEvents()
        self.assertEqual(len(hits), 2)

    def test_signal_from_decode_thread_end_to_end(self):
        panel = self.make()
        got = threading.Event()
        panel.data_ready.connect(got.set)
        panel.pipeline.start()
        panel.pipeline.submit_pcl(frame(1))
        for _ in range(200):
            QApplication.processEvents()
            if got.wait(0.01):
                break
        self.assertTrue(got.is_set())

    def test_clear_map_button(self):
        panel = self.make()
        panel.pipeline.submit_pcl(frame(1))
        panel.pipeline.submit_pose(make_pose_payload(0, 0, 0, seq=1, stamp=1))
        panel.pipeline.process_pending()
        self.assertEqual(len(panel.pipeline.map), 3)
        panel._clear_btn.click()
        self.assertEqual((len(panel.pipeline.map), len(panel.pipeline.trajectory)), (0, 0))
        self.assertIsNotNone(panel.pipeline.latest_frame())

    def test_changing_parameters_clears_the_map(self):
        panel = self.make()
        panel.pipeline.submit_pcl(frame(1))
        panel.pipeline.process_pending()
        self.assertEqual(panel._voxel_spin.value(), 0.10)
        self.assertEqual(panel._max_spin.value(), 2_000_000)
        panel._voxel_spin.setValue(0.2)
        self.assertEqual((len(panel.pipeline.map), panel.pipeline.map.voxel_size), (0, 0.2))
        panel.pipeline.submit_pcl(frame(2))
        panel.pipeline.process_pending()
        panel._max_spin.setValue(300_000)
        self.assertEqual((len(panel.pipeline.map), panel.pipeline.map.max_points), (0, 300_000))


    def test_changing_parameters_redraws_the_trajectory(self):
        """N-1: the map reset hides the trajectory in the view; it must be drawn again."""
        panel = self.make()
        panel._view = FakeView()
        panel.show()
        for i, x in enumerate((0.0, 1.0, 2.0)):
            panel.pipeline.submit_pose(make_pose_payload(x, 0, 0, seq=i + 1, stamp=i + 1))
        panel.pipeline.process_pending()
        self.assertEqual(len(panel.pipeline.trajectory), 3)
        panel._refresh(force=True)
        self.assertEqual(panel._view.trajectory_sizes[-1], 3)
        for change in (lambda: panel._voxel_spin.setValue(0.2),
                       lambda: panel._max_spin.setValue(300_000)):
            change()
            self.assertEqual(panel._view.trajectory_sizes[-1], 0)  # hidden by the map reset
            self.assertEqual(panel._track_version, -1)
            panel._last_track_draw = 0.0
            panel._refresh()  # the periodic redraw, not forced
            self.assertEqual(panel._view.trajectory_sizes[-1], 3)
        self.assertEqual(len(panel.pipeline.trajectory), 3)  # the data itself was never lost


class UnavailableTextTest(unittest.TestCase):
    """B-1 / E-1: why the 3D scene is missing is shown in the 3D tab and in the status bar."""

    CASES = (
        (("no_context", ""), "Qt cannot create an OpenGL context",
         "Qt 无法创建 OpenGL 上下文"),
        (("make_current", ""), "Qt cannot activate its OpenGL context", "Qt 无法激活其 OpenGL 上下文"),
        (("gles", ""), "only OpenGL ES is available", "只有 OpenGL ES 可用"),
        (("version", "1.4"), "OpenGL 1.4 was found, the 3D view needs OpenGL 2.0 or newer",
         "检测到 OpenGL 1.4，3D 视图需要 OpenGL 2.0 或更高版本"),
        (("platform", "offscreen"), 'the Qt platform "offscreen" cannot host an OpenGL widget',
         "Qt 平台“offscreen”无法承载 OpenGL 控件"),
        (("modules", "ImportError: libGL.so.1"), "ImportError: libGL.so.1", "ImportError: libGL.so.1"),
    )

    def test_each_probe_result_gets_a_placeholder_in_both_languages(self):
        for result, english, chinese in self.CASES:
            with self.subTest(result=result):
                with mock.patch("openapi_xpanel.gui.lio_viewer_panel.probe_opengl",
                                return_value=result):
                    panel = LioViewerPanel(FakeController())
                self.addCleanup(panel.shutdown)
                self.assertIsNone(panel._view)
                self.assertIn("3D view is not available: ", panel._placeholder.text())
                self.assertIn(english, panel._placeholder.text())
                win = ControlPanel()
                try:
                    win.set_language("zh")
                    QApplication.processEvents()
                    with mock.patch.object(win._viewer_panel, "_unavailable", result):
                        win._viewer_panel.retranslate_ui()
                        self.assertIn("3D 视图不可用：", win._viewer_panel._placeholder.text())
                        self.assertIn(chinese, win._viewer_panel._placeholder.text())
                finally:
                    win.set_language("en")
                    win.close()

    def test_status_bar_shows_the_reason_at_startup_and_when_the_tab_opens(self):
        win = ControlPanel()
        self.addCleanup(win.close)
        self.assertIn("3D view is not available", win.statusBar().currentMessage())
        win.statusBar().showMessage("Connected: x")
        win._tabs.setCurrentIndex(1)
        self.assertIn("3D view is not available", win.statusBar().currentMessage())
        win.statusBar().showMessage("other")
        win._tabs.setCurrentIndex(0)  # leaving the tab does not touch the message
        self.assertEqual(win.statusBar().currentMessage(), "other")

    def test_usable_view_shows_no_text(self):
        with mock.patch("openapi_xpanel.gui.lio_viewer_panel.probe_opengl", return_value=("", "")), \
                mock.patch("openapi_xpanel.gui.lio_viewer_panel.LioViewWidget",
                           side_effect=QWidget):
            panel = LioViewerPanel(FakeController())
        self.addCleanup(panel.shutdown)
        self.assertEqual(panel.unavailable_text(), "")

    def test_widget_creation_failure_becomes_a_placeholder(self):
        with mock.patch("openapi_xpanel.gui.lio_viewer_panel.probe_opengl", return_value=("", "")), \
                mock.patch("openapi_xpanel.gui.lio_viewer_panel.LioViewWidget",
                           side_effect=RuntimeError("boom")):
            panel = LioViewerPanel(FakeController())
        self.addCleanup(panel.shutdown)
        self.assertIn("RuntimeError: boom", panel._placeholder.text())
        self.assertNotEqual(panel.unavailable_text(), "")


class SharedTopicTest(unittest.TestCase):
    """The subscribe panel and the 3D view use the same topic: unsubscribing in one keeps the other."""

    def test_unsubscribing_in_the_subscribe_panel_keeps_the_view_alive(self):
        ctrl = PanelController()
        client = ConnectedFakeClient()
        ctrl._client = client
        viewer = LioViewerPanel(ctrl)
        self.addCleanup(viewer.shutdown)
        sub = SubscribePanel(ctrl)

        viewer._start_btn.click()
        self.assertTrue(viewer._receiving)
        sub._do_subscribe(TOPIC_PCL)
        self.assertEqual(sum(1 for f, _ in client.subscribed if f == TOPIC_PCL), 1)

        sub._sub_list.selectAll()
        sub._on_unsub_all()
        self.assertEqual(client.unsubscribed, [])  # the view still listens

        client.dispatcher(TOPIC_PCL)(TOPIC_PCL, frame(1))
        viewer.pipeline.process_pending()
        self.assertEqual(viewer.pipeline.stats().frames, 1)

        viewer._start_btn.click()  # the view stops: now the broker unsubscribe goes out
        self.assertEqual(sorted(client.unsubscribed), sorted([TOPIC_PCL, TOPIC_POSE]))


if __name__ == "__main__":
    unittest.main()
