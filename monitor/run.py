"""실행 진입점 (GitHub Actions에서 호출)

python -m monitor.run daily                 # 스캔 → 리포트 메일 발송 (매일 자동)
python -m monitor.run queue                 # 대시보드에서 남긴 실행 요청 처리 (10분마다 자동)
python -m monitor.run scan [--companies 업체1,업체2]
python -m monitor.run preview               # 리포트 미리보기만 갱신
python -m monitor.run report-test --test-to me@example.com
python -m monitor.run report                # 수신자 전체 발송
python -m monitor.run dart                  # DART 기업목록 → data/corp_master.json
python -m monitor.run geo                   # 수원국 리스크(여행경보·지진·뉴스 이벤트)만 갱신 (daily·scan 에도 포함)
python -m monitor.run check                 # API 연결 확인 (대시보드 설정 > 고급 > [연결 확인])
"""
import argparse
import json
import logging
import os
import sys
import threading
import time

from . import report, scanner, store
from .sources import dart
from .textutil import err_text

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("monitor")
# 공개 로그: 요청 주소에 검색어(업체 이름)·사업자번호가 들어가므로 HTTP 요청 줄은 남기지 않음
for _name in ("httpx", "httpx2", "httpcore", "urllib3", "anthropic"):
    logging.getLogger(_name).setLevel(logging.WARNING)


def _pub(res: dict) -> dict:
    """메일 결과를 공개 로그용으로: 받는 사람 주소 대신 인원수만"""
    return {"subject": res.get("subject"), "items": res.get("items"), "test": res.get("test"), "recipients": len(res.get("to") or [])}


def _where(e: Exception) -> str:
    """공개 로그용: 오류 종류와 난 자리(파일:줄)만. 오류 문구에는 업체 이름·메일 주소·주소에 든 키가 섞일 수 있어 남기지 않음"""
    import traceback
    tb = traceback.extract_tb(e.__traceback__)[-3:]
    return f"{type(e).__name__} @ " + " < ".join(f"{os.path.basename(f.filename)}:{f.lineno}" for f in reversed(tb))


def _bg(fn):
    """다른 일과 같이 돌릴 일을 뒤에서 시작 → (스레드, 오류 목록)"""
    err: list = []

    def run():
        try:
            fn()
        except Exception as e:  # 한도 초과는 _join 에서 다시 올림
            err.append(e)
    th = threading.Thread(target=run, daemon=True)
    th.start()
    return th, err


def _join(job, what: str, timeout: float = 600) -> None:
    """뒤에서 돌린 일이 끝나기를 기다림. 실패해도 계속(종류만 로그), Firestore 한도 초과만 다시 올림"""
    th, err = job
    th.join(timeout=timeout)
    if th.is_alive():
        log.warning("%s: 아직 끝나지 않아 기다리지 않음", what)
    for e in err:
        if _quota_exceeded(e):
            raise e
        log.warning("%s 실패: %s", what, type(e).__name__)


def _throttled(write, gap: float = 2.0):
    """진행 상황은 2초에 한 번만 적음 (업체마다 적으면 Firestore 쓰기만큼 스캔이 늦어짐). 처음과 끝은 항상"""
    last = [0.0]

    def progress(done, total, current):
        if 0 < done < total and time.time() - last[0] < gap:
            return
        last[0] = time.time()
        write(done, total, current)
    return progress


def sync_dart() -> int:
    n = dart.sync_corp_master()
    store.update("meta", "status", {"dart_synced_at": store.now_str(), "corp_master": n})
    store.log_run("dart", True, {"count": n})
    return n


