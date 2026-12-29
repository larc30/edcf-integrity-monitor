"""기사 관련성 판정 + 리스크 등급 분류

- ANTHROPIC_API_KEY 가 있으면 Claude로 판정 (동명 업체 오탐 제거, 요약, 등급)
- 없거나 실패하면 키워드 규칙 기반으로 판정
"""
import json
import logging
import re
from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel

from . import config, reviewtest, usage

log = logging.getLogger(__name__)

CLAUDE_ERROR: str | None = None  # 이번 스캔 중 Claude 호출이 실패한 이유 (대시보드 표시용)

LEVEL_ORDER = {"red": 3, "orange": 2, "yellow": 1, "none": 0, None: 0, "": 0}

Category = Literal[
    "부정당업자 제재", "MDB 제재", "영업정지·등록말소", "입찰담합", "뇌물·부패", "사기·허위서류", "횡령·배임",
    "수사·기소", "과징금·행정처분", "부도·회생·재무악화", "중대재해·부실시공", "소송·분쟁", "기타", "무관",
]


class ArticleJudgement(BaseModel):
    idx: int
    is_about_company: bool
    risk_level: Literal["red", "orange", "yellow", "none"]
    category: Category
    summary_ko: str
    rationale: str
    event_date: str
    same_event_as: str
    valid_until: str = ""


class BatchJudgement(BaseModel):
    results: list[ArticleJudgement]


SYSTEM_PROMPT = """당신은 한국수출입은행 EDCF(대외경제협력기금) 사업의 조달 청렴성 모니터링 분석가입니다.
EDCF 사업에 참여 중인 업체(컨설턴트, 본구매 계약자, 입찰참가자, 우선협상대상자)에 대한 뉴스를 검토하여,
계약 이행·입찰 자격에 영향을 줄 수 있는 리스크 신호를 선별합니다.

각 기사에 대해 판단하세요.
1. is_about_company: 기사가 '이 업체'(동명의 다른 회사·인물·일반명사 아님)에 관한 내용인지.
   업종, 대표자, 보조 키워드, 기사 맥락으로 판단하고, 확신이 없으면 false.
   처분·수사의 대상이 이 업체가 아니라 모회사·자회사·계열사(다른 법인)이면, 이 업체 기준으로는
   risk_level 을 yellow(참고) 이하로 하세요. 제재는 법인(사업자번호) 단위입니다.
   (예: 'A건설 자회사 B엔지니어링 영업정지' → B엔지니어링은 red, A건설은 yellow)
2. risk_level (담당자 기준: red 는 실제로 지금 제재를 받고 있는 경우만):
   - red(경고): 지금 유효한 제재 처분 — 입찰참가자격 제한(부정당업자 제재) 기간 중, MDB 제재(debarment) 중,
          영업정지·등록말소 처분 중. 처분이 확정·집행 중인 사실이 기사에 있을 때만 (예고·청문·소송 중이면 red 아님,
          법원 집행정지·효력정지 결정으로 처분이 멈춘 상태면 red 아님 → orange).
          처분이 확정(처분 통보·공시)됐으면 시작일이 아직 오지 않았어도 red. 업체가 '가처분·소송으로 대응할 계획'이라고만
          밝힌 단계도 red (법원이 실제로 집행정지를 결정한 뒤에만 orange)
          기간이 있는 처분(영업정지·입찰참가자격 제한 등)은 기사에 처분 기간(종료일)이 명확히 적혀 있고 오늘이 그 종료일 이전일 때만 red.
          기간이 기사에 없으면 orange, 기간이 이미 끝났으면 orange (끝난 지 1년이 넘었으면 yellow). 등록말소처럼 기간이 없는 처분은 red
   - orange(주의): 제재로 이어질 수 있는 진행 중 사안 — 최근 1년 내 입찰담합·뇌물·사기·횡령 등의
             수사·압수수색·기소·유죄판결, 공정위 제재·과징금, 제재 처분 예고·청문, 부도·회생절차·법정관리
             (수사·처분 전 단계의 '논란·의혹', 배임 논란, 계열사 지원·대위변제, 소송 제기·피소, 실적 악화는 orange 아님 → yellow)
             (공정위 처분이라도 입찰·계약·청렴과 무관한 지배구조·공시 규제 위반 — 지주회사 행위제한, 기업결합 신고, 공시 누락 등 —
              에 대한 시정명령·경고·과태료는 orange 아님 → yellow. 입찰 자격이나 계약 이행에 영향이 없기 때문)
   - yellow(참고): 참고할 이력 — 1년 이상 지난 과거 제재·처분, 의혹 제기·고발 단계, 소송·분쟁,
             중대재해·부실시공, 재무악화 등 간접 리스크
   - none: 무관하거나, 수주·실적·MOU 등 중립/긍정 기사.
           증시 시황·특징주·종목 나열 기사, 사설·칼럼·기고, 과거 사건을 되짚는 기획·연재 기사도 none
           (그 기사가 새로운 처분·수사 사실을 직접 전하는 경우만 위 등급으로)
3. category: 기사의 '핵심 처분·사건'을 기준으로 하나. 기사에 명시된 사실만 보고 고르세요.
   - 영업정지·등록말소: 영업정지·등록말소 처분(사고·부실이 원인이어도 처분이 핵심이면 여기)
   - 부정당업자 제재: 입찰참가자격 제한 / MDB 제재: 국제기구 제재(debarment)
   - 과징금·행정처분: 과징금·벌점·시정명령 등 영업정지가 아닌 행정처분
   - 사기·허위서류: 허위 서류 제출·사기 혐의가 기사에 '명시'된 경우만
   - 중대재해·부실시공: 처분 전 단계의 사고·부실시공
   - 맞는 유형이 없으면 '기타' (억지로 비슷한 유형을 고르지 마세요)
4. summary_ko: 담당자가 바로 읽을 수 있는 한국어 1~2문장 요약 (누가, 무엇을, 언제, 어떤 처분).
5. rationale: 등급 판단 근거 한 문장.
6. event_date: 사건 발생/처분 일자를 알 수 있으면 YYYY-MM-DD 또는 YYYY, 모르면 빈 문자열.
7. same_event_as: 이 기사가 [이미 수집된 이 업체 이슈]의 하나(E번호) 또는 이번 기사 목록의 다른 기사(idx 숫자)와
   '같은 사건'(같은 처분·수사·사고·소송 건을 다른 매체가 보도했거나 그 후속 보도)이면 그 번호(예: "E3" 또는 "5"),
   아니면 빈 문자열. 업체만 같고 다른 사건이면 빈 문자열. 확실할 때만 적으세요.
8. valid_until: red 로 판정한 처분의 종료일(기간의 마지막 날)이 기사에 적혀 있으면 YYYY-MM-DD, 없거나 red 가 아니면 빈 문자열.

주의: 뉴스는 '제재 확정'이 아니라 '검토 필요 신호'입니다. 기사에 없는 사실을 추정하지 마세요."""


