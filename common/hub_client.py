"""Talking to the hub: POST to send, a WebSocket thread to listen."""

import json
import threading
import time

import requests
from websockets.sync.client import connect


class HubClient:
    def __init__(self, base_url):
        self.base_url = base_url.rstrip("/")
        self.ws_url = self.base_url.replace("http://", "ws://").replace("https://", "wss://")
        self.session = requests.Session()
        self._last_error_print = 0.0

    def post(self, path, message):
        if hasattr(message, "model_dump"):
            message = message.model_dump()
        try:
            r = self.session.post(self.base_url + path, json=message, timeout=0.5)
            if r.status_code >= 400:
                self._complain(f"hub said {r.status_code} to {path}: {r.text[:200]}")
                return False
            return True
        except requests.RequestException:
            self._complain(f"can't reach the hub at {self.base_url} (is it running?)")
            return False

    def get(self, path):
        try:
            r = self.session.get(self.base_url + path, timeout=0.5)
            return r.json() if r.ok else None
        except requests.RequestException:
            return None

    def subscribe(self, path, on_message):
        """Runs forever in a background thread, reconnecting if the hub restarts."""

        def run():
            while True:
                try:
                    with connect(self.ws_url + path, open_timeout=2) as ws:
                        for raw in ws:
                            on_message(json.loads(raw))
                except Exception:
                    self._complain(f"lost the hub WebSocket {path}, retrying")
                    time.sleep(1.0)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return thread

    def _complain(self, text):
        # don't flood the terminal, one message every 5 s is enough
        now = time.time()
        if now - self._last_error_print > 5:
            print(f"[hub] {text}")
            self._last_error_print = now