def refresh_dart_master() -> int:
    """아침 스캔 때 DART 기업목록을 새로 받아 Firestore dart_master 에 압축해 둠 (화면의 업체명 후보·함수가 읽음, functions writeCache 와 같은 형식).
    실패해도 스캔은 계속 (있던 목록을 그대로 씀)"""
    import gzip
    from . import config
    n = dart.sync_corp_master()
    rows = json.loads(config.CORP_MASTER_PATH.read_text(encoding="utf-8"))
    buf = gzip.compress("\n".join("\t".join(str(x or "").replace("\t", " ").replace("\n", " ") for x in (r + ["", "", "", ""])[:4]) for r in rows).encode("utf-8"))
    size, col = 900 * 1024, store.db().collection("dart_master")
    parts = [buf[i:i + size] for i in range(0, len(buf), size)]
    at, batch = int(store.now_kst().timestamp() * 1000), store.db().batch()
    for i, part in enumerate(parts):
        batch.set(col.document(f"c{i}"), {"i": i, "n": len(parts), "at": at, "data": part})
    for d in col.stream():  # 조각 수가 줄었으면 남은 것 삭제 (수가 안 맞으면 읽는 쪽이 못 씀)
        if d.id not in {f"c{i}" for i in range(len(parts))}:
            batch.delete(d.reference)
    batch.commit()
    store.update("meta", "status", {"dart_synced_at": store.now_str(), "corp_master": n})
    return n


def log_counts() -> None:
    """데이터 건수만 기록 (Actions 로그는 공개라 업체 이름은 남기지 않음)"""
    try:
        # 건수 세기(count)는 문서 1,000건당 읽기 1건 — 전체를 읽지 않아 Firestore 무료 한도를 아낌
        cnt = lambda n: store.db().collection(n).count().get()[0][0].value
        log.info("데이터: 업체 %d곳 · 사업 %d개 · EDCF 명단 %d건 · 이슈 %d건",
                 cnt("companies"), cnt("projects"), cnt("edcf_sanctions"), cnt("findings"))
    except Exception as e:
        log.warning("건수 확인 실패: %s", type(e).__name__)


def update_geo() -> None:
    """수원국 리스크 갱신 — 실패해도 업체 스캔·메일은 계속 (공개 로그엔 건수만)"""
    try:
        from . import geo
        log.info("수원국 정보: %s", json.dumps(geo.update(), ensure_ascii=False))
    except Exception as e:
        if _quota_exceeded(e):
            raise
        log.warning("수원국 정보 갱신 실패: %s", type(e).__name__)


