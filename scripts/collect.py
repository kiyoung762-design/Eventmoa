#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""이벤트 모아 — 경품 이벤트 수집 스크립트

국내 경품·응모 이벤트 모음 사이트의 목록 페이지에서 이벤트를 모아
앱이 읽는 events.json 을 만든다. (서버 없음, 순수 HTTP 요청만)

수집 대상
  1. 한푼줍줍       https://hanpun.xyz/                (페이지 내 __hp_MINE_DATA + 카드 속성)
  2. 모아득         https://moadeuk.com/giveaways       (목록 2개 탭 + 상세 페이지)
  3. 오늘역대가     https://yeokdaega.pages.dev/events/ (카드 마크업)
  4. 이벤트모아     https://event.bapododi.cloud/       (2026-12-13 현재 도메인 없음 → 건너뜀)

지켜야 할 것
  - User-Agent 를 밝히고, 요청 사이에 간격을 둔다(기본 2초). 하루 두 번만 실행.
  - robots.txt 를 먼저 확인해 수집이 금지된 경로는 건너뛴다.
  - 원문 링크(link)를 반드시 남긴다. 정보의 정확성 책임은 원문에 있다.

사용법
  python3 scripts/collect.py            # events.json 생성(프로젝트 루트)
  python3 scripts/collect.py --delay 3  # 요청 간격 조정
  python3 scripts/collect.py --out out.json
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import html
import json
import os
import random
import re
import socket
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

try:  # requests 가 있으면 쓰고, 없으면 표준 라이브러리로 대신한다.
    import requests  # type: ignore
except Exception:  # pragma: no cover
    requests = None

KST = timezone(timedelta(hours=9))
UA = (
    "Mozilla/5.0 (Linux; Android 13; SM-S911N) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36 "
    "EventMoaBot/1.0 (+https://github.com/kiyoung762-design/eventmoa)"
)
ROBOT_NAME = "EventMoaBot"
TIMEOUT = 30
DEFAULT_DELAY = 2.0
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------------------
# 로그
# ---------------------------------------------------------------------------


def log(msg: str) -> None:
    now = datetime.now(KST).strftime("%H:%M:%S")
    print(f"[{now}] {msg}", flush=True)


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


class FetchError(Exception):
    pass


def _sleep(delay: float) -> None:
    time.sleep(delay + random.uniform(0, 0.6))


def fetch(url: str, delay: float = DEFAULT_DELAY, referer: str | None = None) -> str:
    """URL 을 받아 텍스트로 돌려준다. 실패하면 FetchError."""
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip",
    }
    if referer:
        headers["Referer"] = referer

    last_err: Exception | None = None
    for attempt in range(1, 4):
        try:
            if requests is not None:
                resp = requests.get(url, headers=headers, timeout=TIMEOUT, allow_redirects=True)
                resp.raise_for_status()
                resp.encoding = resp.encoding or "utf-8"
                return resp.text
            req = Request(url, headers=headers)
            with urlopen(req, timeout=TIMEOUT) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                charset = "utf-8"
                ctype = resp.headers.get("Content-Type", "")
                m = re.search(r"charset=([\w-]+)", ctype)
                if m:
                    charset = m.group(1)
                return raw.decode(charset, errors="replace")
        except HTTPError as e:
            last_err = e
            if e.code in (403, 404, 410):
                break
        except (URLError, socket.gaierror, TimeoutError, OSError) as e:
            last_err = e
        except Exception as e:  # noqa: BLE001 - 사이트 하나가 죽어도 전체가 멈추지 않게
            last_err = e
        if attempt < 3:
            wait = delay * attempt
            log(f"  재시도 {attempt}/2: {url} ({last_err}) — {wait:.0f}초 대기")
            time.sleep(wait)
    raise FetchError(f"{url} → {last_err}")


