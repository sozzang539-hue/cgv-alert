"""
CGV 여의도 SCREENX - 어벤져스: 둠스데이 예매 오픈 알리미

- 상영 날짜 목록 API를 주기적으로 조회해서, 둠스데이 일정이 처음 생기거나
  SCREENX 상영이 처음 보이면 알림을 보냅니다.
- 알림: 텔레그램 / 디스코드 (설정한 것만) + PC 경고음

사용법
  python cgv_doomsday_alert.py          # 감시 시작 (기본 60초 간격)
  python cgv_doomsday_alert.py --test   # 응답 원문 확인 + 테스트 알림 1회
  python cgv_doomsday_alert.py --once   # 1회만 확인 (GitHub Actions용)
"""
import json, os, sys, time, random, datetime
import urllib.request, urllib.error

# ───────── 설정 ─────────
SITE_NO   = "0112"       # CGV 여의도 (보내주신 요청 기준)
MOVIE_NO  = os.getenv("CGV_MOVIE_NO", "30001943")  # 어벤져스-둠스데이 (CGV 영화 페이지 번호)
INTERVAL  = int(os.getenv("CGV_INTERVAL", "60"))   # 초. 너무 짧게 하면 차단될 수 있음

TELEGRAM_TOKEN   = os.getenv("TELEGRAM_TOKEN", "")    # 텔레그램 봇 토큰
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")  # 내 chat id
DISCORD_WEBHOOK  = os.getenv("DISCORD_WEBHOOK", "")   # 디스코드 웹훅 URL
NTFY_TOPIC       = os.getenv("NTFY_TOPIC", "")        # ntfy 앱 구독 주제 이름
# ────────────────────────

BASE = "https://cgv.co.kr/api/v1/booking"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36")
# 실제 브라우저 요청과 최대한 똑같이
HEADERS = {
    "accept": "application/json",
    "accept-language": "ko-KR,ko;q=0.9",
    "cache-control": "no-cache",
    "pragma": "no-cache",
    "priority": "u=1, i",
    "referer": "https://cgv.co.kr/cnm/movieBook/movie",
    "sec-ch-ua": '"Chromium";v="156", "Google Chrome";v="156", "Not/A)Brand";v="24"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "user-agent": UA,
    "x-original-user-agent": UA,
}
PAGE_HEADERS = {
    "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "accept-language": "ko-KR,ko;q=0.9",
    "sec-fetch-dest": "document",
    "sec-fetch-mode": "navigate",
    "sec-fetch-site": "none",
    "upgrade-insecure-requests": "1",
    "user-agent": UA,
}
BOOK_URL = "https://cgv.co.kr/cnm/movieBook/movie"
SCREENX_WORDS = ("screenx", "스크린x", "스크린엑스")

# 쿠키 보관 (먼저 예매 페이지에 들러 Cloudflare 쿠키를 받아옴)
import http.cookiejar
_jar = http.cookiejar.CookieJar()
_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(_jar))
_warmed = False


def _open(url, headers):
    try:
        with _opener.open(urllib.request.Request(url, headers=headers), timeout=15) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300].replace("\n", " ")
        raise RuntimeError(f"HTTP {e.code} / 응답 앞부분: {body}") from None


def get(path):
    global _warmed
    if not _warmed:
        _open(BOOK_URL, PAGE_HEADERS)  # 예매 페이지 먼저 방문
        _warmed = True
        time.sleep(1)
    return _open(f"{BASE}/{path}", HEADERS)


def find_dates(obj):
    """응답 JSON 어디에 있든 YYYYMMDD 형태 날짜를 모두 찾는다."""
    found = set()
    def walk(x):
        if isinstance(x, dict):
            for v in x.values(): walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
        elif isinstance(x, str) and len(x) == 8 and x.isdigit() and x.startswith("20"):
            found.add(x)
    walk(obj)
    return sorted(found)


def check():
    """(날짜 목록, SCREENX 있는 날짜 목록) 반환"""
    raw = get(f"searchSiteScnscYmdListByMov?coCd=A420&siteNo={SITE_NO}&movNo={MOVIE_NO}")
    dates = find_dates(json.loads(raw))
    sx_dates = []
    for d in dates:
        sch = get(f"searchSchByMov?coCd=A420&siteNo={SITE_NO}&scnYmd={d}&movNo={MOVIE_NO}&rtctlScopCd=08")
        if any(w in sch.lower() for w in SCREENX_WORDS):
            sx_dates.append(d)
        time.sleep(1)
    return dates, sx_dates


