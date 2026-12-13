# 산타박스 (프로토타입)

> 2026-12-13 앱 이름을 「이벤트 모아」에서 **「산타박스」**로 바꿨습니다. 저장소 이름(`Eventmoa`)과
> localStorage 키(`eventmoa.saved.v1` 등)는 기존 사용자의 응모함을 지키기 위해 그대로 두었습니다.
> 아래 수집 대상 표의 `이벤트모아`는 앱 이름이 아니라 수집해 오는 **출처 사이트** 이름입니다.

오늘 응모할 수 있는 경품 이벤트를 **마감 임박순**으로 모아 보여 주는 웹앱입니다.
한푼줍줍·모아득·오늘역대가에 흩어진 목록을 하루 두 번 모아 `events.json` 하나로 만들고,
앱은 그 파일만 읽습니다. 서버도, 데이터베이스도, 회원가입도 없습니다.

## 화면

| 탭 | 내용 |
| --- | --- |
| 오늘의 이벤트 | 목록 맨 위 **🤖 자동응모** 버튼 — 비서가 대신 응모하는 대상(로그인 없이 퀴즈·투표·설문)만 모아 보기. 그 아래 카드는 마감 임박순 |
| 필터 | 경품 종류 · 응모 방식 · 로그인 없이 응모 가능한 것만 |
| 내 응모함 | 담은 이벤트, 응모 완료 체크, 발표일과 남은 날, 당첨/낙첨 기록 (기기 localStorage에만 저장) |

## 자동 응모 대상 (`auto_enterable`)

앱 자체는 응모를 제출하지 않습니다. 실제 응모는 비서의 매일 아침 자동 응모 작업이 하고,
앱은 그 대상만 골라 볼 수 있게 표시합니다. `scripts/collect.py` 가 이벤트마다
`auto_enterable` (true/false) 을 계산해 `events.json` 에 싣습니다.

- 로그인이 필요 없다고 **확인된** 이벤트만 (`login_required: false`)
- 응모 방식이 퀴즈·투표·설문·폼 작성처럼 정답이나 선택으로 끝나는 객관식 계열
  (댓글·SNS 인증·체험단·방문·구매·출석체크·앱테크는 제외)
- 제목·경품에 댓글·인스타·팔로우·방문·배달지 같은 참여 조건이 붙은 것은 제외
- `flags: ["mismatch"]` (원문 확인 필요) 이벤트는 제외

경품 금액·당첨 인원·마감까지 남은 시간은 날마다 달라지므로 필드에 넣지 않고,
비서가 응모할 때 그날 조건으로 다시 고릅니다.

## 파일

```
index.html                     앱 (순정 HTML/CSS/JS, 프레임워크 없음)
manifest.json / sw.js / icon-*.png   PWA 설치·오프라인
privacy.html                   개인정보처리방침
events.json                    수집 결과 (앱이 읽는 데이터)
scripts/collect.py             수집 스크립트 (표준 라이브러리 + requests 선택)
.github/workflows/collect.yml  매일 0시·12시(KST) 수집·커밋
design/icon-source.png         아이콘 원본 그림
```

## 로컬에서 보기

`events.json` 을 `fetch` 로 읽기 때문에 파일을 더블클릭(`file://`)하면 목록이 비어 보입니다.
폴더에서 간단한 서버를 띄워 여세요.

```bash
cd eventmoa
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000
```

## 데이터 다시 모으기

```bash
python3 scripts/collect.py            # events.json 새로 만들기 (요청 간격 2초)
python3 scripts/collect.py --delay 3  # 더 천천히
```

- 수집 전 각 사이트 `robots.txt` 를 확인하고, 금지된 경로는 건너뜁니다.
- User-Agent 에 봇 이름을 밝히고 요청 사이에 간격을 둡니다. **하루 두 번**만 도는 것을 전제로 만들었습니다.
- 사이트 구조가 바뀌면 해당 사이트만 0건이 되고 로그에 남습니다. 그때 선택자를 고치면 됩니다.
- 접속되지 않는 사이트는 건너뛰고 `sources` 에 상태를 남깁니다.

### 수집 대상

| 사이트 | 수집 방법 |
| --- | --- |
| 한푼줍줍 `hanpun.xyz` | 목록 페이지 안의 `window.__hp_MINE_DATA` JSON + 카드 속성(응모 방식·가입 필요·발표일) |
| 모아득 `moadeuk.com/giveaways` | 목록 2개 탭(첫 페이지 20+12건)의 카드 + 상세 페이지(응모 기간·발표일·당첨 인원). 나머지 목록은 화면에서만 불러와서(내부 API는 robots 에서 금지) 수집하지 않음 |
| 오늘역대가 `yeokdaega.pages.dev/events/` | 카드 마크업(`data-end`·`data-type`·참여 조건) |
| 이벤트모아 `event.bapododi.cloud` | 2026-12-13 기준 **도메인 없음(NXDOMAIN)** → 건너뜀 |

## 자동 갱신

`.github/workflows/collect.yml` 이 UTC 03:00·15:00(= KST 12:00·00:00)에 돌면서
`events.json` 을 새로 만들어 커밋합니다. Actions 탭에서 수동 실행도 됩니다.

## 배포

GitHub Pages 로 올리면 끝입니다.

1. 저장소 Settings → Pages → Source: `Deploy from a branch` → `main` / `/ (root)`
2. 주소: `https://<계정>.github.io/<저장소>/`

## 원칙

- 앱은 **응모를 제출하지 않습니다.** 정보를 모아 보여 주고 원문으로 보내는 데까지만 합니다.
  (대신 응모하는 것은 비서의 별도 자동 응모 작업이고, 앱은 그 대상에 '🤖 자동응모' 표시만 합니다.)
- 경품·마감일은 바뀔 수 있으므로 카드마다 원문 링크를 둡니다.
- 개인정보를 수집하지 않습니다. 자세한 내용은 [privacy.html](privacy.html).

---

🤖 AI 비서 피클과 함께 만든 앱이에요: [피클 만나보기](https://pickle.com/i/QQZYPV8XFB9W)