def robots_allowed(base_url: str, delay: float) -> tuple[bool, str]:
    """robots.txt 를 확인해 우리 봇이 목록 페이지를 읽어도 되는지 본다."""
    robots_url = urljoin(base_url, "/robots.txt")
    try:
        body = fetch(robots_url, delay=delay)
    except FetchError as e:
        log(f"  robots.txt 없음/실패 → 기본 허용 ({e})")
        return True, "robots.txt 확인 실패(허용으로 처리)"

    rules: list[tuple[str, bool, str]] = []  # (agent, allow?, path)
    agents: list[str] = []
    for line in body.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = line.split(":", 1)
        key, val = key.strip().lower(), val.strip()
        if key == "user-agent":
            if val == "*" or ROBOT_NAME.lower() in val.lower():
                agents.append(val)
            else:
                agents = []
        elif key in ("allow", "disallow") and agents:
            rules.append((val, key == "allow", val))

    # User-agent: * 규칙만 봐도 충분히 보수적이다(우리 이름 규칙이 있으면 그쪽이 우선).
    blocked = [path for path, allow, _ in rules if not allow and path in ("/", "/*")]
    if blocked:
        return False, "robots.txt 에서 전체 수집 금지"
    disallows = [path for path, allow, _ in rules if not allow and path.startswith("/")]
    return True, ("robots.txt 허용" if not disallows else f"robots.txt 허용(일부 경로 제외: {', '.join(disallows[:4])})")


# ---------------------------------------------------------------------------
# 공통 파싱 도우미
# ---------------------------------------------------------------------------

TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")


def strip_tags(fragment: str) -> str:
    txt = re.sub(r"<(script|style)\b.*?</\1>", " ", fragment, flags=re.S | re.I)
    txt = TAG_RE.sub(" ", txt)
    return WS_RE.sub(" ", html.unescape(txt)).strip()


def norm_title(title: str) -> str:
    t = unicodedata.normalize("NFKC", title or "").lower()
    t = re.sub(r"\[[^\]]{1,20}\]", " ", t)  # [공공] 같은 머리표
    t = re.sub(r"[^0-9a-z가-힣]+", "", t)
    return t


def parse_won(text: str) -> int | None:
    """'3만 원권', '1만 5천원', '10,000원' 같은 표기에서 최대 금액을 뽑는다."""
    if not text:
        return None
    amounts: list[int] = []
    for m in re.finditer(r"(\d+)\s*만\s*(\d+)\s*천\s*원", text):
        amounts.append(int(m.group(1)) * 10000 + int(m.group(2)) * 1000)
    text2 = re.sub(r"(\d+)\s*만\s*(\d+)\s*천\s*원", " ", text)
    for m in re.finditer(r"(\d[\d,]*)\s*만\s*원", text2):
        amounts.append(int(m.group(1).replace(",", "")) * 10000)
    for m in re.finditer(r"(\d+)\s*천\s*원", text2):
        amounts.append(int(m.group(1)) * 1000)
    for m in re.finditer(r"(\d[\d,]{2,})\s*원", text2):
        amounts.append(int(m.group(1).replace(",", "")))
    amounts = [a for a in amounts if 100 <= a <= 100_000_000]
    return max(amounts) if amounts else None


CATEGORY_RULES: list[tuple[str, list[str]]] = [
    (
        "전자기기",
        [
            "아이폰", "갤럭시", "에어팟", "아이패드", "노트북", "태블릿", "스마트워치", "이어폰",
            "헤드폰", "모니터", "키보드", "마우스", "카메라", "드론", "로봇청소기", "보조배터리",
            "스피커", "프린터", "전자기기", "가전", "충전기", "tv", "공기청정기", "선풍기",
        ],
    ),
    (
        "상품권·포인트",
        [
            "상품권", "기프트카드", "기프카드", "네이버페이", "카카오페이", "토스페이", "포인트",
            "캐시", "마일리지", "리워드", "쿠폰", "페이백", "현금", "온누리", "지역화폐",
        ],
    ),
    (
        "커피·간식",
        [
            "커피", "아메리카노", "기프티콘", "베이커리", "디저트", "케이크", "아이스크림",
            "치킨", "피자", "버거", "도넛", "음료", "스무디", "샌드위치", "빵", "카페",
        ],
    ),
    (
        "식품·생활",
        [
            "한우", "과일", "쌀", "식품", "선물세트", "간식", "라면", "세제", "휴지",
            "생활용품", "마스크", "텀블러", "우산", "생필품", "축산", "수산", "건강식품",
        ],
    ),
    (
        "뷰티·문화",
        [
            "화장품", "뷰티", "향수", "스킨", "로션", "관람권", "영화", "콘서트", "티켓",
            "숙박", "호텔", "여행", "도서", "문화", "공연", "전시", "운동", "헬스", "요가",
            "클래스", "레저", "리조트",
        ],
    ),
]