_KW_CATEGORY = [
    ("부정당", "부정당업자 제재"), ("입찰참가", "부정당업자 제재"), ("입찰 참가", "부정당업자 제재"), ("debar", "MDB 제재"),
    ("영업정지", "영업정지·등록말소"), ("등록말소", "영업정지·등록말소"),  # 허위·과징금보다 먼저 (처분이 핵심)
    ("담합", "입찰담합"), ("collusion", "입찰담합"), ("bid rigging", "입찰담합"),
    ("뇌물", "뇌물·부패"), ("brib", "뇌물·부패"), ("corruption", "뇌물·부패"), ("korupsi", "뇌물·부패"), ("suap", "뇌물·부패"),
    ("횡령", "횡령·배임"), ("배임", "횡령·배임"), ("허위", "사기·허위서류"), ("fraud", "사기·허위서류"),
    ("과징금", "과징금·행정처분"), ("공정위", "과징금·행정처분"),
    ("압수수색", "수사·기소"), ("기소", "수사·기소"), ("구속", "수사·기소"), ("tersangka", "수사·기소"),
    ("회생", "부도·회생·재무악화"), ("법정관리", "부도·회생·재무악화"), ("부도", "부도·회생·재무악화"),
    ("중대재해", "중대재해·부실시공"), ("부실시공", "중대재해·부실시공"), ("소송", "소송·분쟁"),
]


# 키워드가 다른 단어의 일부로 들어간 경우 (예: '정부도' 안의 '부도', '재해석' 안의 '재해')
_FALSE_COMPOUNDS = re.compile("정부도|부도덕|부도체|부도심|재해석|구속력|불기소|무혐의|위반하지 않|제재를 피|제재 대상이 아니")


# AI를 쓸 수 없을 때만 쓰는 예비 등급 기준 (화면에는 안 보임). 설정의 '추가 키워드'는 여기 없으면 주의로 봄
RULE_KEYWORDS = [
    ("부정당", "red"), ("입찰참가자격", "red"), ("참가자격제한", "red"), ("입찰참가제한", "red"), ("입찰제한", "red"),
    ("입찰 참가 제한", "red"), ("영업정지", "orange"), ("debar", "red"),
    ("회생절차", "orange"), ("기업회생", "orange"), ("법정관리", "orange"), ("부도", "orange"), ("워크아웃", "orange"), ("면허취소", "orange"), ("담합", "orange"), ("과징금", "orange"),
    ("압수수색", "orange"), ("기소", "orange"), ("구속", "orange"), ("뇌물", "orange"), ("횡령", "orange"),
    ("배임", "orange"), ("허위", "orange"), ("공정위", "orange"), ("제재", "orange"), ("등록말소", "orange"),
    ("sanction", "orange"), ("bribery", "orange"), ("corruption", "orange"), ("fraud", "orange"), ("collusion", "orange"),
    ("bid rigging", "orange"), ("korupsi", "orange"), ("tersangka", "orange"), ("suap", "orange"),
    ("의혹", "yellow"), ("고발", "yellow"), ("벌점", "yellow"), ("시정명령", "yellow"), ("중대재해", "yellow"),
    ("부실시공", "yellow"), ("소송", "yellow"), ("재해", "yellow"), ("위반", "yellow"),
]


def build_keywords(docs: list[dict]) -> list[dict]:
    """설정의 추가 키워드(docs) + 예비 등급 기준을 합친 목록. user=True 는 매일 검색어로 쓰는 추가 키워드."""
    rule = {w: lv for w, lv in RULE_KEYWORDS}
    out, seen = [], set()
    for d in docs or []:
        w = (d.get("word") or "").strip()
        if not w or w in seen:
            continue
        seen.add(w)
        lang = d.get("lang") or ("ko" if any("\uac00" <= ch <= "\ud7a3" for ch in w) else "en")
        out.append({"word": w, "level": rule.get(w, "yellow"), "lang": lang, "user": True})
    out += [{"word": w, "level": lv, "lang": "ko" if any("\uac00" <= ch <= "\ud7a3" for ch in w) else "en", "user": False}
            for w, lv in RULE_KEYWORDS if w not in seen]
    return out


def kw_hits(text: str, keywords: list[dict]) -> list[dict]:
    t = _FALSE_COMPOUNDS.sub(" ", text.lower())
    return [k for k in keywords if k["word"].lower() in t]


