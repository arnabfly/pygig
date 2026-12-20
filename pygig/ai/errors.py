"""Provider errors, expressed in plain language with a hint for the user.

Both translators raise ProviderError, so a failure is reported the same way
whichever provider is in use.
"""

class ProviderError(Exception):
    """A failed model call, with a hint on what to do about it."""

    def __init__(self, message, hint, status=None):
        super().__init__(message)
        self.hint = hint            # e.g. "The key was rejected. Check the key."
        self.status = status        # HTTP status code; None if the server was not reached


# Hints for the status codes providers commonly return.
HINTS = {
    400: "The provider rejected the request. The message above says why.",
    401: "The key was rejected. Check the key.",
    403: "Access denied. The account may not have access to this model.",
    404: "Model or address not found. Check the model name and the address.",
    429: "Rate limit reached, or no credit left. Wait a moment, or check the account's billing.",
}


def status_error(label, response):
    """Build a ProviderError for a response whose status is not 200."""
    status = response.status_code
    hint = HINTS.get(status, "The provider is having problems. Try again in a moment.")
    return ProviderError(f"{label}: {status} {error_text(response)}", hint, status)


def unreachable_error(label, base_url, err):
    """Build a ProviderError for a request that never reached the server."""
    return ProviderError(f"{label}: could not reach {base_url} ({err})",
                         "Check the internet connection and the address. "
                         "For a local model: is Ollama or LM Studio running?")


def error_text(response):
    """The provider's own error message, or the start of the raw response if there is none."""
    try:
        return response.json()["error"]["message"]   # shape used by OpenAI and Anthropic
    except Exception:
        return response.text[:200]