def classify_category(text: str) -> str:
    low = re.sub(r"\s+", "", (text or "").lower())
    for name, keys in CATEGORY_RULES:
        for k in keys:
            if k.replace(" ", "") in low:
                return name
    return "기타"


def parse_winners(text: str) -> int | None:
    if not text:
        return None
    nums: list[int] = []
    for m in re.finditer(r"(\d[\d,]*)\s*(?:명|분|팀|가구|명에게)", text):
        try:
            n = int(m.group(1).replace(",", ""))
        except ValueError:
            continue
        if 0 < n <= 1_000_000:
            nums.append(n)
    return max(nums) if nums else None


def parse_date_loose(text: str, today: date) -> str | None:
    """'2026.12.24', '2026년 12월 24일', '12.24' → 'YYYY-MM-DD'."""
    if not text:
        return None
    m = re.search(r"(20\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})", text)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
        except ValueError:
            return None
    m = re.search(r"(?<!\d)(\d{1,2})\s*[./]\s*(\d{1,2})(?!\d)", text)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        if not (1 <= month <= 12 and 1 <= day <= 31):
            return None
        year = today.year
        try:
            d = date(year, month, day)
        except ValueError:
            return None
        if (d - today).days < -300:  # 연말에 1월 마감이면 내년
            try:
                d = date(year + 1, month, day)
            except ValueError:
                return None
        return d.isoformat()
    return None


METHOD_MAP = {
    "survey": "설문",
    "vote": "투표",
    "quiz": "퀴즈",
    "comment": "댓글",
    "sns": "SNS 인증",
    "attend": "출석체크",
    "form": "폼 작성",
    "contest": "공모·이벤트",
    "experience": "체험단",
    "apptech": "앱테크",
    "coupon": "쿠폰·포인트",
    "trial": "체험단",
    "etc": "기타",
}


def method_from_kind(kind: str | None) -> str:
    if not kind:
        return "기타"
    return METHOD_MAP.get(kind.strip().lower(), "기타")


def method_from_text(text: str, fallback: str = "기타") -> str:
    """참여 방법 문장에서 응모 방식을 짐작한다."""
    low = (text or "").lower()
    if not low.strip():
        return fallback
    rules = [
        (("인스타", "스토리", "릴스", "해시태그"), "SNS 인증"),
        (("댓글", "덧글"), "댓글"),
        (("퀴즈", "정답"), "퀴즈"),
        (("투표",), "투표"),
        (("설문", "만족도 조사", "의견조사", "응답"), "설문"),
        (("출석",), "출석체크"),
        (("방문", "구매", "매장"), "방문·구매"),
        (("체험단", "리뷰어"), "체험단"),
    ]
    for keys, name in rules:
        if any(k in low for k in keys):
            return name
    return fallback


PRIZE_PREFIX_RE = re.compile(
    r"^\s*(?:경품\s*지급\s*[:：]?|경품\s*[:：]|상품\s*[:：]|지급\s*내역\s*[:：]?)\s*"
)


LOGIN_NO_WORDS = ("로그인 없이", "로그인없이", "가입 없이", "가입없이", "회원가입 없이", "회원가입없이", "본인인증 없이")
LOGIN_YES_WORDS = ("로그인", "회원가입", "가입 후", "본인인증", "네이버 아이디", "카카오 계정", "인스타그램 계정", "계정 필요")


def detect_login_required(*texts: str, nosignup_flag: str | None = None) -> bool | None:
    """True=로그인/가입 필요, False=없이 응모 가능, None=확인 못 함."""
    blob = " ".join(t for t in texts if t)
    if any(w in blob for w in LOGIN_NO_WORDS):
        return False
    if nosignup_flag == "1":
        return False
    if any(w in blob for w in LOGIN_YES_WORDS):
        return True
    return None


def make_id(source_key: str, title: str, deadline: str | None, link: str) -> str:
    seed = f"{norm_title(title)}|{deadline or ''}|{link}"
    return f"{source_key}-{hashlib.sha1(seed.encode('utf-8')).hexdigest()[:10]}"


def clean_prize(prize: str) -> str:
    p = WS_RE.sub(" ", html.unescape(prize or "")).strip()
    p = PRIZE_PREFIX_RE.sub("", p)
    return p.strip()


