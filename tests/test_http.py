# test_http.py - checks streaming and retries (ai/http.py).
# A small fake server on this computer gives prepared status codes, one per request.
# A 200 answer is a short stream of two events, as a provider would send them.

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from pygig.ai import http
from pygig.ai.errors import ProviderError

STREAM = b'data: {"text": "Hel"}\n\ndata: {"text": "lo"}\n\ndata: [DONE]\n\n'


def start_fake_server(statuses):
    """A server that answers each request with the next status from the list. Returns its address."""
    answers = list(statuses)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            status = answers.pop(0)
            if status == 200:
                data = STREAM
            else:
                data = json.dumps({"error": {"message": f"status {status}"}}).encode()
            self.send_response(status)
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):     # keep the test output quiet
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


def no_waiting(monkeypatch):
    """Replace time.sleep with a function that only records the waits, so the test is fast."""
    waits = []

    def record(seconds):
        waits.append(seconds)

    monkeypatch.setattr(http.time, "sleep", record)
    return waits


def test_the_events_of_a_stream_arrive_in_order(monkeypatch):
    address = start_fake_server([200])

    events = list(http.stream("Fake", address, address + "/x", {}, {}, 10))

    assert events == ['{"text": "Hel"}', '{"text": "lo"}']     # [DONE] ends the stream


def test_busy_then_ok(monkeypatch):
    waits = no_waiting(monkeypatch)
    address = start_fake_server([429, 503, 200])

    events = list(http.stream("Fake", address, address + "/x", {}, {}, 10))

    assert len(events) == 2
    assert waits == [2, 4]                 # 2 s after the 1st try, 4 s after the 2nd


def test_still_busy_after_3_tries(monkeypatch):
    waits = no_waiting(monkeypatch)
    address = start_fake_server([500, 500, 500])

    with pytest.raises(ProviderError) as error:
        list(http.stream("Fake", address, address + "/x", {}, {}, 10))

    assert error.value.status == 500       # given up after 3 tries
    assert len(waits) == 2


def test_other_errors_are_not_tried_again(monkeypatch):
    waits = no_waiting(monkeypatch)
    address = start_fake_server([401])

    with pytest.raises(ProviderError) as error:
        list(http.stream("Fake", address, address + "/x", {}, {}, 10))

    assert error.value.status == 401      # a wrong key: trying again would not help
    assert "status 401" in str(error.value)   # the provider's own message is kept
    assert waits == []


def test_a_server_that_is_not_running():
    address = "http://127.0.0.1:9"         # nothing listens on port 9

    with pytest.raises(ProviderError) as error:
        list(http.stream("Fake", address, address + "/x", {}, {}, 10))

    assert "could not reach" in str(error.value)