def notify(msg):
    print(f"\n🔔 {msg}\n")
    if TELEGRAM_TOKEN and TELEGRAM_CHAT_ID:
        try:
            data = json.dumps({"chat_id": TELEGRAM_CHAT_ID, "text": msg}).encode()
            urllib.request.urlopen(urllib.request.Request(
                f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage", data=data,
                headers={"content-type": "application/json"}), timeout=10)
        except Exception as e:
            print("텔레그램 전송 실패:", e)
    if DISCORD_WEBHOOK:
        try:
            data = json.dumps({"content": msg}).encode()
            urllib.request.urlopen(urllib.request.Request(
                DISCORD_WEBHOOK, data=data,
                headers={"content-type": "application/json", "user-agent": "cgv-alert"}), timeout=10)
        except Exception as e:
            print("디스코드 전송 실패:", e)
    if NTFY_TOPIC:
        try:
            urllib.request.urlopen(urllib.request.Request(
                f"https://ntfy.sh/{NTFY_TOPIC}", data=msg.encode("utf-8"),
                headers={"Title": "CGV Doomsday", "Priority": "urgent", "Tags": "rotating_light"}), timeout=10)
        except Exception as e:
            print("ntfy 전송 실패:", e)
    try:
        import winsound  # Windows에서만
        for _ in range(5):
            winsound.Beep(1500, 300)
    except Exception:
        pass


def fmt(ds):
    return ", ".join(f"{d[4:6]}/{d[6:]}" for d in ds)


def main():
    args = sys.argv[1:]

    if "--test" in args:
        raw = get(f"searchSiteScnscYmdListByMov?coCd=A420&siteNo={SITE_NO}&movNo={MOVIE_NO}")
        print("[날짜 목록 응답 원문]\n", raw[:1500])
        print("\n찾은 날짜:", find_dates(json.loads(raw)) or "없음")
        notify("✅ CGV 알리미 테스트 알림입니다. 이게 보이면 설정 완료!")
        return

    if "--once" in args:
        # GitHub Actions용: 이전 실행 결과(state.json)와 비교해서 새로 생긴 것만 알림
        state_path = "state/state.json"
        try:
            with open(state_path) as f:
                st = json.load(f)
        except Exception:
            st = {"dates": [], "sx": []}
        # CGV_LOOP_MIN 분 동안 1분 간격으로 반복 확인 (GitHub 5분 주기 사이 공백 메우기)
        loop_min = int(os.getenv("CGV_LOOP_MIN", "0"))
        end = time.time() + loop_min * 60
        seen_d, seen_s = set(st["dates"]), set(st["sx"])
        ok = 0
        while True:
            now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%H:%M:%S")
            try:
                dates, sx = check()
                new_sx = sorted(set(sx) - seen_s)
                new_dates = sorted(set(dates) - seen_d)
                if new_sx:
                    notify(f"🚨 여의도 SCREENX 둠스데이 예매 오픈! ({fmt(new_sx)})\n{BOOK_URL}")
                elif new_dates:
                    notify(f"⚠️ 여의도 둠스데이 일정 생김 ({fmt(new_dates)}) - SCREENX는 아직\n{BOOK_URL}")
                else:
                    print(f"[{now}] 새 소식 없음 (날짜 {len(dates)}개 / SCREENX {len(sx)}개)")
                seen_d |= set(dates); seen_s |= set(sx)
                ok += 1
            except Exception as e:
                print(f"[{now}] 조회 실패:", e)
            if time.time() + 60 > end:
                break
            time.sleep(60)
        os.makedirs("state", exist_ok=True)
        with open(state_path, "w") as f:
            json.dump({"dates": sorted(seen_d), "sx": sorted(seen_s)}, f)
        if ok == 0:
            sys.exit(1)  # 전부 실패하면 GitHub가 메일로 알려줌
        return

    print(f"감시 시작: 여의도(siteNo={SITE_NO}) / 영화번호 {MOVIE_NO} / {INTERVAL}초 간격")
    seen_dates, seen_sx, errors = set(), set(), 0
    while True:
        now = datetime.datetime.now().strftime("%m/%d %H:%M:%S")
        try:
            dates, sx = check()
            errors = 0
            new_sx = set(sx) - seen_sx
            new_dates = set(dates) - seen_dates
            if new_sx:
                notify(f"🚨 여의도 SCREENX 둠스데이 예매 오픈! ({fmt(sorted(new_sx))})\n{BOOK_URL}")
            elif new_dates:
                notify(f"⚠️ 여의도 둠스데이 일정 생김 ({fmt(sorted(new_dates))}) - SCREENX는 아직\n{BOOK_URL}")
            seen_sx |= set(sx); seen_dates |= set(dates)
            print(f"[{now}] 날짜 {len(dates)}개 / SCREENX {len(sx)}개")
        except Exception as e:
            errors += 1
            print(f"[{now}] 조회 실패 ({errors}회 연속): {e}")
            if errors == 5:
                notify("❗ CGV 알리미: 5회 연속 조회 실패. 차단됐거나 사이트가 바뀌었을 수 있어요. 직접 확인해 주세요.")
        time.sleep(INTERVAL + random.randint(0, 15))


if __name__ == "__main__":
    main()
