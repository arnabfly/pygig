"""Sending requests to providers: streamed answers, and retries when a provider is busy.

Answers are streamed: the provider sends the answer in small pieces as it is written,
as "server-sent events", one per line:
    data: {"choices": [{"delta": {"content": "Hel"}}]}
    data: {"choices": [{"delta": {"content": "lo"}}]}
    data: [DONE]
stream() yields the text after each "data:", and the translators read it.

A busy provider answers 429 (too many requests) or 5xx (a problem on its side).
These usually clear within seconds, so the request is retried: three attempts in
total, waiting 2 s and then 4 s, or as long as the provider's Retry-After header
asks (capped at 30 s). Other errors are reported at once, since a retry would not help.
"""

import time

import httpx

from pygig.ai.errors import ProviderError, status_error, unreachable_error

ATTEMPTS = 3
RETRY_STATUSES = [429, 500, 502, 503, 504, 529]   # 529 is Anthropic's "overloaded"
MAX_WAIT = 30                                      # seconds


def stream(label, base_url, url, body, headers, timeout):
    """POST body as JSON to url and yield the data of each event, as text.

    timeout: most seconds to wait for the next piece of the answer.
    Raises ProviderError if the provider cannot be reached or answers with an error.
    """
    attempt = 0
    while True:
        attempt = attempt + 1
        try:
            with httpx.stream("POST", url, json=body, headers=headers, timeout=timeout) as response:
                busy = response.status_code in RETRY_STATUSES and attempt < ATTEMPTS
                if not busy:
                    if response.status_code != 200:
                        response.read()                  # the error message is in the body
                        raise status_error(label, response)
                    for line in response.iter_lines():
                        if line.startswith("data:"):
                            data = line[5:].strip()
                            if data == "[DONE]":         # the chat format's end marker
                                return
                            yield data
                    return
                wait = waiting_time(response, attempt)
        except httpx.TimeoutException:
            raise ProviderError(f"{label}: no answer within {timeout} seconds.",
                                "Try again, or try a smaller model.")
        except httpx.ConnectError as err:
            raise unreachable_error(label, base_url, err)
        except httpx.HTTPError as err:                   # the connection broke part-way
            raise ProviderError(f"{label}: the connection was lost ({err}).", "Try again.")
        time.sleep(wait)


def waiting_time(response, attempt):
    """Seconds to wait before the next attempt: Retry-After if given, else 2 s, 4 s, ..."""
    wait = 2 * attempt
    retry_after = response.headers.get("retry-after", "")
    if retry_after.isdigit():
        wait = int(retry_after)
    return min(wait, MAX_WAIT)