def _rule_based(company: dict, articles: list[dict], keywords: list[dict]) -> list[dict]:
    out = []
    for i, a in enumerate(articles):
        text = f"{a['title']} {a.get('snippet','')}"
        hits = kw_hits(text, keywords)
        if not hits:
            out.append({"idx": i, "relevant": 0, "level": "none"})
            continue
        level = max((k["level"] for k in hits), key=lambda l: LEVEL_ORDER[l])
        why = "키워드 매칭: " + ", ".join(k["word"] for k in hits)
        pub = a.get("published_at") or ""
        if pub and pub < (date.today() - timedelta(days=365)).isoformat() and level != "yellow":
            level = "orange" if level == "red" else "yellow"  # 1년 지난 기사는 한 단계 낮춤
            why += f" / {pub[:4]}년 기사 → 과거 이력으로 하향"
        cat = next((c for w, c in _KW_CATEGORY if any(w in k["word"].lower() for k in hits)), "기타")
        out.append(
            {
                "idx": i,
                "relevant": 1,
                "level": level,
                "category": cat,
                "summary": a["title"],
                "rationale": why,
                "analyzer": "rule",
            }
        )
    return out


def _claude(company: dict, engagements: list[dict], articles: list[dict], keywords: list[dict], feedback: dict | None = None) -> list[dict]:
    import anthropic

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    profile = {
        "업체명": company["name"],
        "영문명": company.get("name_en") or "",
        "별칭": company.get("aliases") or "",
        "보조키워드(업종·대표자 등)": company.get("context_keywords") or "",
        "대표자": company.get("ceo") or "",
        "국가": company.get("country") or "",
    }
    payload = [
        {
            "idx": i,
            "title": a["title"],
            "snippet": (a.get("snippet") or "")[:500],
            "published_at": a.get("published_at"),
            "source": a.get("source_name"),
        }
        for i, a in enumerate(articles)
    ]
    recent = (feedback or {}).get("recent") or []
    recent_txt = ("[이미 수집된 이 업체 이슈 · 같은 사건이면 same_event_as 에 E번호]\n" + "\n".join(
        f"- E{n + 1}: {r.get('date') or ''} {(r.get('title') or '')[:120]}" + (f" · {r['summary'][:80]}" if r.get("summary") else "")
        + {"reviewed": " [담당자 확인 완료]", "dismissed": " [담당자가 관련 없음]"}.get(r.get("status") or "", "")
        for n, r in enumerate(recent)) + "\n\n") if recent else ""
    user_head = (
        f"오늘 날짜: {date.today().isoformat()}\n\n"
        f"[업체 프로필]\n{json.dumps(profile, ensure_ascii=False, indent=1)}\n\n"
        f"[담당자 관심 키워드]\n{', '.join(k['word'] for k in keywords)}\n\n"
        + _shared_text(company["name"]) + _feedback_text(feedback) + recent_txt
    )
    user = user_head + f"[기사 목록]\n{json.dumps(payload, ensure_ascii=False, indent=1)}\n\n" + "모든 기사(idx)에 대해 판정 결과를 반환하세요."
    resp = client.messages.parse(
        model=config.CLAUDE_MODEL,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        output_config={"effort": config.CLAUDE_EFFORT},
        messages=[{"role": "user", "content": user}],
        output_format=BatchJudgement,
    )
    usage.track(resp, config.CLAUDE_MODEL)
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        raise RuntimeError(f"Claude 응답 없음 (stop_reason={resp.stop_reason})")
    results = {j.idx: j for j in resp.parsed_output.results}
    reviewed = _review(client, user_head, payload, results, company["name"])
    out = []
    for j in (reviewed.get(i, x) for i, x in results.items()):
        if not (0 <= j.idx < len(articles)):
            continue
        relevant = j.is_about_company and j.risk_level != "none"
        # 같은 사건: 이미 수집된 이슈(E번호) → 그 기록 id, 이번 목록의 다른 기사(숫자) → "idx:N"
        same, same_as = (j.same_event_as or "").strip().upper(), None
        m = re.fullmatch(r"E(\d+)", same)
        if m and 1 <= int(m.group(1)) <= len(recent):
            same_as = recent[int(m.group(1)) - 1]["id"]
        elif same.isdigit() and int(same) != j.idx and 0 <= int(same) < len(articles):
            same_as = f"idx:{int(same)}"
        out.append(
            {
                "idx": j.idx,
                "relevant": 1 if relevant else 0,
                "level": j.risk_level if j.is_about_company else "none",
                "category": j.category,
                "summary": j.summary_ko,
                "rationale": j.rationale + (f" (사건일: {j.event_date})" if j.event_date else ""),
                "analyzer": "claude+review" if j.idx in reviewed else "claude",
                "same_as": same_as,
                "valid_until": (j.valid_until or "")[:10] if j.risk_level == "red" and j.is_about_company else "",
            }
        )
    return out


REVIEW_NOTE = """

[2차 검토] 아래 기사들은 1차 판정에서 경고(red) 또는 주의(orange)로 분류된 것입니다. 담당자에게 알림이 가므로 더 엄격하게 다시 판정하세요.
- 기사에 적힌 사실만으로 위 기준을 다시 적용하고, 기준에 못 미치면 yellow 또는 none 으로 낮추세요.
- '논란·의혹', 배임 논란, 계열사 지원·대위변제, 소송 제기, 실적 악화, 다른 법인(모회사·자회사·계열사)의 처분은 이 업체 기준 orange 이상이 아닙니다.
- 공정위 처분이라도 지배구조·공시 규제 위반(지주회사 행위제한, 기업결합 신고, 공시 누락 등)에 대한 시정명령·경고·과태료는 orange 이상이 아닙니다 (입찰·계약·청렴과 무관). 담합·하도급·부당지원 과징금은 그대로 orange.
- 기간이 있는 처분(영업정지·입찰참가자격 제한 등)은 기사에 종료일이 명확하고 오늘이 그 이전일 때만 red 이고 valid_until 에 그 날짜를 적으세요. 기간이 없거나 이미 끝났으면 orange 이하.
- category 는 기사의 핵심 사건 하나로 정확히 고르세요 (예: 입찰 담합 적발은 '입찰담합', 사고 자체는 '중대재해·부실시공').
- same_event_as 는 [이미 수집된 이 업체 이슈]의 E번호만 쓰세요 (이번 목록 번호는 쓰지 마세요)."""


