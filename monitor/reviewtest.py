"""2차 판정 비교 (2026-12-28 사용자: 2차를 Haiku 로 내려도 되는지 일주일만 재 봄)

- 판정은 지금처럼 REVIEW_MODEL(Sonnet) 결과만 씀. 같은 기사를 CLAUDE_MODEL(Haiku)에게도 물어 다른 것만 적어 둠.
- UNTIL(한국 날짜)이 지나면 저절로 멈춤. 비교가 실패해도 판정에는 영향 없음.
- 공개 로그에는 건수만, 기사 제목·업체명은 Firestore runs(설정 > 고급 > 실행 기록)에만.
"""
import json
import logging
import threading
from collections import Counter

from . import config, store

log = logging.getLogger(__name__)

UNTIL = "2027-01-04"
_lock = threading.Lock()
_pairs: dict[str, Counter] = {"company": Counter(), "geo": Counter()}  # "1차>Sonnet>Haiku" → 건수
_diffs: list[dict] = []
_failed = [0]


def on() -> bool:
    return bool(config.REVIEW_MODEL) and config.REVIEW_MODEL != config.CLAUDE_MODEL and store.now_kst().strftime("%Y-%m-%d") <= UNTIL


def compare(kind: str, ask, rows) -> None:
    """ask() = Haiku 판정 {번호: 등급}, rows = [{idx, who, title, first, sonnet, why}]"""
    if not rows or not on():
        return
    try:
        got = ask()
        with _lock:
            for r in rows:
                h = got.get(r["idx"])
                if h is None:
                    _failed[0] += 1
                    continue
                level, why = h
                _pairs[kind][f"{r['first']}>{r['sonnet']}>{level}"] += 1
                if level != r["sonnet"]:
                    _diffs.append({"kind": kind, "who": r["who"], "title": (r["title"] or "")[:140], "first": r["first"], "sonnet": r["sonnet"],
                                   "haiku": level, "why_sonnet": (r.get("why") or "")[:200], "why_haiku": (why or "")[:200]})
    except Exception as e:
        with _lock:
            _failed[0] += len(rows)
        log.warning("2차 비교 실패 (판정에는 영향 없음): %s", type(e).__name__)


def save() -> None:
    """실행이 끝날 때 한 번: 비교한 것이 있으면 실행 기록 한 줄로 남김"""
    try:
        if not any(_pairs.values()) and not _failed[0]:
            return
        res: dict = {"failed": _failed[0], "until": UNTIL}
        for k, c in _pairs.items():
            split = [(p.split(">"), n) for p, n in c.items()]
            res[k] = {"n": sum(c.values()), "diff": sum(n for (_, s, h), n in split if s != h),
                      "sonnet_changed": sum(n for (f, s, _), n in split if f != s), "pairs": dict(c)}
        log.info("2차 비교: %s", json.dumps(res, ensure_ascii=False))
        store.log_run("reviewtest", True, {**res, "diffs": _diffs[:80]})
    except Exception as e:
        log.warning("2차 비교 기록 실패: %s", type(e).__name__)
