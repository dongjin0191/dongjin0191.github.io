"""구글 캘린더 → rapa-schedule/events.json (라파일정표·라파올이 읽는 파일).

2026-12-26부터 일정의 원본은 구글 캘린더다. 이 스크립트는 구글 캘린더에서 받은 일정 목록(JSON)을
라파일정표 형식으로 바꿔 events.json에 쓴다. 그 뒤 rapa_schedule_ics.py가 events.ics를 다시 만든다.

입력 파일 형식 (구글 캘린더 API의 events.list 결과를 캘린더별로 묶은 것):
  {"calendars": [{"name": "①라파", "events": [ ...구글 이벤트... ]}, ...]}

규칙
- 이번 달 1일 이전 일정은 기존 events.json의 것을 그대로 둔다(지난 기록 보존).
- 이번 달부터는 구글 캘린더 내용으로 전부 바꾼다.
- 구글에서 '비공개'로 표시한 일정(visibility private/confidential)과 취소된 일정은 싣지 않는다.
  일정표는 주소를 아는 누구나 볼 수 있으므로, 숨길 일정은 구글에서 '비공개'로 바꾸면 된다.
- 색(cat)은 캘린더 이름과 제목의 낱말로 정한다. 기존 events.json에 같은 날 같은 일정이 있으면 그 색과 short를 이어받는다.

사용: python scripts/rapa_schedule_from_gcal.py 구글일정.json [오늘날짜 YYYY-MM-DD]
"""
import json, sys, pathlib, datetime, re

ROOT = pathlib.Path(__file__).resolve().parent.parent / "rapa-schedule"
KST = datetime.timezone(datetime.timedelta(hours=9))

CAL_CAT = {"⑥동기연": "d", "⑦화기총": "h"}
WORD_CAT = [  # 위에서부터 먼저 맞는 것
    ("h", r"화기총|CCN"),
    ("d", r"동기연|19기|20기|합동"),
    ("n", r"노회|시찰"),
    ("g", r"임직|장례|결혼|혼례|조문|발인|경조|위로예배|추모"),
]


def key(title):
    return re.sub(r"[\s()·,\-]", "", title or "")


def cat_of(cal, title):
    if cal in CAL_CAT:
        return CAL_CAT[cal]
    for c, pat in WORD_CAT:
        if re.search(pat, title or ""):
            return c
    return "p"


def to_kst(dt):
    return datetime.datetime.fromisoformat(dt.replace("Z", "+00:00")).astimezone(KST)


def convert(cal, ev):
    if ev.get("status") == "cancelled" or ev.get("visibility") in ("private", "confidential"):
        return None
    if ev.get("eventType", "default").lower() not in ("default", ""):
        return None
    title = (ev.get("summary") or "").strip()
    if not title:
        return None
    if ev.get("location"):
        title += f' ({ev["location"].strip()})'
    st, en = ev.get("start", {}), ev.get("end", {})
    out = {}
    if "date" in st:  # 종일
        s = datetime.date.fromisoformat(st["date"])
        last = datetime.date.fromisoformat(en.get("date", st["date"])) - datetime.timedelta(days=1)
        out["date"] = s.isoformat()
        if last > s:
            out["until"] = last.isoformat()
    else:
        s, e = to_kst(st["dateTime"]), to_kst(en.get("dateTime", st["dateTime"]))
        out["date"] = s.date().isoformat()
        if e.date() > s.date() and not (e.date() - s.date() == datetime.timedelta(days=1) and e.time() == datetime.time(0)):
            out["until"] = e.date().isoformat()
            out["time"] = s.strftime("%H:%M")
        else:
            out["time"] = s.strftime("%H:%M")
            out["endTime"] = e.strftime("%H:%M") if e > s else s.strftime("%H:%M")
    out["title"] = title
    out["cat"] = cat_of(cal, title)
    return out


def main():
    src = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
    today = datetime.date.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else datetime.datetime.now(KST).date()
    cut = today.replace(day=1).isoformat()

    path = ROOT / "events.json"
    old = json.loads(path.read_text(encoding="utf-8"))
    kept = [e for e in old["events"] if e["date"] < cut]
    prev = {(e["date"], key(e["title"])): e for e in old["events"] if e["date"] >= cut}

    new, seen = [], set()
    for cal in src["calendars"]:
        for ev in cal.get("events", []):
            e = convert(cal.get("name", ""), ev)
            if not e or e["date"] < cut:
                continue
            k = (e["date"], key(e["title"]))
            if k in seen:
                continue
            seen.add(k)
            p = prev.get(k)
            if p:  # 예전에 정해 둔 색·바탕화면용 짧은 이름은 이어받는다
                e["cat"] = p.get("cat", e["cat"])
                if p.get("short"):
                    e["short"] = p["short"]
            new.append(e)

    new.sort(key=lambda e: (e["date"], e.get("time") or "", e["title"]))
    events = kept + new
    old_cmp = [json.dumps(e, ensure_ascii=False, sort_keys=True) for e in old["events"]]
    new_cmp = [json.dumps(e, ensure_ascii=False, sort_keys=True) for e in events]
    if old_cmp == new_cmp:
        print("바뀐 일정 없음")
        return
    old["_안내"] = ("라파일정표 데이터. 2026-12-26부터 원본은 구글 캘린더이며, 이 파일은 "
                  "scripts/rapa_schedule_from_gcal.py가 구글에서 자동으로 만든다. 직접 고치지 말고 구글 캘린더에서 고칠 것. "
                  "이번 달 이전 일정만 예전 기록으로 남아 있다. 구글에서 '비공개'로 한 일정은 싣지 않는다. "
                  "cat: p=개인일정, n=남부시찰·노회, d=동기연, h=화기총, g=경조사. short는 바탕화면 달력 칸 이름.")
    old["source"] = "google-calendar"
    old["updated"] = today.isoformat()
    old["events"] = events
    lines = ",\n".join("    " + json.dumps(e, ensure_ascii=False) for e in events)
    head = {k: v for k, v in old.items() if k != "events"}
    body = json.dumps(head, ensure_ascii=False, indent=2)[:-2] + ',\n  "events": [\n' + lines + "\n  ]\n}\n"
    path.write_text(body, encoding="utf-8")
    print(f"{len(kept)}건 보존 + 구글 {len(new)}건 → events.json")


if __name__ == "__main__":
    main()