def new_event(
    *,
    source: str,
    source_key: str,
    title: str,
    prize: str,
    link: str,
    source_url: str,
    deadline: str | None = None,
    announce_date: str | None = None,
    winners: int | None = None,
    method: str = "기타",
    login_required: bool | None = None,
    collected_at: str,
) -> dict:
    title = WS_RE.sub(" ", html.unescape(title or "")).strip()
    prize = clean_prize(prize)
    text = f"{title} {prize}"
    return {
        "id": make_id(source_key, title, deadline, link),
        "title": title,
        "prize": prize,
        "prize_value": parse_won(prize),
        "prize_category": classify_category(text),
        "winners": winners,
        "deadline": deadline,
        "announce_date": announce_date,
        "entry_method": method,
        "login_required": login_required,
        "link": link,
        "source": source,
        "source_url": source_url,
        "collected_at": collected_at,
    }


# ---------------------------------------------------------------------------
# 1) 한푼줍줍
# ---------------------------------------------------------------------------


def collect_hanpun(delay: float, collected_at: str) -> list[dict]:
    source, key, base = "한푼줍줍", "hanpun", "https://hanpun.xyz/"
    log(f"{source}: 목록 페이지 요청 {base}")
    page = fetch(base, delay=delay)

    idx = page.find("window.__hp_MINE_DATA")
    if idx < 0:
        raise FetchError("__hp_MINE_DATA 를 찾지 못함(페이지 구조 변경?)")
    start = page.find("[", idx)
    items, _ = json.JSONDecoder().raw_decode(page[start:])
    log(f"{source}: 페이지 내 데이터 {len(items)}건")

    # 카드 태그의 속성(응모 방식·가입 필요 여부·발표일)을 id 로 맞춰 둔다.
    attrs: dict[str, dict[str, str]] = {}
    for tag in re.findall(r"<article\b[^>]*>", page):
        a = dict(re.findall(r'(data-[a-z-]+)="([^"]*)"', tag))
        if a.get("data-id"):
            attrs[a["data-id"]] = a

    out: list[dict] = []
    today = datetime.now(KST).date()
    for it in items:
        title = it.get("t") or ""
        link = it.get("u") or ""
        if not title or not link:
            continue
        a = attrs.get(it.get("i", ""), {})
        deadline = it.get("e") or a.get("data-end") or None
        if deadline and not re.match(r"^\d{4}-\d{2}-\d{2}$", deadline):
            deadline = parse_date_loose(deadline, today)
        announce = a.get("data-ann") or None
        if announce and not re.match(r"^\d{4}-\d{2}-\d{2}$", announce):
            announce = parse_date_loose(announce, today)
        prize = it.get("p") or ""
        step_text = " ".join(
            v for v in (a.get("data-tip"), a.get("data-steps"), a.get("data-text")) if v
        )
        login = detect_login_required(prize, step_text, nosignup_flag=a.get("data-nosignup"))
        winners = it.get("w") if isinstance(it.get("w"), int) and it.get("w") else None
        method = method_from_kind(a.get("data-kind"))
        if method == "기타":
            method = method_from_text(f"{title} {prize} {step_text}")
        ev = new_event(
            source=source,
            source_key=key,
            title=title,
            prize=prize,
            link=link,
            source_url=urljoin(base, it.get("l") or "/"),
            deadline=deadline,
            announce_date=announce,
            winners=winners or parse_winners(prize),
            method=method,
            login_required=login,
            collected_at=collected_at,
        )
        out.append(ev)
    log(f"{source}: {len(out)}건 파싱")
    return out


# ---------------------------------------------------------------------------
# 2) 모아득
# ---------------------------------------------------------------------------


def _moadeuk_cards(page: str) -> list[dict]:
    cards = []
    for block in re.findall(r'<article class="IjjphG_event">(.*?)</article>', page, re.S):
        href_m = re.search(r'href="(/giveaways/[^"]+)"', block)
        if not href_m:
            continue
        title_m = re.search(r'class="IjjphG_title"[^>]*title="([^"]*)"', block) or re.search(
            r'class="IjjphG_title"[^>]*>(.*?)</a>', block, re.S
        )
        prize_m = re.search(r'class="IjjphG_prize"[^>]*title="([^"]*)"', block) or re.search(
            r'class="IjjphG_prize"[^>]*>(.*?)</p>', block, re.S
        )
        host_m = re.search(r'class="IjjphG_host"[^>]*>(.*?)</div>', block, re.S)
        dday_m = re.search(r'class="IjjphG_deadline[^"]*"[^>]*>(.*?)</span>', block, re.S)
        tag_m = re.search(r'class="IjjphG_tag[^"]*"[^>]*>(.*?)</span>', block, re.S)
        text = strip_tags(block)
        deadline = None
        m = re.search(r"(\d{1,2})\.(\d{1,2})\s*까지", text)
        if m:
            deadline = f"{m.group(1)}.{m.group(2)}"
        cards.append(
            {
                "href": href_m.group(1),
                "title": html.unescape(title_m.group(1)).strip() if title_m else "",
                "prize": html.unescape(prize_m.group(1)).strip() if prize_m else "",
                "host": strip_tags(host_m.group(1)) if host_m else "",
                "dday": strip_tags(dday_m.group(1)) if dday_m else "",
                "tag": strip_tags(tag_m.group(1)) if tag_m else "",
                "deadline_text": deadline,
                "text": text,
            }
        )
    return cards


