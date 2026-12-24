"""PanelController: several callbacks on one topic filter (reference counting)."""
import unittest

from openapi_xpanel.gui.controller import PanelController


class FakeClient:
    """Stands in for OpenApiClient: records what the controller asks of the library."""

    def __init__(self):
        self.subscribed = []  # (filter, dispatcher)
        self.unsubscribed = []
        self.disconnected = False

    def subscribe_raw(self, topic_filter, callback):
        self.subscribed.append((topic_filter, callback))

    def unsubscribe(self, topic):
        self.unsubscribed.append(topic)

    def disconnect(self):
        self.disconnected = True

    def dispatcher(self, topic_filter):
        return [cb for f, cb in self.subscribed if f == topic_filter][-1]


class Recorder:
    def __init__(self):
        self.calls = []

    def a(self, topic, payload):
        self.calls.append(("a", topic, payload))

    def b(self, topic, payload):
        self.calls.append(("b", topic, payload))


def make_controller():
    ctrl = PanelController()
    client = FakeClient()
    ctrl._client = client
    return ctrl, client


class ControllerMuxTest(unittest.TestCase):
    def test_not_connected_subscribe_raises(self):
        ctrl = PanelController()
        with self.assertRaises(RuntimeError):
            ctrl.subscribe_raw("t", lambda t, p: None)

    def test_two_callbacks_register_once_with_client(self):
        ctrl, client = make_controller()
        rec = Recorder()
        ctrl.subscribe_raw("lixel/x", rec.a)
        ctrl.subscribe_raw("lixel/x", rec.b)
        self.assertEqual(len(client.subscribed), 1)
        client.dispatcher("lixel/x")("lixel/x", b"1")
        self.assertEqual(rec.calls, [("a", "lixel/x", b"1"), ("b", "lixel/x", b"1")])

    def test_unsubscribe_with_callback_keeps_others_and_sends_no_unsubscribe(self):
        ctrl, client = make_controller()
        rec = Recorder()
        ctrl.subscribe_raw("lixel/x", rec.a)
        ctrl.subscribe_raw("lixel/x", rec.b)
        ctrl.unsubscribe("lixel/x", rec.a)
        self.assertEqual(client.unsubscribed, [])
        client.dispatcher("lixel/x")("lixel/x", b"2")
        self.assertEqual(rec.calls, [("b", "lixel/x", b"2")])

    def test_last_callback_unsubscribes_from_client(self):
        ctrl, client = make_controller()
        rec = Recorder()
        ctrl.subscribe_raw("lixel/x", rec.a)
        ctrl.subscribe_raw("lixel/x", rec.b)
        ctrl.unsubscribe("lixel/x", rec.a)
        ctrl.unsubscribe("lixel/x", rec.b)
        self.assertEqual(client.unsubscribed, ["lixel/x"])
        # Subscribing again registers with the client again.
        ctrl.subscribe_raw("lixel/x", rec.a)
        self.assertEqual(len(client.subscribed), 2)

    def test_unsubscribe_without_callback_removes_all(self):
        ctrl, client = make_controller()
        rec = Recorder()
        ctrl.subscribe_raw("lixel/x", rec.a)
        ctrl.subscribe_raw("lixel/x", rec.b)
        ctrl.unsubscribe("lixel/x")
        self.assertEqual(client.unsubscribed, ["lixel/x"])
        client.dispatcher("lixel/x")("lixel/x", b"3")
        self.assertEqual(rec.calls, [])

    def test_same_callback_registered_once(self):
        ctrl, client = make_controller()
        rec = Recorder()
        ctrl.subscribe_raw("lixel/x", rec.a)
        ctrl.subscribe_raw("lixel/x", rec.a)  # bound methods compare equal
        client.dispatcher("lixel/x")("lixel/x", b"4")
        self.assertEqual(rec.calls, [("a", "lixel/x", b"4")])
        # One unsubscribe removes it completely.
        ctrl.unsubscribe("lixel/x", rec.a)
        self.assertEqual(client.unsubscribed, ["lixel/x"])

    def test_callback_exception_does_not_stop_others(self):
        ctrl, client = make_controller()
        rec = Recorder()

        def bad(topic, payload):
            raise ValueError("boom")

        ctrl.subscribe_raw("lixel/x", bad)
        ctrl.subscribe_raw("lixel/x", rec.b)
        with self.assertLogs("openapi_xpanel.gui.controller", level="ERROR"):
            client.dispatcher("lixel/x")("lixel/x", b"5")
        self.assertEqual(rec.calls, [("b", "lixel/x", b"5")])

    def test_filters_are_independent(self):
        ctrl, client = make_controller()
        rec = Recorder()
        ctrl.subscribe_raw("lixel/#", rec.a)
        ctrl.subscribe_raw("lixel/application/report/lio_pcl", rec.b)
        self.assertEqual(len(client.subscribed), 2)
        ctrl.unsubscribe("lixel/#", rec.a)
        self.assertEqual(client.unsubscribed, ["lixel/#"])
        client.dispatcher("lixel/application/report/lio_pcl")("t", b"6")
        self.assertEqual(rec.calls, [("b", "t", b"6")])

    def test_subscribe_failure_leaves_no_entry(self):
        ctrl, client = make_controller()

        def fail(topic_filter, callback):
            raise RuntimeError("no")

        client.subscribe_raw = fail
        with self.assertRaises(RuntimeError):
            ctrl.subscribe_raw("lixel/x", lambda t, p: None)
        self.assertEqual(ctrl._subs, {})

    def test_unsubscribe_when_not_connected_is_silent(self):
        ctrl = PanelController()
        ctrl.unsubscribe("lixel/x")
        ctrl.unsubscribe("lixel/x", lambda t, p: None)

    def test_disconnect_clears_table(self):
        ctrl, client = make_controller()
        ctrl.subscribe_raw("lixel/x", Recorder().a)
        ctrl.disconnect()
        self.assertTrue(client.disconnected)
        self.assertEqual(ctrl._subs, {})


if __name__ == "__main__":
    unittest.main()
