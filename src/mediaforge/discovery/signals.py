"""Free, official demand signals (requirements-review §4). No scraping, no unofficial endpoints.

* Wikipedia Pageviews REST API (Wikimedia): evergreen interest proxy.
* YouTube Data API v3 (optional key): count of strong competitors in the top 10 results.

Missing data is returned as ``value=None`` with a reason, never as zero.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import quote

import httpx

from mediaforge.media.ports import PermanentProviderError, RetryableProviderError

USER_AGENT = "MediaForge/0.1 (editorial research tool; https://github.com)"
WIKI_SEARCH = "https://en.wikipedia.org/w/api.php"
PAGEVIEWS = "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user"
YT_SEARCH = "https://www.googleapis.com/youtube/v3/search"
YT_VIDEOS = "https://www.googleapis.com/youtube/v3/videos"
STRONG_COMPETITOR_VIEWS = 100_000


@dataclass(frozen=True)
class Signal:
    kind: str
    value: float | None
    unit: str | None
    window: str | None
    source_url: str | None
    quality: str
    note: str | None


def _check(resp: httpx.Response) -> None:
    if resp.status_code == 429 or resp.status_code >= 500:
        raise RetryableProviderError(f"HTTP {resp.status_code} from {resp.request.url.host}")
    if resp.status_code >= 400 and resp.status_code != 404:
        raise PermanentProviderError(f"HTTP {resp.status_code} from {resp.request.url.host}")


def _months_window(now: datetime, months: int = 12) -> tuple[str, str, str]:
    end = now.replace(day=1) - timedelta(days=1)  # last day of previous month
    start = (end.replace(day=1) - timedelta(days=31 * (months - 1))).replace(day=1)
    return start.strftime("%Y%m01"), end.strftime("%Y%m%d"), f"{start:%Y-%m}..{end:%Y-%m}"


def wikipedia_pageviews(client: httpx.Client, title: str, now: datetime, article: str | None = None) -> Signal:
    try:
        if article is None:
            r = client.get(
                WIKI_SEARCH,
                params={"action": "opensearch", "search": title, "limit": 1, "namespace": 0, "format": "json"},
                headers={"User-Agent": USER_AGENT},
            )
            _check(r)
            data = r.json()
            if len(data) < 4 or not data[1]:
                return Signal(
                    "wikipedia_pageviews",
                    None,
                    "views/month",
                    None,
                    None,
                    "actual",
                    "No matching Wikipedia article found",
                )
            article = str(data[1][0])
        start, end, window = _months_window(now)
        art = quote(article.replace(" ", "_"), safe="")
        url = f"{PAGEVIEWS}/{art}/monthly/{start}/{end}"
        r = client.get(url, headers={"User-Agent": USER_AGENT})
        _check(r)
        if r.status_code == 404:
            return Signal(
                "wikipedia_pageviews", None, "views/month", window, url, "actual", f"No pageview data for '{article}'"
            )
        items = r.json().get("items", [])
        if not items:
            return Signal("wikipedia_pageviews", None, "views/month", window, url, "actual", "Empty pageview series")
        avg = sum(int(i["views"]) for i in items) / len(items)
        return Signal(
            "wikipedia_pageviews",
            round(avg, 1),
            "views/month",
            window,
            f"https://en.wikipedia.org/wiki/{art}",
            "actual",
            f"Mean of {len(items)} monthly values for article '{article}'",
        )
    except httpx.TimeoutException as e:
        raise RetryableProviderError("Wikimedia timeout") from e


def youtube_competition(client: httpx.Client, title: str, api_key: str | None) -> Signal:
    if not api_key:
        return Signal(
            "youtube_competition",
            None,
            "strong competitors in top 10",
            None,
            None,
            "actual",
            "YouTube Data API key not configured; value unknown",
        )
    try:
        r = client.get(
            YT_SEARCH,
            params={
                "part": "id",
                "q": title,
                "type": "video",
                "maxResults": 10,
                "relevanceLanguage": "en",
                "key": api_key,
            },
        )
        _check(r)
        ids = [i["id"]["videoId"] for i in r.json().get("items", []) if "videoId" in i.get("id", {})]
        if not ids:
            return Signal(
                "youtube_competition", 0.0, "strong competitors in top 10", "current", None, "actual", "No results"
            )
        r = client.get(YT_VIDEOS, params={"part": "statistics", "id": ",".join(ids), "key": api_key})
        _check(r)
        strong = sum(
            1
            for v in r.json().get("items", [])
            if int(v.get("statistics", {}).get("viewCount", 0)) >= STRONG_COMPETITOR_VIEWS
        )
        return Signal(
            "youtube_competition",
            float(strong),
            "strong competitors in top 10",
            "current",
            "https://www.youtube.com/results?search_query=" + quote(title),
            "actual",
            f"{strong} of top {len(ids)} results have >= {STRONG_COMPETITOR_VIEWS:,} views",
        )
    except httpx.TimeoutException as e:
        raise RetryableProviderError("YouTube timeout") from e