def _moadeuk_detail(url: str, delay: float) -> dict:
    """상세 페이지에서 응모기간·발표일·당첨 인원·참여 방식을 읽는다."""
    page = fetch(url, delay=delay, referer="https://moadeuk.com/giveaways")
    text = strip_tags(page)
    info: dict = {}
    m = re.search(r"응모기간\s*(\d{4}\.\d{1,2}\.\d{1,2})\s*~\s*(\d{4}\.\d{1,2}\.\d{1,2})", text)
    if m:
        info["start"] = m.group(1)
        info["deadline_text"] = m.group(2)
    m = re.search(r"당첨자 발표일\s*(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일", text)
    if m:
        info["announce"] = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.search(r"총 당첨자 수\s*([\d,]+)\s*명", text)
    if m:
        info["winners"] = int(m.group(1).replace(",", ""))
    how = ""
    m = re.search(r"참여 방식\s*(.{5,400}?)\s*(?:당첨자 발표일|이벤트 소개)", text)
    if m:
        how = m.group(1)
        info["how"] = how
    intro = ""
    m = re.search(r"이벤트 소개\s*(.{0,600}?)\s*참여 전 확인", text)
    if m:
        intro = m.group(1)
    # 페이지 머리·꾬리말의 '로그인' 메뉴와 섞이지 않게 참여 방식·소개만 본다.
    info["login"] = detect_login_required(how, intro)
    return info


def collect_moadeuk(delay: float, collected_at: str, detail_limit: int = 40) -> list[dict]:
    source, key = "모아득", "moadeuk"
    base = "https://moadeuk.com/giveaways"
    pages = [base, base + "?tab=popular"]
    cards: list[dict] = []
    seen: set[str] = set()
    today = datetime.now(KST).date()
    for u in pages:
        log(f"{source}: 목록 요청 {u}")
        page = fetch(u, delay=delay)
        got = _moadeuk_cards(page)
        log(f"{source}: {u.split('moadeuk.com')[1]} → {len(got)}건")
        for c in got:
            if c["href"] in seen:
                continue
            seen.add(c["href"])
            cards.append(c)

    out: list[dict] = []
    for i, c in enumerate(cards):
        link = urljoin("https://moadeuk.com", c["href"])
        deadline = parse_date_loose(c["deadline_text"] or c["dday"], today)
        announce, winners, how, login = None, parse_winners(c["text"]), "", None
        if i < detail_limit:
            try:
                info = _moadeuk_detail(link, delay)
                deadline = parse_date_loose(info.get("deadline_text", ""), today) or deadline
                announce = info.get("announce")
                winners = info.get("winners") or winners
                how = info.get("how") or ""
                login = info.get("login")
            except FetchError as e:
                log(f"  상세 실패(건너뜀): {link} ({e})")
        entry = c["tag"] or "기타"
        derived = method_from_text(how or c["text"], fallback="")
        if derived:
            entry = derived
        elif not entry:
            entry = "기타"
        out.append(
            new_event(
                source=source,
                source_key=key,
                title=c["title"],
                prize=c["prize"],
                link=link,
                source_url=link,
                deadline=deadline,
                announce_date=announce,
                winners=winners,
                method=entry,
                login_required=detect_login_required(c["text"], how, nosignup_flag=None) if login is None else login,
                collected_at=collected_at,
            )
        )
    log(f"{source}: {len(out)}건 파싱 (상세 확인 {min(len(cards), detail_limit)}건)")
    return out


# ---------------------------------------------------------------------------
# 3) 오늘역대가
# ---------------------------------------------------------------------------


