/* ══════════════════════════════════════════════════════════════════════════
   구글플레이 평점 팝업 (pkl-rate.js)  — 급똥 · 산타박스 · 고기없소 · 사건파일 공통
   ──────────────────────────────────────────────────────────────────────────
   ▶ 출시할 때 채우는 곳: 바로 아래 PLAY_PACKAGE 한 줄뿐.
     플레이 콘솔에 등록한 패키지명을 그대로 넣는다.   예) 'com.kiyoung.geupddong'
     값이 비어 있으면(지금 상태) 팝업은 절대 뜨지 않고 화면에도 아무 변화가 없다.
   ──────────────────────────────────────────────────────────────────────────
   동작
     · 앱을 처음 실행한 날을 기기에 기록한다.
     · 첫 실행일과 다른 날짜에 앱을 처음 열면(= 두 번째로 여는 날) 팝업이 1회 뜬다.
     · 「별점 남기기」 → 플레이 스토어로 보내고 다시는 묻지 않는다.
     · 「다음에요」     → 30일 뒤에 한 번 더, 그 뒤로는 묻지 않는다.
     · 묻는 것은 하루에 한 번, 모두 두 번까지 — 답하지 않고 앱을 닫아도 마찬가지다.
   점검용
     주소 끝에 ?rate=preview 를 붙이면 날짜 규칙을 무시하고 팝업 모양을 바로 볼 수 있다
     (이때는 아무것도 저장하지 않는다. 패키지명이 비어 있으면 이 점검 모드도 뜨지 않는다).
   ══════════════════════════════════════════════════════════════════════════ */

const PLAY_PACKAGE = '';        // ← 출시 후 채운다. 비어 있으면 팝업은 뜨지 않는다.
const PLAY_APP_NAME = '산타박스';   // 팝업 문구에 쓰는 앱 이름

