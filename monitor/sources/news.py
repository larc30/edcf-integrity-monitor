"""뉴스 수집: 네이버 검색 API + Google News RSS

모든 결과는 출처(매체명, 원문 URL, 게시일)를 함께 반환한다.
"""
import logging
import threading
import time
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus, urlparse

import httpx

from .. import config
from ..textutil import parse_date, parse_ms, strip_html

log = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(20.0)

# Google News RSS 언어/지역 설정
_GNEWS_LOCALE = {
    "ko": ("ko", "KR", "KR:ko"),
    "en": ("en-US", "US", "US:en"),
    "id": ("id", "ID", "ID:id"),
}


# Google 뉴스는 짧은 시간에 요청이 몰리면 429·503 으로 잠시 막는다 (하루 한도가 아니라 '속도' 제한).
# 여러 스레드가 동시에 불러도 Google 호출 사이에 최소 간격을 두고, 막히면 모든 스레드가 같이 쉬었다가 간격을 넓혀 다시 시도한다.
# 한 번 실행하는 동안 여러 번 막히면(_G_MAX_BLOCKS) 그 실행에서는 Google 을 더 부르지 않는다
# (2026-11-29~30 아침 스캔: 막힌 Google 을 업체마다 세 번씩 다시 부르느라 스캔 시간이 두 배 · 수원국 뉴스 25개국 실패).
_G_GAP = 0.6  # 초 (막힐 때마다 두 배, 최대 2.4초)
_G_REST = (20, 40, 60, 60)  # 막힐 때마다 모두 쉬는 시간(초)
_G_MAX_BLOCKS = len(_G_REST)
_g_lock = threading.Lock()
_g_last = [0.0]
_g = {"gap": _G_GAP, "blocks": 0, "off": False, "skipped": 0, "calls": 0, "codes": {}}


class GoogleOff(RuntimeError):
    """이번 실행에서 Google 뉴스가 계속 막혀 더 부르지 않음 (오류로 세지 않고 건수만 남김)"""


def google_state() -> dict:
    """공개 로그용 건수: 부른 횟수 · 막힌 횟수(코드별) · 건너뛴 횟수"""
    return {"calls": _g["calls"], "blocks": _g["blocks"], "codes": dict(_g["codes"]), "off": _g["off"], "skipped": _g["skipped"]}


def google_reset():
    _g.update(gap=_G_GAP, blocks=0, off=False, skipped=0, calls=0, codes={})
    _g_last[0] = 0.0