def process_queue() -> int:
    """대시보드 [지금 스캔] 등이 Firestore 'requests'에 남긴 요청을 처리한다.
    회사망에서 api.github.com이 막혀도 Firebase만 되면 실행할 수 있게 하기 위함."""
    reqs = sorted(store.where("requests", "status", "==", "pending"), key=lambda r: r.get("requested_ms", 0))
    if not reqs:
        log.info("대기 중인 요청 없음")
        return 0
    log.info("요청 %d건 처리", len(reqs))
    for r in reqs:
        store.update("requests", r["id"], {"status": "running", "started_at": store.now_str()})

    def finish(r, ok, result):
        store.update("requests", r["id"], {"status": "done" if ok else "error", "finished_at": store.now_str(), "result": result})

    # 스캔 요청은 한 번에 묶어서. 하는 일은 모두 같고 대상만 다름:
    # quick([지금 스캔])·daily = 진행 중 사업에 연결된 업체 / scan + 업체 이름 = 그 업체만 / scan(이름 없음) = 등록된 모든 업체
    # quick 만 있으면 가벼운 스캔(업체명 검색 없음): 업체명 검색은 아침 자동·업체 스캔·전체 업체 스캔에서
    scans = [r for r in reqs if r.get("task") in ("scan", "daily", "quick")]
    if scans:
        names = sorted({n.strip() for r in scans for n in (r.get("companies") or "").split(",") if n.strip()}) or None
        everyone = any(r.get("task") == "scan" and not (r.get("companies") or "").strip() for r in scans)
        linked = any(r.get("task") in ("quick", "daily") for r in scans)
        scope = "all" if everyone else ("linked+" if names else "linked") if linked else "linked"
        light = linked and not everyone and not any(r.get("task") == "daily" for r in scans)
        full = everyone or any(r.get("task") == "daily" for r in scans)  # 수원국 수집을 함께 하는 것은 아침 스캔 · 전체 업체 스캔만 (업체 화면의 [지금 스캔]은 업체만, 수원국은 수원국 화면의 [지금 스캔] = task geo)
        last = {"s": 0.0, "stop": False}

        def _progress(done, total, current):
            data = {"progress": {"done": done, "total": total, "current": current, "at": store.now_str()}}
            store.update_many("requests", {r["id"]: data for r in scans})
            store.update("meta", "progress", {**data["progress"], "running": done < total})
        progress = _throttled(_progress)

        def should_stop():
            if last["stop"] or time.time() - last["s"] < 3:
                return last["stop"]
            last["s"] = time.time()
            last["stop"] = _stop_asked()
            return last["stop"]

        def _stop_asked():
            for r in scans:
                d = store.db().collection("requests").document(r["id"]).get()
                if d.exists and d.to_dict().get("status") == "cancel_requested":
                    return True
            return False

        try:
            # 아침 스캔 · 전체 업체 스캔은 업체·수원국을 함께: 수원국 수집은 업체 스캔과 동시에 돌림
            geo_job = _bg(update_geo) if full else None
            res = scanner.run_scan(names, progress=progress, should_stop=should_stop, scope=scope, light=light)
            report.save_preview()
            if geo_job:
                _join(geo_job, "수원국 정보", 300)
            summary = {k: res.get(k) for k in ("companies", "fetched", "candidates", "new_findings", "levels", "auto_same", "official", "cleaned", "google_skipped", "google", "seconds")}
            summary["errors"] = len(res.get("errors") or [])
            log.info("스캔 결과(요청): %s", json.dumps(summary, ensure_ascii=False))  # 업체 이름 없이 건수만
            for r in scans:
                if res.get("stopped"):
                    store.update("requests", r["id"], {"status": "cancelled", "finished_at": store.now_str(), "result": {**summary, "stopped": True}})
                else:
                    finish(r, True, summary)
        except Exception as e:
            log.error("스캔 실패: %s", _where(e))  # 내용은 요청 문서(result.error)에
            for r in scans:
                finish(r, False, {"error": err_text(e)})

    for r in reqs:
        task = r.get("task")
        if task in ("scan", "daily", "quick"):
            if task == "daily":
                try:
                    report.send()
                except Exception as e:  # 오류 문구에 받는 사람 주소가 들어갈 수 있어 종류만
                    log.warning("리포트 발송 실패: %s", type(e).__name__)
            continue
        try:
            if task == "report-test":
                to = (r.get("test_to") or "").strip()
                if not to:
                    raise RuntimeError("받을 이메일 주소가 없습니다")
                res = report.send(to)
            elif task == "report":
                res = report.send()
            elif task == "dart":
                res = {"count": sync_dart()}
            elif task == "dartfill":
                res = scanner.dart_fill([x for x in (r.get("ids") or []) if isinstance(x, str)] or None)
                log.info("DART 채움: 대상 %d · 채움 %d · 고르기 %d · 없음 %d", res["count"], res["filled"], res["choose"], res["none"])
            elif task == "dartlookup":
                res = scanner.dart_lookup(str(r.get("name") or "").strip(), str(r.get("biz") or ""))
                log.info("DART 찾기: 후보 %d", res["count"])
            elif task == "preview":
                res = report.save_preview()
            elif task == "check":
                from . import conncheck
                res = conncheck.run_and_save()
                log.info("연결 확인: %d/%d 정상", res["ok"], res["total"])
            elif task == "geo":
                update_geo()
                res = {}
            else:
                raise RuntimeError(f"알 수 없는 작업: {task}")
            finish(r, True, {k: v for k, v in res.items() if k in ("items", "subject", "count", "test", "filled", "choose", "none", "cands")})
        except Exception as e:
            log.error("요청 처리 실패: %s · %s", task, _where(e))
            finish(r, False, {"error": err_text(e)})
    return 0


