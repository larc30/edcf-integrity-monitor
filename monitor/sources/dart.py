"""DART 기업 목록 / 기업개황

- sync_corp_master(): 전체 기업 고유번호 목록을 data/corp_master.json 으로 저장 (웹페이지 자동완성용, 공개 데이터)
- company_detail(): 대표자·사업자번호·영문명 (스캔 시 업체 정보 자동 보강)
"""
import io
import json
import os
import xml.etree.ElementTree as ET
import zipfile

import logging
import time

import httpx

from .. import config
from ..textutil import norm

log = logging.getLogger(__name__)
_master: dict | None = None
_master_lock = __import__("threading").Lock()


_sync_lock = __import__("threading").Lock()


def _age() -> float:
    p = config.CORP_MASTER_PATH
    return time.time() - p.stat().st_mtime if p.exists() else float("inf")


def sync_corp_master(if_older: float = 0) -> int:
    """if_older(초): 파일이 그보다 새것이면 받지 않음(-1). 아침 실행은 목록 받기와 스캔이 같이 돌므로 한 번에 한 곳만 받게 잠금"""
    if not config.DART_API_KEY:
        raise RuntimeError("DART_API_KEY 가 설정되지 않았습니다.")
    with _sync_lock:
        if if_older and _age() < if_older:  # 기다리는 사이 다른 곳에서 받아 둠
            return -1
        t0 = time.time()
        r = httpx.get(
            "https://opendart.fss.or.kr/api/corpCode.xml",
            params={"crtfc_key": config.DART_API_KEY},
            timeout=180,
        )
        r.raise_for_status()
        log.info("DART 기업목록 다운로드 %.1f초, %.1fMB", time.time() - t0, len(r.content) / 1e6)
        zf = zipfile.ZipFile(io.BytesIO(r.content))
        root = ET.fromstring(zf.read(zf.namelist()[0]))
        rows = []
        for el in root.iter("list"):
            code = (el.findtext("corp_code") or "").strip()
            name = (el.findtext("corp_name") or "").strip()
            if code and name:
                rows.append([code, name, (el.findtext("corp_eng_name") or "").strip(), (el.findtext("stock_code") or "").strip()])
        config.CORP_MASTER_PATH.parent.mkdir(parents=True, exist_ok=True)
        # 다 쓴 뒤 한 번에 바꿔 넣음: 받는 동안 스캔이 같이 돌아도 쓰다 만 파일을 읽지 않게
        tmp = config.CORP_MASTER_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, config.CORP_MASTER_PATH)
        return len(rows)


def company_detail(corp_code: str) -> dict:
    if not (config.DART_API_KEY and corp_code):
        return {}
    r = httpx.get(
        "https://opendart.fss.or.kr/api/company.json",
        params={"crtfc_key": config.DART_API_KEY, "corp_code": corp_code},
        timeout=20,
    )
    r.raise_for_status()
    d = r.json()
    if d.get("status") != "000":
        return {}
    return {"name_en": d.get("corp_name_eng") or "", "ceo": d.get("ceo_nm") or "", "biz_no": d.get("bizr_no") or "",
            "induty_code": d.get("induty_code") or ""}


def load_master() -> dict:
    """기업목록 색인 {정규화된 이름: [[고유번호, 이름, 영문명, 종목코드], ...]}
    저장소의 data/corp_master.json을 쓰고, 없으면 DART에서 내려받는다."""
    global _master
    with _master_lock:  # 여러 업체를 동시에 처리하므로 한 번만 내려받도록
        if _master is None:
            if not config.CORP_MASTER_PATH.exists():
                sync_corp_master(if_older=7 * 86400)
            elif _age() > 7 * 86400:
                # 워크플로의 주간 캐시가 옛 파일을 되살려 놓는 일이 있음 → 7일 넘은 파일이면 새로 받음 (못 받으면 있던 목록 그대로)
                try:
                    sync_corp_master(if_older=7 * 86400)
                except Exception as e:  # noqa: BLE001
                    log.warning("DART 기업목록 새로 받기 실패, 있던 목록 사용: %s", type(e).__name__)
            idx: dict = {}
            for r in json.loads(config.CORP_MASTER_PATH.read_text(encoding="utf-8")):
                idx.setdefault(norm(r[1]), []).append(r)
            _master = idx
    return _master


def reload() -> None:
    """다음에 쓸 때 파일을 다시 읽게 함 (실행 중에 목록을 새로 받은 뒤)"""
    global _master
    with _master_lock:
        _master = None


def names_by_code() -> dict:
    """{고유번호: 지금 DART 기업명} (업체명 변경 알림용, 기업목록에서 바로 만듦: API 호출 없음)"""
    return {r[0]: r[1] for rows in load_master().values() for r in rows}


# 영문자를 한글 이름으로 읽은 것: '삼성SDS' 로 찾아도 DART 의 '삼성에스디에스'가 나오게 (functions 쪽 ko 와 같게)
_KO_LETTER = dict(zip("abcdefghijklmnopqrstuvwxyz", "에이 비 씨 디 이 에프 지 에이치 아이 제이 케이 엘 엠 엔 오 피 큐 알 에스 티 유 브이 더블유 엑스 와이 제트".split()))


def ko(k: str) -> str:
    return "".join(_KO_LETTER.get(ch, ch) for ch in k)


def search_by_name(name: str, limit: int = 8) -> list[tuple[list, bool]]:
    """업체 추가 창의 찾기용: 정확히 같은 이름 먼저 → 이름에 그 글자가 든 곳(상장사 → 짧은 이름 순). [(기업, 정확 일치 여부)]
    functions/index.js searchMaster 와 같게. 자동 채움(dart_fill·스캔)은 여전히 match_by_name(정확 일치)만 씀."""
    target = norm(name)
    if len(target) < 2:
        return []
    m, t2 = load_master(), ko(target)
    exact = list(m.get(target, []))
    exact += [r for k, rows in m.items() if k != target and ko(k) == t2 for r in rows]  # 삼성SDS = 삼성에스디에스
    out = [(r, True) for r in exact[:limit]]
    if len(out) < limit:
        part = [(k, r) for k, rows in m.items() for r in rows if r not in exact and (target in k or t2 in ko(k))]
        part.sort(key=lambda x: (not (x[0].startswith(target) or ko(x[0]).startswith(t2)), not (x[1][3] or "").strip(), len(x[0])))
        out += [(r, False) for _, r in part[:limit - len(out)]]
    return out


def match_by_name(name: str) -> tuple[list, list]:
    """업체명 정확 일치(법인표기·공백 무시) 후보. (후보 목록, 상장사 후보)"""
    target = norm(name)
    if len(target) < 2:
        return [], []
    cands = load_master().get(target, [])
    return cands, [r for r in cands if r[3]]