# 비교용(reviewtest) 1차 모델에게만 덧붙임 (2026-12-29: 이미 모은 사건의 후속 기사를 '중복'이라며 none 으로 낮췄음)
REVIEW_TEST_NOTE = """
- 이미 수집된 사건의 후속·중복 기사라는 이유로 등급을 낮추지 마세요. 그 사건 자체의 등급을 그대로 주고, 같은 사건이라는 것은 same_event_as 의 E번호로만 표시하세요."""


def _review_call(client, model: str, user_head: str, pick: list[dict], note: str = "") -> dict:
    """2차 판정 한 번 → {idx: 판정}. 응답이 없으면 {}"""
    resp = client.messages.parse(
        model=model,
        max_tokens=8000,
        system=SYSTEM_PROMPT + REVIEW_NOTE + note,
        messages=[{"role": "user", "content": user_head + f"[기사 목록]\n{json.dumps(pick, ensure_ascii=False, indent=1)}\n\n모든 기사(idx)에 대해 판정 결과를 반환하세요."}],
        output_format=BatchJudgement,
    )
    usage.track(resp, model)
    if resp.stop_reason == "refusal" or resp.parsed_output is None:
        return {}
    want = {p["idx"] for p in pick}
    return {j.idx: j for j in resp.parsed_output.results if j.idx in want}


def _review(client, user_head: str, payload: list[dict], first: dict, who: str = "") -> dict:
    """1차에서 경고·주의(red·orange, 이 업체 관련)로 본 기사만 REVIEW_MODEL 로 다시 판정 → {idx: 판정}. 실패하면 {} (1차 결과 유지)"""
    model = config.REVIEW_MODEL
    if not model or model == config.CLAUDE_MODEL:
        return {}
    pick = [p for p in payload if (j := first.get(p["idx"])) and j.is_about_company and j.risk_level in ("red", "orange")]
    if not pick:
        return {}
    try:
        out = _review_call(client, model, user_head, pick)
        for j in out.values():
            if not (j.same_event_as or "").strip().upper().startswith("E"):  # 같은 목록 안 번호는 1차 결과 유지
                j.same_event_as = first[j.idx].same_event_as
    except Exception as e:
        log.warning("2차 검토 실패 → 1차 판정 유지: %s", type(e).__name__)
        return {}
    # 일주일 비교 (reviewtest): 같은 기사를 1차 모델에게도 물어 기록만 함
    lv = lambda j: j.risk_level if j.is_about_company else "none"
    reviewtest.compare("company", lambda: {i: (lv(j), j.rationale) for i, j in _review_call(client.with_options(timeout=60, max_retries=1), config.CLAUDE_MODEL, user_head, pick, REVIEW_TEST_NOTE).items()},
                       [{"idx": p["idx"], "who": who, "title": p["title"], "first": lv(first[p["idx"]]), "sonnet": lv(out[p["idx"]]), "why": out[p["idx"]].rationale} for p in pick if p["idx"] in out])
    return out


# ---------- 수원국 이벤트 뉴스 판정 ----------
EVENT_AI_V = 6  # 판정 지침을 고치면 올림: 예전 지침으로 판정한 뉴스 이벤트를 한 번 다시 판정 (geo.update)
EVENT_TYPES = ("quake", "war", "terror", "unrest", "crime", "flood", "storm", "fire", "volcano", "politics", "disease")


class EventJudgement(BaseModel):
    idx: int
    affects_project: bool
    type: Literal["quake", "war", "terror", "unrest", "crime", "flood", "storm", "fire", "volcano", "politics", "disease", "none"]
    summary_ko: str
    same_as: str = ""  # 같은 사건을 다룬 것: 이미 있는 이벤트면 "K번호", 이번 목록의 다른 기사면 "N번호", 없으면 빈칸
    place: str = ""  # 사건이 일어난 도시·지역 이름(영어 표기). 제목·요약문에 지명이 없으면 빈칸


class EventKeep(BaseModel):
    idx: int
    keep: bool


class EventKeepBatch(BaseModel):
    results: list[EventKeep]


class EventBatch(BaseModel):
    results: list[EventJudgement]


