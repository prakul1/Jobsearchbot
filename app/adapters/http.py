import httpx
from tenacity import retry, stop_after_attempt, wait_exponential_jitter


def _wait_strategy(retry_state):
    exc = retry_state.outcome.exception() if retry_state.outcome else None
    if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429:
        retry_after = exc.response.headers.get("Retry-After")
        if retry_after is not None:
            try:
                return float(retry_after)
            except ValueError:
                pass
    return wait_exponential_jitter(initial=1, max=30)(retry_state)


@retry(stop=stop_after_attempt(5), wait=_wait_strategy, reraise=True)
def get_json(
    url: str,
    *,
    params: dict | None = None,
    headers: dict | None = None,
    timeout: float = 15.0,
):
    response = httpx.get(url, params=params, headers=headers, timeout=timeout)
    response.raise_for_status()
    return response.json()
