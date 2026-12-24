"""
Controller: adapter layer between the GUI and example.core.OpenApiClient.

Centrally manages a single client connection and offers a unified calling entry
point to the panels, so widgets do not depend on MQTT details directly.
"""
from __future__ import annotations

import logging
import threading

from example.core import ClientOptions, OpenApiClient, ProtoCodec

logger = logging.getLogger(__name__)


class PanelController:
    """Wraps connection and requests for the GUI panels."""

    def __init__(self) -> None:
        self._codec = ProtoCodec()
        self._client: OpenApiClient | None = None
        self._openapi_key: str = ""
        # Several panels may subscribe to the same topic filter (for example the subscribe panel
        # and the 3D view). OpenApiClient.unsubscribe(topic) drops every callback of that filter,
        # so the controller keeps its own table {filter: [callback, ...]}, registers one
        # dispatcher per filter with the client, and only unsubscribes from the broker once the
        # last callback of a filter is gone.
        self._subs_lock = threading.Lock()
        self._subs: dict[str, list] = {}

    # ---- Connection management --------------------------------------------
    def connect(self, options: ClientOptions) -> None:
        self.disconnect()
        with self._subs_lock:
            self._subs.clear()
        self._openapi_key = options.openapi_key
        client = OpenApiClient(options, codec=self._codec)
        client.connect()
        self._client = client

    def set_openapi_key(self, key: str) -> None:
        """Update the current OpenAPI Key (for template injection; can be set before connecting)."""
        self._openapi_key = key

    def openapi_key(self) -> str:
        return self._openapi_key

    def disconnect(self) -> None:
        if self._client is not None:
            self._client.disconnect()
            self._client = None
        # A new client starts without any subscription.
        with self._subs_lock:
            self._subs.clear()

    def is_connected(self) -> bool:
        return self._client is not None and self._client.is_connected

    # ---- Call forwarding ---------------------------------------------------
    def publish(self, topic, message, payload) -> None:
        """Publish a request message (does not wait for a response)."""
        if self._client is None:
            raise RuntimeError("Not connected")
        self._client.publish(topic, message, payload)

    def subscribe_raw(self, topic_filter, callback) -> None:
        """Subscribe (raw bytes, wildcard-aware); callback is (topic, payload_bytes).

        The same callback is registered once per filter. The client is asked to subscribe only
        for the first callback of a filter.
        """
        client = self._client
        if client is None:
            raise RuntimeError("Not connected")
        with self._subs_lock:
            callbacks = self._subs.get(topic_filter)
            first = callbacks is None
            if first:
                callbacks = self._subs[topic_filter] = []
            if callback not in callbacks:
                callbacks.append(callback)
        if first:
            try:
                client.subscribe_raw(topic_filter, self._make_dispatcher(topic_filter))
            except Exception:
                with self._subs_lock:
                    self._subs.pop(topic_filter, None)
                raise

    def unsubscribe(self, topic, callback=None) -> None:
        """Unsubscribe from a topic filter.

        With ``callback=None`` every callback of the filter is removed (the previous behavior).
        With a callback only that one is removed, and the broker is told to unsubscribe only
        when no callback is left for the filter.
        """
        client = self._client
        with self._subs_lock:
            callbacks = self._subs.get(topic)
            if callback is not None and callbacks is not None:
                if callback in callbacks:
                    callbacks.remove(callback)
                if callbacks:
                    return
            self._subs.pop(topic, None)
        if client is not None:
            client.unsubscribe(topic)

    def _make_dispatcher(self, topic_filter):
        """Return the one callback registered with the client for this filter."""
        def dispatch(topic, payload):
            with self._subs_lock:
                callbacks = list(self._subs.get(topic_filter, ()))
            for cb in callbacks:
                try:
                    cb(topic, payload)
                except Exception:  # noqa: BLE001
                    logger.exception("subscription callback failed for topic %s", topic)
        return dispatch

    # ---- Decode ------------------------------------------------------------
    def codec(self) -> ProtoCodec:
        """The protobuf codec shared by all panels."""
        return self._codec

    def decode(self, message: str, payload: bytes) -> dict:
        return self._codec.decode(message, payload)

    # ---- Template ----------------------------------------------------------
    def default_json(self, message: str) -> str:
        return self._codec.default_json(message)