EVENT_PROMPT = """당신은 한국수출입은행 EDCF(대외경제협력기금) 사업의 수원국 리스크 분석가입니다.
수원국 뉴스 제목을 보고, 그 나라에서 진행 중인 EDCF 사업(건설·시스템 구축·기자재 공급, 한국 업체·출장자 참여)의
공정·안전·출장·계약 이행에 '실제로 영향을 줄 수 있는 사건'인지 판정합니다.

각 기사에 대해:
1. affects_project: 아래에 해당하면 true, 아니면 false. 확신이 없으면 false.
   - true: 그 나라에서 지금 일어났거나 진행 중인 지진·홍수·태풍·산불·화산·감염병 유행, 테러·무력 충돌·쿠데타·계엄,
     대규모 시위·폭동, 정권 교체·선거(선거 일정·결과·불복)·탄핵·의회 해산처럼 사업 추진에 영향을 줄 정치 변화,
     무장 조직(갱단·마약 카르텔·무장 괴한)의 총격전·습격·납치·탈옥처럼 그 지역의 치안이 흔들리는 사건
   - false: 그 나라 이야기가 아닌 것(한국·제3국 사건에 나라 이름만 언급), 과거 사건의 회고·기념, 훈련·대비·예보 수준,
     영화·스포츠·비유적 표현('수주 전쟁' 등), 개인 범죄(살인·절도·사기·개인 간 다툼)·단순 사고,
     경찰·당국의 단속·수색·체포 소식('도박장 급습', '마약 조직 검거'), 지원·기부·협력 소식,
     사설·칼럼·기고·연재·기획·해설·전망처럼 정세를 풀어 쓴 글(제목에 구체적인 사건이 없고 흐름·배경을 말하는 것,
     예: 'OO으로 확산되는 테러와의 전쟁', 'OO 정국 어디로 가나'), 증시·환율·원자재 시황, 책·영화·다큐 소개, 인터뷰.
     제목만으로 '최근에 실제로 일어난 사건'(무엇이 일어났는지)이 드러나지 않으면 false
2. type: quake(지진) war(분쟁·전쟁·쿠데타) terror(테러·폭발) unrest(시위·소요·계엄) crime(무장 조직의 총격·습격·납치 등 치안)
   flood(홍수·산사태) storm(태풍) fire(산불) volcano(화산) politics(선거·정권 교체 등 정치 변화) disease(감염병).
   affects_project 가 false 면 none.
   terror 와 crime: 정치·이념·종교 목적의 공격이나 불특정 다수를 노린 폭탄·자폭은 terror,
   갱단·마약 조직·무장 강도가 이권·구출·보복을 위해 벌인 총격·습격·납치는 crime 입니다.
   종류는 '지금 벌어지는 일'로 고릅니다(배경·원인이 아님). 예: 홍수 대응에 항의하는 시위 → unrest(홍수가 아님),
   지진 뒤 약탈·폭동 → unrest, 선거 결과에 불복한 유혈 충돌 → unrest, 감염병 방역에 반발한 시위 → unrest.
   재난 자체(침수·피해·대피)가 기사의 중심일 때만 그 재난 종류로 고릅니다.
3. summary_ko: 무슨 일이 어디서 일어났는지 한국어 한 문장 (40자 안팎). 제목에 없는 사실은 쓰지 마세요.
4. same_as: 같은 나라의 '같은 사건'(같은 지진·같은 홍수·같은 시위·같은 테러)을 다룬 기사가 이미 있으면 그것을 가리킵니다.
   [이미 있는 이벤트] 목록의 것이면 "K번호"(예: "K3"), 이번 [기사 목록]의 앞선 기사면 "N번호"(예: "N0"), 없으면 빈칸.
   제목 표현·수치(사망자 수·피해액)가 달라도 같은 사건이면 같은 것으로 봅니다. 나라가 다르거나, 같은 종류라도 별개의 사건
   (다른 지역의 다른 홍수, 날짜가 떨어진 다른 시위)이면 빈칸. affects_project 가 false 면 빈칸.

5. place: 사건이 일어난 도시나 주(州)·지역의 이름을 영어 표기로 적습니다(예: "Bogor", "Mandalay", "Cebu"). 여러 곳이면 가장 중심이 되는 한 곳.
   제목에 없으면 snippet(검색 결과의 요약문 = 본문 앞부분, 없을 수도 있음)에서 찾습니다. snippet 은 place 를 찾는 데만 쓰고,
   1~4번은 제목을 기준으로 판정합니다.
   '사건이 일어난 곳'으로 적힌 지명만 적습니다. 기사를 쓴 곳('자카르타=연합뉴스')이나 발표한 기관·사람의 소속
   ('자카르타 수색구조사무소장', '마닐라 주재 대사관')에 든 지명은 사건 장소가 아닙니다.
   제목과 snippet 어디에도 지명이 없거나 나라 이름만 있으면 빈칸. 짐작해서 채우지 마세요.

[담당자가 판단한 사례]가 함께 오면 그 판단을 따릅니다: '관련 없음' 사례와 같은 유형(같은 이유)은 false,
'관련 있음' 사례와 같은 유형은 true 쪽으로 봅니다."""

EVENT_REVIEW_PROMPT = """당신은 한국수출입은행 EDCF 사업의 수원국 리스크 점검자입니다. 1차 판정이 '사업에 영향을 줄 수 있는 사건'으로
통과시킨 수원국 뉴스 제목을 한 번 더 엄격하게 봅니다. 담당자 화면에 올릴 만한 것만 keep=true 로 남깁니다.

keep=false (걸러 냄):
- 그 나라에서 일어난 일이 아님(한국·제3국 사건에 나라 이름만 나옴, 그 나라 사람·기업이 다른 나라에서 겪은 일)
- 과거 사건의 회고·기념·몇 주년, 이미 끝난 일의 후속 통계, 훈련·대비·예보·가능성 수준
- 칼럼·사설·기고·해설·전망·인터뷰·르포·기획처럼 사건이 아니라 정세를 풀어 쓴 글, 증시·환율·원자재 시황, 책·영화 소개
- 지원·기부·구호·협력·방문·회담 소식, 개인 범죄·단순 사고, 스포츠·연예, 비유적 표현
- 제목만으로 '무슨 일이 일어났는지'가 드러나지 않는 것
- 경찰·당국의 단속·수색·체포 소식
keep=true: 그 나라에서 최근 실제로 일어났거나 진행 중인 재난·감염병 유행·무력 충돌·테러·대규모 시위·정변·선거 같은 사건,
무장 조직(갱단·마약 카르텔·무장 괴한)의 총격전·습격·납치처럼 치안이 흔들리는 사건.
확신이 없으면 keep=false. [담당자가 판단한 사례]가 함께 오면 그 판단을 따릅니다."""