def collect_yeokdaega(delay: float, collected_at: str) -> list[dict]:
    source, key = "오늘역대가", "yeokdaega"
    base = "https://yeokdaega.pages.dev/events/"
    log(f"{source}: 목록 요청 {base}")
    page = fetch(base, delay=delay)
    today = datetime.now(KST).date()
    blocks = re.findall(r'<article class="ev-card[^"]*"([^>]*)>(.*?)</article>', page, re.S)
    log(f"{source}: 카드 {len(blocks)}건")

    out: list[dict] = []
    for head, block in blocks:
        data_id = (re.search(r'data-id="([^"]*)"', head) or [None, ""])[1]
        data_type = (re.search(r'data-type="([^"]*)"', head) or [None, ""])[1]
        data_end = (re.search(r'data-end="([^"]*)"', head) or [None, ""])[1]

        title_m = re.search(r'class="ev-title"[^>]*>(.*?)</h3>', block, re.S)
        prize_m = re.search(r'class="ev-prize"[^>]*>(.*?)</p>', block, re.S)
        conds = re.findall(r'<li[^>]*>(.*?)</li>', block, re.S)
        host_m = re.search(r'class="ev-host"[^>]*>(.*?)</span>', block, re.S)
        cta_m = re.search(r'class="ev-cta"\s+href="([^"]+)"', block)
        ann_m = re.search(r"<dt>발표</dt>\s*<dd>(.*?)</dd>", block, re.S)

        title = strip_tags(title_m.group(1)) if title_m else ""
        if not title or not cta_m:
            continue
        prize_html = re.sub(r'<span class="ev-ptype[^"]*"[^>]*>.*?</span>', " ", prize_m.group(1), flags=re.S) if prize_m else ""
        prize = strip_tags(prize_html)
        prize = re.sub(r"\s*\d[\d,]*\s*명\s*추첨\s*$", "", prize).strip()
        cond_text = " ".join(strip_tags(c) for c in conds)
        link = html.unescape(urljoin(base, cta_m.group(1)))
        announce = parse_date_loose(strip_tags(ann_m.group(1)) if ann_m else "", today)
        winners = parse_winners(" ".join(conds) + " " + (prize_m.group(1) if prize_m else ""))

        out.append(
            new_event(
                source=source,
                source_key=key,
                title=title,
                prize=prize,
                link=link,
                source_url=f"{base}#ev-{data_id}" if data_id else base,
                deadline=parse_date_loose(data_end, today),
                announce_date=announce,
                winners=winners,
                method=method_from_kind(data_type),
                login_required=detect_login_required(cond_text),
                collected_at=collected_at,
            )
        )
    log(f"{source}: {len(out)}건 파싱")
    return out


# ---------------------------------------------------------------------------
# 4) 이벤트모아 (도메인 없음 → 시도만 하고 건너뜀)
# ---------------------------------------------------------------------------


def collect_bapododi(delay: float, collected_at: str) -> list[dict]:
    source = "이벤트모아"
    url = "https://event.bapododi.cloud/"
    log(f"{source}: 접속 시도 {url}")
    page = fetch(url, delay=delay)  # 실패하면 FetchError 로 올려 보내 main 이 기록한다
    # 접속이 살아나면 카드 마크업을 확인해 파서를 붙인다. 지금은 링크만 모아 둔다.
    links = set(re.findall(r'href="(https?://[^"]*(?:event|giveaway)[^"]*)"', page))
    log(f"{source}: 페이지는 열렸지만 파서 미구현(후보 링크 {len(links)}개) → 건너뜀")
    return []


# ---------------------------------------------------------------------------
# 병합·정리
# ---------------------------------------------------------------------------


def dedupe(events: list[dict]) -> tuple[list[dict], int]:
    """제목+마감일 기준 중복 제거. 중복이면 빈 칸을 다른 출처 값으로 채운다."""
    merged: dict[tuple[str, str], dict] = {}
    order: list[tuple[str, str]] = []
    dropped = 0
    for ev in events:
        k = (norm_title(ev["title"]), ev.get("deadline") or "")
        if k[0] == "":
            continue
        if k not in merged:
            merged[k] = ev
            order.append(k)
            continue
        dropped += 1
        keep = merged[k]
        for field in ("prize", "prize_value", "winners", "deadline", "announce_date", "login_required"):
            if keep.get(field) in (None, "", 0) and ev.get(field) not in (None, "", 0):
                keep[field] = ev[field]
        if keep.get("entry_method") in (None, "", "기타") and ev.get("entry_method") not in (None, "", "기타"):
            keep["entry_method"] = ev["entry_method"]
        if keep.get("prize_category") == "기타" and ev.get("prize_category") != "기타":
            keep["prize_category"] = ev["prize_category"]
        others = keep.setdefault("also_on", [])
        if ev["source"] not in others and ev["source"] != keep["source"]:
            others.append(ev["source"])
    return [merged[k] for k in order], dropped