(function () {
  'use strict';

  const KEY = 'pkl-rate-v1';      // 기기에 남기는 기록
  const SNOOZE_DAYS = 30;         // 「다음에요」를 누르면 이만큼 뒤에 한 번 더
  const MAX_PROMPTS = 2;          // 아무리 미뤄도 이 횟수를 넘겨 묻지 않는다
  const SHOW_DELAY_MS = 1600;     // 앱 화면이 뜨고 살짝 뒤에 띄운다
  const PREVIEW = /[?&]rate=preview(?:[&#]|$)/.test(location.search);

  // 이 파일이 놓인 폴더 (아이콘 경로를 앱 폴더 기준으로 잡기 위해서)
  const ASSET_BASE = (function () {
    try {
      var s = document.currentScript && document.currentScript.src;
      if (s) return s.replace(/[^/]*$/, '');
    } catch (e) { /* 아래 기본값 */ }
    return document.baseURI || location.href;
  })();

  /* ── 날짜: 기기 시간대 기준 YYYY-MM-DD ── */
  function dayKey(date) {
    var d = date instanceof Date ? date : new Date();
    var p = function (n) { return n < 10 ? '0' + n : '' + n; };
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
  }
  function addDays(key, days) {
    var a = key.split('-');
    return dayKey(new Date(Number(a[0]), Number(a[1]) - 1, Number(a[2]) + days));
  }

  /* ── 기록 읽기/쓰기 (막혀 있으면 null) ── */
  function load() {
    try {
      var raw = localStorage.getItem(KEY);
      var v = raw ? JSON.parse(raw) : {};
      return v && typeof v === 'object' ? v : {};
    } catch (e) { return null; }
  }
  function save(state) {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* 저장이 막히면 다음 실행에 */ }
  }

  /* ── 띄울지 말지: 규칙만 따로 모아 둔 함수 ── */
  function shouldShow(state, today) {
    if (!state || state.done) return false;                                // 이미 답했다
    if (!Array.isArray(state.days) || state.days.length < 2) return false; // 아직 첫날뿐
    if (state.lastPromptDay === today) return false;                       // 오늘 이미 물었다
    if (state.snoozeUntil && today < state.snoozeUntil) return false;      // 「다음에요」 기간
    if ((state.prompts || 0) >= MAX_PROMPTS) return false;                 // 충분히 물었다
    return true;
  }

  /* ── '급똥이 / 산타박스가' 처럼 받침에 맞춰 조사 붙이기 ── */
  function withSubject(name) {
    if (!name) return '';
    var c = name.charCodeAt(name.length - 1);
    if (c >= 0xAC00 && c <= 0xD7A3) return name + ((c - 0xAC00) % 28 ? '이' : '가');
    return name + '이';
  }

  /* ── 팝업 모양 ── */
  var CSS = [
    '.pklrate-root{position:fixed;inset:0;z-index:2147483000;display:flex;align-items:center;justify-content:center;',
    'padding:24px;background:rgba(15,23,42,.55);-webkit-backdrop-filter:blur(3px);backdrop-filter:blur(3px);',
    "font-family:-apple-system,BlinkMacSystemFont,'Noto Sans KR','Malgun Gothic',system-ui,sans-serif;",
    'opacity:0;transition:opacity .22s ease;box-sizing:border-box;-webkit-tap-highlight-color:transparent}',
    '.pklrate-root.pklrate-on{opacity:1}',
    '.pklrate-card{width:100%;max-width:330px;background:#fff;border-radius:22px;padding:24px 20px 16px;',
    'box-shadow:0 20px 60px rgba(2,6,23,.38);text-align:center;box-sizing:border-box;',
    'transform:translateY(14px) scale(.96);transition:transform .26s cubic-bezier(.22,1,.36,1)}',
    '.pklrate-root.pklrate-on .pklrate-card{transform:none}',
    '.pklrate-icon{width:64px;height:64px;border-radius:16px;object-fit:cover;display:block;margin:0 auto 12px;',
    'box-shadow:0 6px 16px rgba(15,23,42,.16)}',
    '.pklrate-stars{font-size:19px;letter-spacing:3px;color:#f59e0b;line-height:1;margin-bottom:10px}',
    '.pklrate-title{margin:0 0 6px;font-size:17.5px;font-weight:800;color:#0f172a;line-height:1.35;letter-spacing:-.3px}',
    '.pklrate-desc{margin:0 0 18px;font-size:13.5px;font-weight:500;color:#64748b;line-height:1.5}',
    '.pklrate-btn{display:block;width:100%;border:0;border-radius:14px;padding:14px 12px;font-size:15px;',
    'font-weight:800;font-family:inherit;cursor:pointer;-webkit-tap-highlight-color:transparent}',
    '.pklrate-yes{background:#0f172a;color:#fff;margin-bottom:8px}',
    '.pklrate-yes:active{transform:scale(.985)}',
    '.pklrate-no{background:#f1f5f9;color:#475569}',
    '.pklrate-foot{margin:10px 0 0;font-size:11px;color:#94a3b8;font-weight:600}',
    '@media (prefers-reduced-motion:reduce){.pklrate-root,.pklrate-card{transition:none}}'
  ].join('');

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text) n.textContent = text;
    return n;
  }

  /* ── 스토어 열기: market:// 먼저, 안 열리면 웹으로 ── */
  function openStore() {
    var pkg = encodeURIComponent(PLAY_PACKAGE);
    var web = 'https://play.google.com/store/apps/details?id=' + pkg;
    var market = 'market://details?id=' + pkg;
    var started = Date.now();
    try { location.href = market; } catch (e) { /* 아래 폴백이 처리 */ }
    setTimeout(function () {
      // 1.2초가 지나도 화면이 그대로면 마켓이 없는 기기/브라우저 → 플레이 웹 페이지
      if (document.visibilityState === 'visible' && Date.now() - started < 2500) {
        try {
          var w = window.open(web, '_blank', 'noopener');
          if (!w) location.href = web;
        } catch (e2) { location.href = web; }
      }
    }, 1200);
  }

  function show(state, today, isPreview) {
    // 띄운 것 자체를 기록한다 — 답하지 않고 앱을 닫아도 하루에 한 번, 모두 두 번까지만 묻는다
    if (!isPreview && state) {
      state.prompts = (state.prompts || 0) + 1;
      state.lastPromptDay = today;
      save(state);
    }

    var style = el('style');
    style.textContent = CSS;
    (document.head || document.documentElement).appendChild(style);

    var root = el('div', 'pklrate-root');
    root.setAttribute('role', 'dialog');
    root.setAttribute('aria-modal', 'true');
    root.setAttribute('aria-label', withSubject(PLAY_APP_NAME) + ' 평점 남기기');

    var card = el('div', 'pklrate-card');

    var icon = el('img', 'pklrate-icon');
    icon.alt = '';
    icon.setAttribute('aria-hidden', 'true');
    icon.src = ASSET_BASE + 'icon-192.png';
    icon.addEventListener('error', function () { icon.style.display = 'none'; });
    card.appendChild(icon);

    var stars = el('div', 'pklrate-stars', '★★★★★');
    stars.setAttribute('aria-hidden', 'true');
    card.appendChild(stars);

    var title = el('h2', 'pklrate-title', withSubject(PLAY_APP_NAME) + ' 마음에 드시나요?');
    card.appendChild(title);
    card.appendChild(el('p', 'pklrate-desc', '구글플레이에서 평점을 남겨 주세요!'));

    var yes = el('button', 'pklrate-btn pklrate-yes', '별점 남기기');
    yes.type = 'button';
    yes.addEventListener('click', function () {
      finish('done');
      openStore();
    });
    card.appendChild(yes);

    var no = el('button', 'pklrate-btn pklrate-no', '다음에요');
    no.type = 'button';
    no.addEventListener('click', function () { finish('later'); });
    card.appendChild(no);

    if (isPreview) card.appendChild(el('p', 'pklrate-foot', '점검용 미리보기 (?rate=preview)'));

    root.appendChild(card);

    function finish(how) {
      if (!isPreview && state) {
        state.lastPromptDay = today;
        if (how === 'done' || (state.prompts || 0) >= MAX_PROMPTS) {
          state.done = true;
        } else {
          state.snoozeUntil = addDays(today, SNOOZE_DAYS);
        }
        save(state);
      }
      close();
    }

    function close() {
      root.classList.remove('pklrate-on');
      document.removeEventListener('keydown', onKey);
      setTimeout(function () { if (root.parentNode) root.parentNode.removeChild(root); }, 240);
    }

    function onKey(e) { if (e.key === 'Escape') finish('later'); }

    // 배경을 눌러도 닫힌다 (= 「다음에요」와 같게 처리)
    root.addEventListener('click', function (e) { if (e.target === root) finish('later'); });
    document.addEventListener('keydown', onKey);

    document.body.appendChild(root);
    // 한 프레임 뒤에 켜야 전환 애니메이션이 보인다
    requestAnimationFrame(function () { root.classList.add('pklrate-on'); });
  }

  /* ── 시작 ── */
  function init() {
    if (PREVIEW) {
      if (!PLAY_PACKAGE) return;      // 패키지명이 없으면 점검 모드도 뜨지 않는다
      show(null, dayKey(), true);
      return;
    }
    if (!PLAY_PACKAGE) return;        // ← 지금은 여기서 끝: 화면에 아무 변화 없음

    var state = load();
    if (!state) return;               // 기록이 막히는 환경(사생활 보호 모드 등)에서는 묻지 않는다

    var today = dayKey();
    if (!state.firstDay) state.firstDay = today;
    if (!Array.isArray(state.days)) state.days = [];
    if (state.days.indexOf(today) === -1) state.days.push(today);
    if (state.days.length > 120) state.days = state.days.slice(-120);

    var showNow = shouldShow(state, today);
    save(state);
    if (!showNow) return;

    setTimeout(function () {
      if (document.visibilityState === 'hidden') return; // 다른 앱에 가 있으면 다음 실행에
      show(state, today, false);
    }, SHOW_DELAY_MS);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