def _event_examples(examples: dict | None) -> str:
    """담당자의 ✓ 관련 있음 / ✕ 관련 없음 사례 (수원국 화면의 버튼)"""
    no, ok = (examples or {}).get("no") or [], (examples or {}).get("ok") or []
    if not no and not ok:
        return ""
    lines = ["[담당자가 판단한 사례]"]
    lines += [f"- 관련 없음 ({x.get('reason') or '이유 없음'}): [{x.get('country') or ''}] {x.get('title') or ''}" for x in no[:30]]
    lines += [f"- 관련 있음: [{x.get('country') or ''}] {x.get('title') or ''}" for x in ok[:20]]
    return "\n".join(lines) + "\n\n"


def _review_events_call(client, model: str, items: list[dict], idxs: list[int], ex: str, drop: set[int]) -> set[int]:
    """2차 판정 → 걸러 낼 idx 를 drop 에 더함 (중간에 실패해도 그때까지의 결과는 남음)"""
    for start in range(0, len(idxs), 40):
        part = idxs[start : start + 40]
        payload = [{"idx": n, "country": items[i].get("country"), "date": items[i].get("date"), "title": items[i].get("title")} for n, i in enumerate(part)]
        resp = client.messages.parse(
            model=model,
            max_tokens=4000,
            system=EVENT_REVIEW_PROMPT,
            output_config={"effort": config.CLAUDE_EFFORT},
            messages=[{"role": "user", "content": f"오늘 날짜: {date.today().isoformat()}\n\n{ex}[기사 목록]\n{json.dumps(payload, ensure_ascii=False, indent=1)}\n\n모든 기사(idx)에 대해 keep 을 반환하세요."}],
            output_format=EventKeepBatch,
        )
        usage.track(resp, model)
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            raise RuntimeError(f"Claude 응답 없음 (stop_reason={resp.stop_reason})")
        for j in resp.parsed_output.results:
            if 0 <= j.idx < len(part) and not j.keep:
                drop.add(part[j.idx])
    return drop


def _review_events(client, items: list[dict], idxs: list[int], ex: str) -> set[int]:
    """2차 판정: 1차가 통과시킨 것만 REVIEW_MODEL 이 한 번 더 봄 → 걸러 낼 idx. 실패하면 빈 집합(1차 결과 유지)"""
    model, drop = config.REVIEW_MODEL, set()
    if not model or not idxs:
        return drop
    try:
        _review_events_call(client, model, items, idxs, ex, drop)
    except Exception as e:
        log.warning("수원국 이벤트 2차 판정 실패: %s", type(e).__name__)
        return drop

    def ask():  # 일주일 비교 (reviewtest): 기록만 함
        out = _review_events_call(client.with_options(timeout=60, max_retries=1), config.CLAUDE_MODEL, items, idxs, ex, set())
        return {i: ("drop" if i in out else "keep", "") for i in idxs}
    reviewtest.compare("geo", ask, [{"idx": i, "who": items[i].get("country") or "", "title": items[i].get("title"), "first": "keep", "sonnet": "drop" if i in drop else "keep"} for i in idxs])
    return drop


def judge_events(items: list[dict], known: list[dict] | None = None, examples: dict | None = None) -> dict[int, dict] | None:
    """items: [{title, country(나라 이름), date, desc(검색 결과 요약문, 없어도 됨)}] → {idx: {affects, type, note, same, place}}. 키가 없거나 실패하면 None (단어 분류 결과를 그대로 씀)
    known: 이미 화면에 있는 최근 이벤트 [{title, country, date}] (같은 사건 묶기용) → same = ("K", known 번호) | ("N", items 번호) | None
    examples: {"no": [{title, country, reason}], "ok": [{title, country}]} 담당자 판단 사례"""
    if not items or not config.ANTHROPIC_API_KEY:
        return None
    import anthropic

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    out: dict[int, dict] = {}
    ex = _event_examples(examples)
    known = (known or [])[:60]
    known_txt = ("[이미 있는 이벤트]\n" + json.dumps([{"k": f"K{i}", "country": k.get("country"), "date": k.get("date"), "title": k.get("title")} for i, k in enumerate(known)], ensure_ascii=False, indent=1) + "\n\n") if known else ""
    try:
        for start in range(0, len(items), 30):
            chunk = items[start : start + 30]
            payload = [{"idx": i, "country": it.get("country"), "date": it.get("date"), "title": it.get("title"), **({"snippet": it["desc"][:220]} if it.get("desc") else {})} for i, it in enumerate(chunk)]
            resp = client.messages.parse(
                model=config.CLAUDE_MODEL,
                max_tokens=8000,
                system=EVENT_PROMPT,
                output_config={"effort": config.CLAUDE_EFFORT},
                messages=[{"role": "user", "content": f"오늘 날짜: {date.today().isoformat()}\n\n{ex}{known_txt}[기사 목록]\n{json.dumps(payload, ensure_ascii=False, indent=1)}\n\n모든 기사(idx)에 대해 판정 결과를 반환하세요."}],
                output_format=EventBatch,
            )
            usage.track(resp, config.CLAUDE_MODEL)
            if resp.stop_reason == "refusal" or resp.parsed_output is None:
                raise RuntimeError(f"Claude 응답 없음 (stop_reason={resp.stop_reason})")
            for j in resp.parsed_output.results:
                if 0 <= j.idx < len(chunk):
                    ref, same = str(j.same_as or "").strip().upper(), None
                    if ref[:1] in ("K", "N") and ref[1:].isdigit():
                        n = int(ref[1:])
                        if ref[0] == "K" and n < len(known):
                            same = ("K", n)
                        elif ref[0] == "N" and n < len(chunk) and n != j.idx:
                            same = ("N", start + n)
                    out[start + j.idx] = {"affects": bool(j.affects_project) and j.type != "none", "type": j.type, "note": (j.summary_ko or "")[:120], "same": same, "place": (j.place or "").strip()[:60]}
    except Exception as e:
        log.warning("수원국 이벤트 AI 판정 실패: %s", type(e).__name__)
        if not out:
            return None
    for i in _review_events(client, items, [i for i, v in out.items() if v["affects"]], ex):
        out[i].update(affects=False, reviewed_out=True)
    return out