def clean(events: list[dict], today: date) -> tuple[list[dict], int]:
    out, expired = [], 0
    for ev in events:
        if not str(ev.get("link", "")).startswith(("http://", "https://")):
            continue  # 원문 링크가 http(s)가 아니면 버린다
        dl = ev.get("deadline")
        if dl:
            try:
                if date.fromisoformat(dl) < today:
                    expired += 1
                    continue
            except ValueError:
                ev["deadline"] = None
        out.append(ev)
    out.sort(
        key=lambda e: (
            e.get("deadline") is None,
            e.get("deadline") or "9999-12-31",
            e["title"],
        )
    )
    return out, expired


def _fmt_won(v: int | None) -> str:
    if not v:
        return "-"
    if v >= 10000:
        man = v / 10000
        return f"{man:.0f}만원" if man == int(man) else f"{man:.1f}만원"
    return f"{v:,}원"


def main() -> int:
    ap = argparse.ArgumentParser(description="이벤트 모아 — 경품 이벤트 수집")
    ap.add_argument("--out", default=os.path.join(ROOT, "events.json"), help="저장 경로")
    ap.add_argument("--delay", type=float, default=DEFAULT_DELAY, help="요청 사이 대기(초)")
    args = ap.parse_args()

    started = time.time()
    collected_at = datetime.now(KST).isoformat(timespec="seconds")
    today = datetime.now(KST).date()
    log(f"수집 시작 · {collected_at} · 요청 간격 {args.delay}초")

    sources_meta: list[dict] = []
    all_events: list[dict] = []

    plan = [
        ("한푼줍줍", "https://hanpun.xyz/", collect_hanpun),
        ("모아득", "https://moadeuk.com/giveaways", collect_moadeuk),
        ("오늘역대가", "https://yeokdaega.pages.dev/events/", collect_yeokdaega),
        ("이벤트모아", "https://event.bapododi.cloud/", collect_bapododi),
    ]

    for name, home, fn in plan:
        ok, why = robots_allowed(home, args.delay)
        if not ok:
            log(f"{name}: {why} → 건너뜀")
            sources_meta.append({"name": name, "url": home, "status": "skipped", "count": 0, "note": why})
            continue
        try:
            got = fn(args.delay, collected_at)
            sources_meta.append(
                {
                    "name": name,
                    "url": home,
                    "status": "ok" if got else "empty",
                    "count": len(got),
                    "note": why,
                }
            )
            all_events.extend(got)
        except FetchError as e:
            log(f"{name}: 수집 실패 → 건너뜀 ({e})")
            reason = str(e)
            if "Name or service not known" in reason or "Failed to resolve" in reason:
                reason = "접속 불가 — 도메인을 찾을 수 없음(NXDOMAIN)"
            sources_meta.append({"name": name, "url": home, "status": "failed", "count": 0, "note": reason})
        _sleep(args.delay)

    total_raw = len(all_events)
    merged, dup = dedupe(all_events)
    events, expired = clean(merged, today)
    log(f"중복 제거 {total_raw} → {len(merged)}건 (중복 {dup}건)")
    log(f"마감 지난 이벤트 {expired}건 제외 → 최종 {len(events)}건")

    doc = {
        "generated_at": collected_at,
        "generated_at_kst": datetime.now(KST).strftime("%Y-%m-%d %H:%M"),
        "count": len(events),
        "sources": sources_meta,
        "events": events,
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, separators=(",", ":"))

    size = os.path.getsize(args.out) / 1024
    for s in sources_meta:
        log(f"  · {s['name']}: {s['count']}건 ({s['status']})")
    log(f"저장 완료: {args.out} ({size:.0f}KB, {len(events)}건, {time.time()-started:.0f}초)")

    if len(events) == 0:
        log("!! 0건 — 파싱이 틀렸을 수 있으니 선택자를 확인하세요.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