def _google_get(url: str, sleep=time.sleep):
    r = None
    for attempt in range(3):
        with _g_lock:
            if _g["off"]:
                _g["skipped"] += 1
                raise GoogleOff("Google 뉴스가 계속 막혀 이번 실행에서는 건너뜀")
            gap = _g["gap"] - (time.monotonic() - _g_last[0])
            if gap > 0:
                sleep(gap)
            _g_last[0] = time.monotonic()
            _g["calls"] += 1
        r = httpx.get(url, timeout=_TIMEOUT, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
        if r.status_code not in (429, 503):  # 503 도 요청이 몰렸을 때의 일시 차단
            break
        with _g_lock:
            _g["codes"][str(r.status_code)] = _g["codes"].get(str(r.status_code), 0) + 1
            if not _g["off"] and time.monotonic() >= _g_last[0]:  # 쉬는 중에 돌아온 다른 스레드의 실패는 같은 차단으로 봄
                _g["blocks"] += 1
                if _g["blocks"] > _G_MAX_BLOCKS:
                    _g["off"] = True
                    log.warning("Google 뉴스가 %d번 막혀 이번 실행에서는 더 부르지 않음", _g["blocks"])
                else:
                    rest = _G_REST[_g["blocks"] - 1]
                    _g["gap"] = min(_g["gap"] * 2, 2.4)
                    _g_last[0] = time.monotonic() + rest  # 다음 호출은 모두 이만큼 기다림
                    log.warning("Google 뉴스 %s: %d초 쉬고 간격 %.1f초로", r.status_code, rest, _g["gap"])
    r.raise_for_status()
    return r


def _http(url) -> str:
    """기사 주소는 http(s) 만 받음 (화면·메일에서 링크로 쓰이므로 다른 형식은 비움)"""
    u = str(url or "").strip()
    return u if u.lower().startswith(("http://", "https://")) else ""


def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc.replace("www.", "")
    except Exception:
        return ""


APIHUB_NEWS_URL = "https://naverapihub.apigw.ntruss.com/search/v1/news"
LEGACY_NEWS_URL = "https://openapi.naver.com/v1/search/news.json"


def naver_endpoint() -> tuple[str, dict] | None:
    """NAVER API HUB 키가 있으면 우선, 없으면 (구) 개발자센터 키. 둘 다 없으면 None.
    검색 조건(query·display·sort)과 결과 형식은 두 방식이 같다."""
    if config.NAVER_APIHUB_KEY_ID and config.NAVER_APIHUB_KEY:
        return APIHUB_NEWS_URL, {"X-NCP-APIGW-API-KEY-ID": config.NAVER_APIHUB_KEY_ID, "X-NCP-APIGW-API-KEY": config.NAVER_APIHUB_KEY}
    if config.NAVER_CLIENT_ID and config.NAVER_CLIENT_SECRET:
        return LEGACY_NEWS_URL, {"X-Naver-Client-Id": config.NAVER_CLIENT_ID, "X-Naver-Client-Secret": config.NAVER_CLIENT_SECRET}
    return None


def naver_enabled() -> bool:
    return naver_endpoint() is not None


_N_GAP = 0.12  # 초
_n_lock = threading.Lock()
_n_last = [0.0]


def naver_news(query: str, display: int | None = None, sort: str = "date") -> list[dict]:
    """sort: date(최신순) / sim(관련도순 — 오래된 사건도 잡힘)"""
    ep = naver_endpoint()
    if not ep:
        return []
    url, headers = ep
    try:
        for wait in (0, 2):  # 초당 호출 제한(약 10회)에 걸리지 않게 호출 사이를 0.12초 띄우고, 429 면 한 번 더
            if wait:
                time.sleep(wait)
            with _n_lock:
                gap = _N_GAP - (time.monotonic() - _n_last[0])
                if gap > 0:
                    time.sleep(gap)
                _n_last[0] = time.monotonic()
            r = httpx.get(url, params={"query": query, "display": display or config.NEWS_PER_QUERY, "sort": sort}, headers=headers, timeout=_TIMEOUT)
            if r.status_code != 429:
                break
        r.raise_for_status()
    except httpx.HTTPError as e:
        # 공개 로그라 검색어(업체 이름)·주소는 남기지 않음 — 자세한 내용은 실행 기록(Firestore)에
        log.warning("naver news error: %s %s", type(e).__name__, getattr(getattr(e, "response", None), "status_code", ""))
        raise
    out = []
    for it in r.json().get("items", []):
        url = _http(it.get("originallink")) or _http(it.get("link"))
        out.append(
            {
                "title": strip_html(it.get("title")),
                "snippet": strip_html(it.get("description")),
                "url": url,
                "naver_url": _http(it.get("link")),
                "published_at": parse_date(it.get("pubDate")),
                "published_ms": parse_ms(it.get("pubDate")),
                "source_name": _domain(url),
                "via": "네이버 뉴스",
            }
        )
    return out


def google_news(query: str, lang: str = "ko", limit: int | None = None) -> list[dict]:
    if not config.GOOGLE_NEWS_ENABLED:
        return []
    hl, gl, ceid = _GNEWS_LOCALE.get(lang, _GNEWS_LOCALE["en"])
    url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl={hl}&gl={gl}&ceid={ceid}"
    r = _google_get(url)
    root = ET.fromstring(r.content)
    out = []
    for item in list(root.iter("item"))[: limit or config.NEWS_PER_QUERY]:
        title = item.findtext("title") or ""
        src = item.find("source")
        source_name = src.text if src is not None and src.text else ""
        source_home = src.get("url") if src is not None else ""
        if source_name and title.endswith(f" - {source_name}"):
            title = title[: -len(source_name) - 3]
        out.append(
            {
                "title": strip_html(title),
                "snippet": strip_html(item.findtext("description") or "")[:400],
                "url": _http(item.findtext("link")),
                "published_at": parse_date(item.findtext("pubDate")),
                "published_ms": parse_ms(item.findtext("pubDate")),
                "source_name": source_name or _domain(source_home),
                "via": "Google News",
            }
        )
    return out