class KoTitle(BaseModel):
    idx: int
    ko: str


class KoTitleBatch(BaseModel):
    results: list[KoTitle]


KO_TITLE_PROMPT = """WHO 감염병 발생 소식(Disease Outbreak News)의 영어 제목을 한국어 한 줄로 옮깁니다.
- '나라 + 병명 + 발생' 꼴로 30자 안팎. 예: "Ebola disease caused by Bundibugyo virus, Democratic Republic of the Congo & Uganda"
  → "콩고민주공화국·우간다 분디부교 에볼라 발생", "Cholera - Kenya" → "케냐 콜레라 발생"
- 병명·나라 이름은 한국에서 흔히 쓰는 표기로. 제목에 없는 사실(환자 수·날짜 등)은 쓰지 마세요."""


def ko_titles(titles: list[str]) -> dict[int, str] | None:
    """영어 제목 → {idx: 한국어 한 줄}. 키가 없거나 실패하면 None (영어 제목 그대로 둠)"""
    if not titles or not config.ANTHROPIC_API_KEY:
        return None
    import anthropic

    try:
        resp = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY).messages.parse(
            model=config.CLAUDE_MODEL,
            max_tokens=4000,
            system=KO_TITLE_PROMPT,
            output_config={"effort": config.CLAUDE_EFFORT},
            messages=[{"role": "user", "content": json.dumps([{"idx": i, "title": t} for i, t in enumerate(titles)], ensure_ascii=False, indent=1) + "\n\n모든 제목(idx)을 옮겨 주세요."}],
            output_format=KoTitleBatch,
        )
        usage.track(resp, config.CLAUDE_MODEL)
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            return None
        return {j.idx: j.ko.strip()[:80] for j in resp.parsed_output.results if 0 <= j.idx < len(titles) and j.ko.strip()}
    except Exception as e:
        log.warning("WHO 제목 한국어 옮기기 실패: %s", type(e).__name__)
        return None


ALERT_WHY_PROMPT = """외교부 '여행경보 조정' 공지에서, 지정한 나라의 여행경보·특별여행주의보가 왜 그렇게 조정(상향·하향·해제·연장·유지)됐는지를 한국어 한 줄로 적습니다.
- 그 나라에 대한 내용만. 글에 적힌 사유만 쓰고 지어내지 않습니다.
- '무엇 때문에 어떻게 됨' 꼴, 45자 안, 명사로 끝냄. 예: "대홍수 피해 우려가 줄어 특별여행주의보 해제", "시위·도로 봉쇄로 치안 악화, 라파스주 3단계 상향"
- 그 나라의 사유가 글에 없으면(정기조정 목록에 이름만 있음 등) 조정 내용만 적고, 그것도 없으면 빈 글."""


class AlertWhy(BaseModel):
    idx: int
    why: str


class AlertWhyBatch(BaseModel):
    results: list[AlertWhy]


def alert_whys(items: list[dict]) -> dict[int, str] | None:
    """[{country, title, text}] → {idx: 조정 사유 한 줄}. 키가 없거나 실패하면 None"""
    if not items or not config.ANTHROPIC_API_KEY:
        return None
    import anthropic

    try:
        resp = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY).messages.parse(
            model=config.CLAUDE_MODEL,
            max_tokens=4000,
            system=ALERT_WHY_PROMPT,
            output_config={"effort": config.CLAUDE_EFFORT},
            messages=[{"role": "user", "content": json.dumps([{"idx": i, **it} for i, it in enumerate(items)], ensure_ascii=False, indent=1) + "\n\n모든 항목(idx)에 답해 주세요."}],
            output_format=AlertWhyBatch,
        )
        usage.track(resp, config.CLAUDE_MODEL)
        if resp.stop_reason == "refusal" or resp.parsed_output is None:
            return None
        return {j.idx: " ".join(j.why.split())[:70] for j in resp.parsed_output.results if 0 <= j.idx < len(items)}
    except Exception as e:
        log.warning("여행경보 조정 사유 요약 실패: %s", type(e).__name__)
        return None


# 스캔 한 번 동안 모든 업체 판정에 함께 주는 것 (scanner.run_scan 이 채움)
# guide: 팀 판정 지침(설정에서 쓴 것 + 담당자 판단을 AI가 요약한 것), dismissed/confirmed: 다른 업체에서 담당자가 누른 사례
SHARED: dict = {}


def _shared_text(company_name: str) -> str:
    parts = []
    guide = (SHARED.get("guide") or "").strip()
    if guide:
        parts.append("[팀 판정 지침: 담당자들이 지금까지 내린 판단에서 정리한 기준입니다. 기사에 해당하면 이 기준을 따르세요]\n" + guide)
    dis = [x for x in SHARED.get("dismissed") or [] if not x.startswith(company_name + ":")][:12]
    if dis:
        parts.append("[다른 업체에서 담당자가 '관련 없음'으로 표시한 사례 (업체: 제목) · 같은 유형이면 관련 없음]\n" + "\n".join(f"- {t}" for t in dis))
    conf = [x for x in SHARED.get("confirmed") or [] if company_name + ":" not in x][:12]
    if conf:
        parts.append("[다른 업체에서 담당자가 '확인 완료'(판정이 맞음)로 표시한 사례 (등급 · 업체: 제목)]\n" + "\n".join(f"- {t}" for t in conf))
    return "\n\n".join(parts) + "\n\n" if parts else ""