def _missed_daily() -> bool:
    """오늘 아침 실행이 빠졌으면 True (요청 확인 작업이 대신 돌림 · 하루 한 번만).
    2026-12-31: GitHub 가 2시간 반 동안 실행을 시작하지 못하는 사이, 기다리던 아침 실행이 뒤에 온 요청 확인에 밀려 취소됐음
    (concurrency 는 기다리는 자리가 하나뿐). 실행은 한 번에 하나씩만 돌므로 아침 실행이 도는 중에 여기로 오지는 않음"""
    now = store.now_kst()
    if not 8 <= now.hour < 18:
        return False
    snap = store.db().collection("meta").document("status").get()
    st = (snap.to_dict() or {}) if snap.exists else {}
    today = now.strftime("%Y-%m-%d")
    if (st.get("last_daily_at") or "")[:10] == today or (st.get("daily_retry_at") or "")[:10] == today:
        return False
    store.update("meta", "status", {"daily_retry_at": store.now_str()})  # 먼저 적음: 도중에 실패해도 5분마다 되풀이하지 않게
    return True


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("task", choices=["daily", "queue", "scan", "preview", "report", "report-test", "dart", "geo", "check"])
    p.add_argument("--companies", default="")
    p.add_argument("--test-to", default="")
    a = p.parse_args()
    catchup = False

    if a.task == "queue":
        # Apps Script 5분 확인(tick)이 살아 있는지 대시보드에서 보이도록 (GitHub 자체 예약은 schedule 이벤트)
        if os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch":
            try:
                store.update("meta", "status", {"last_tick_at": store.now_str()})
            except Exception as e:
                log.warning("tick 기록 실패: %s", type(e).__name__)
        code = process_queue()
        if not _missed_daily():
            return code
        log.info("오늘 아침 실행이 없어서 지금 대신 돌림")
        a.task, a.companies, a.test_to, catchup = "daily", "", "auto", True

    if a.task == "dart":
        log.info("DART 기업목록 %d개 저장", sync_dart())
        return 0

    if a.task in ("daily", "scan", "preview"):
        log_counts()

    if a.task == "daily":
        # 자동 매일 실행(Apps Script 'daily' 트리거 또는 GitHub 예약)은 하루 한 번만 — 둘 다 돌아도 메일이 두 번 가지 않게
        auto = a.test_to.strip() == "auto" or os.getenv("GITHUB_EVENT_NAME") == "schedule"
        # GitHub 예약(07:30)은 몇 시간씩 늦게 오기도 함: 한국시간 6~10시(9:59까지)에 온 것만 아침 실행으로 인정
        # (2026-12-03: 하루 늦게 새벽 2:39에 와서 아침 실행이 되는 바람에 07시대 Apps Script daily 가 '이미 끝남'으로 건너뜀)
        hour = store.now_kst().hour
        if os.getenv("GITHUB_EVENT_NAME") == "schedule" and not catchup and not (6 <= hour < 10):
            log.info("GitHub 예약이 아침 시간(6~10시)이 아닌 %d시에 와서 건너뜀", hour)
            return 0
        snap = store.db().collection("meta").document("status").get()
        last = ((snap.to_dict() or {}) if snap.exists else {}).get("last_daily_at") or ""
        if auto and last[:10] == store.now_kst().strftime("%Y-%m-%d"):
            log.info("오늘 아침 자동 실행은 이미 끝났습니다 (%s) → 건너뜀", last)
            return 0

    # 아침 실행: DART 기업목록 받기(3분 남짓)와 수원국 수집은 업체 스캔과 같이 돌림 (예전에는 차례로 해서 그만큼 더 걸렸음)
    jobs = []
    if a.task == "daily":
        jobs.append((_bg(lambda: log.info("DART 기업목록 갱신: %d개", refresh_dart_master())), "DART 기업목록 갱신"))

    if a.task in ("daily", "scan"):
        try:  # 등급 기준을 바꾼 뒤 한 번만: 예전 판정 다시 (건수만 로그)
            from . import rejudge
            rj = rejudge.run_once()
            if rj:
                log.info("재판정(새 등급 기준): %s", json.dumps(rj, ensure_ascii=False))
        except Exception as e:
            if _quota_exceeded(e):
                raise
            log.warning("재판정 실패: %s", type(e).__name__)
        only = [x for x in a.companies.split(",") if x.strip()] or None
        if a.task == "daily" or not only:  # 수원국 수집: 아침 스캔 · 전체 업체 스캔
            jobs.append((_bg(update_geo), "수원국 정보"))
        # daily = 진행 중 사업에 연결된 업체 / scan = 적은 업체만, 안 적으면 등록된 모든 업체
        res = scanner.run_scan(only, scope="linked" if a.task == "daily" or only else "all", progress=_throttled(lambda d, t, c: store.update("meta", "progress", {"done": d, "total": t, "current": c, "running": d < t, "at": store.now_str()})))
        # 공개 로그: 건수만 (오류 내용·업체 이름은 Firestore 실행 기록에만 — 대시보드 설정 > 고급에서 확인)
        log.info("스캔 결과: %s", json.dumps({k: res.get(k) for k in ("companies", "fetched", "candidates", "new_findings", "auto_same", "official", "cleaned", "sweep_articles", "google_skipped", "google", "levels", "seconds", "analyzer")} | {"errors": len(res.get("errors") or [])}, ensure_ascii=False))
        if a.task == "daily":  # 예약(매일) 실행이 실제로 돌았는지 대시보드에서 확인하기 위함
            store.update("meta", "status", {"last_daily_at": store.now_str()})
        # 전체 스캔이면 대시보드에서 기다리던 스캔 요청도 함께 완료 처리 (Actions에서 직접 실행한 경우 포함)
        try:
            summary = {k: res.get(k) for k in ("companies", "fetched", "new_findings", "official")}
            for r in store.where("requests", "status", "==", "pending"):
                if r.get("task") == "scan" and (not only or (r.get("companies") or "").strip() in only):
                    store.update("requests", r["id"], {"status": "done", "finished_at": store.now_str(), "result": summary})
        except Exception as e:
            log.warning("요청 상태 갱신 실패: %s", type(e).__name__)

    if a.task == "check":
        from . import conncheck
        res = conncheck.run_and_save()
        log.info("연결 확인: %d/%d 정상", res["ok"], res["total"])
        return 0

    for job, what in jobs:  # 메일·미리보기는 수원국 정보까지 받은 뒤에
        _join(job, what)
    if a.task == "daily":  # 방금 받은 기업목록으로 업체명 변경을 한 번 더 확인
        try:
            scanner.recheck_names()
        except Exception as e:
            if _quota_exceeded(e):
                raise
            log.warning("업체명 변경 확인 실패: %s", type(e).__name__)

    if a.task == "geo":
        update_geo()
        return 0

    if a.task in ("daily", "scan", "preview"):
        log.info("리포트 미리보기: %s", report.save_preview())
    if a.task == "preview":  # 데이터 점검 (건수만)
        from . import health
        for k, v in health.check().items():
            log.info("점검 %s: %s", k, json.dumps(v, ensure_ascii=False))

    if a.task == "report-test":
        if not a.test_to.strip():
            log.error("report-test 에는 test_to(받을 이메일)가 필요합니다.")
            return 1
        log.info("테스트 발송: %s", _pub(report.send(a.test_to.strip())))

    if a.task in ("daily", "report"):
        try:
            log.info("리포트 발송: %s", _pub(report.send()))
        except Exception as e:
            store.log_run("report", False, {"error": err_text(e)})
            log.error("리포트 발송 실패: %s", type(e).__name__)  # 오류 문구에 받는 사람 주소가 들어갈 수 있어 종류만
            return 1 if a.task == "report" else 0
    return 0


def _quota_exceeded(e: Exception) -> bool:
    return type(e).__name__ == "ResourceExhausted" or "Quota exceeded" in str(e)


if __name__ == "__main__":
    try:
        code = main()
        from . import reviewtest, usage
        reviewtest.save()
        usage.flush()
        sys.exit(code)
    except Exception as e:
        # Firestore 무료 한도(하루 읽기 5만 건)를 넘으면 한국시간 17시(태평양 자정)에 초기화될 때까지 읽기가 막힘
        # → 실패(빨간 X)로 쌓이지 않게 안내만 남기고 정상 종료. 대기 중인 요청은 초기화 뒤 다음 확인 때 처리됨
        if _quota_exceeded(e):
            log.warning("Firestore 오늘 사용 한도 초과 — 한국시간 17시에 초기화된 뒤 자동으로 다시 처리합니다")
            sys.exit(0)
        raise