def summarize_guide(dismissed: list[str], confirmed: list[str], current: str) -> str:
    """담당자 판단 사례를 '판정 지침' 몇 줄로 요약 (주 1회). 실패하면 예외."""
    import anthropic

    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    user = (
        "EDCF 사업 참여 업체의 뉴스 리스크 판정에서, 담당자가 직접 내린 판단 사례입니다.\n\n"
        "[담당자가 '관련 없음'으로 표시 (업체: 제목 (메모))]\n" + "\n".join(f"- {t}" for t in dismissed) + "\n\n"
        "[담당자가 '확인 완료'(판정이 맞음)로 표시 (등급 · 업체: 제목)]\n" + "\n".join(f"- {t}" for t in confirmed) + "\n\n"
        "[지금 쓰고 있는 지침]\n" + (current or "(없음)") + "\n\n"
        "이 사례에서 되풀이되는 판단 기준을 뽑아, 다음 판정에 쓸 지침을 한국어로 고쳐 써 주세요.\n"
        "- 한 줄에 기준 하나, '- '로 시작, 최대 10줄, 한 줄 80자 이내\n"
        "- 사례 여러 건에서 보이는 유형만 (한 건뿐인 것은 넣지 않기). 사례에 근거가 없는 기준은 만들지 않기\n"
        "- 특정 업체 이름은 쓰지 말고 유형으로 (예: 동명이인, 계열사 처분, 과거 기사 재인용)\n"
        "- 지금 지침에서 여전히 맞는 줄은 유지하고, 사례와 어긋나는 줄은 고치기\n"
        "지침 줄만 출력하세요."
    )
    # 한도 8000: 이 모델은 답을 쓰기 전에 '생각'에도 토큰을 쓰는데(기본으로 켜져 있음), 예전 한도 1200 은 생각만 하다 끝나 글이 한 줄도 안 나왔음 (2026-11-27 로그 '요약이 비어 있음')
    resp = client.messages.create(model=config.CLAUDE_MODEL, max_tokens=8000, output_config={"effort": config.CLAUDE_EFFORT},
                                  messages=[{"role": "user", "content": user}])
    usage.track(resp, config.CLAUDE_MODEL)
    text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
    if not text:
        raise RuntimeError(f"Claude 응답에 글이 없음 (stop_reason={resp.stop_reason})")
    # 줄 머리가 '-' 가 아니어도(•, *, 1. 등) 지침 줄로 읽음: '-' 로 시작하는 줄만 받다가 한 줄도 못 건진 적이 있음 (2026-11-20 저장본이 빈 값)
    lines = [re.sub(r"^\s*(?:[-*•·▪◦]+|\d+[.)])\s*", "", ln).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if len(ln) >= 6 and not ln.endswith(":")][:10]
    return "\n".join("- " + ln[:118] for ln in lines)


def _feedback_text(feedback: dict | None) -> str:
    """담당자가 대시보드에서 '관련 없음' / '확인했음'으로 처리한 기사를 판정 예시로 제공 (사용할수록 정확해지도록)"""
    if not feedback:
        return ""
    parts = []
    if feedback.get("dismissed"):
        parts.append("[담당자가 '관련 없음'으로 표시한 기사 · 이와 같은 유형(동명이인·다른 회사·단순 언급·무관한 문맥)은 관련 없음으로 판정]\n"
                     + "\n".join(f"- {t}" for t in feedback["dismissed"]))
    if feedback.get("confirmed"):
        parts.append("[담당자가 '확인했음'(실제 이 업체의 리스크)으로 표시한 기사 · 이와 같은 유형은 관련 있음]\n"
                     + "\n".join(f"- {t}" for t in feedback["confirmed"]))
    return "\n\n".join(parts) + "\n\n"


def check() -> None:
    """스캔 시작 때 Claude 키·크레딧을 아주 짧은 호출로 한 번 확인 (새 기사가 없어도 상태가 정확히 표시되도록)"""
    global CLAUDE_ERROR
    if not config.ANTHROPIC_API_KEY:
        return
    try:
        import anthropic
        anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY).messages.create(
            model=config.CLAUDE_MODEL, max_tokens=16, output_config={"effort": "low"}, messages=[{"role": "user", "content": "ping"}])
    except Exception as e:
        log.warning("Claude 연결 확인 실패: %s %s", type(e).__name__, getattr(e, "status_code", "") or "")
        CLAUDE_ERROR = str(e)


def analyze(company: dict, engagements: list[dict], articles: list[dict], keywords: list[dict], feedback: dict | None = None) -> tuple[list[dict], str]:
    """returns (judgements, analyzer_used)"""
    if not articles:
        return [], "-"
    global CLAUDE_ERROR
    # 크레딧 부족·키 오류는 업체마다 다시 시도해도 같으므로 바로 규칙 판정
    if config.ANTHROPIC_API_KEY and not (CLAUDE_ERROR and any(w in CLAUDE_ERROR for w in ("credit", "authentication", "invalid x-api-key", "permission"))):
        try:
            results = []
            for start in range(0, len(articles), 25):  # 25건씩 나눠 판정
                chunk = articles[start : start + 25]
                for r in _claude(company, engagements, chunk, keywords, feedback):
                    r["idx"] += start
                    if str(r.get("same_as") or "").startswith("idx:"):
                        r["same_as"] = f"idx:{int(r['same_as'][4:]) + start}"
                    results.append(r)
            return results, "claude"
        except Exception as e:
            # 공개 로그: 오류 문구에는 기사 제목(업체 이름)이 섞일 수 있어 종류만. 내용은 실행 기록의 claude_error 에
            log.warning("Claude 분석 실패 → 규칙 기반으로 대체: %s %s", type(e).__name__, getattr(e, "status_code", "") or "")
            CLAUDE_ERROR = str(e)
    return _rule_based(company, articles, keywords), "rule"
