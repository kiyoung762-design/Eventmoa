/* ============================================================================
 * 피클 로그인 — 구글 계정으로 로그인하면 내 목록이 기기 사이에 이어집니다 (선택)
 * ----------------------------------------------------------------------------
 * · 로그인하지 않아도 앱의 모든 기능은 그대로 동작합니다. 로그아웃해도 이 기기에
 *   저장된 목록은 지워지지 않습니다.
 * · 로그인하면 이 기기의 목록과 클라우드(users/<uid>/<이름>)의 목록을 양방향으로
 *   합칩니다(합집합). 기기에만 있던 것은 올라가고, 클라우드에만 있던 것은 내려옵니다.
 * · 아래 설정값은 웹 앱 공개 키입니다. 실제 접근 통제는 Firestore 보안 규칙이 합니다
 *   (users/<uid>/** 는 본인만 읽고 쓰기).
 *
 * ▣ 쓰는 법 (앱마다 3줄)
 *   <script src="pkl-auth.js"></script>
 *   PKL.mount(document.getElementById("pklAuth"), { key: "앱이름", toast: toast });
 *   PKL.onUser(function (u) { if (u) 내목록_합치기(); });     // u가 null이면 로그아웃 상태
 *   PKL.pull("favorites") / PKL.put("favorites", id, data) / PKL.del("favorites", id) / PKL.putMany(...)
 * ==========================================================================*/
(function () {
  "use strict";

  var CFG = {
    apiKey: "AIzaSyCOt6SBU_DNb_3qNi0wrFjXN8BrtZAFRdg",
    authDomain: "giyeong-apps.firebaseapp.com",
    projectId: "giyeong-apps",
    storageBucket: "giyeong-apps.firebasestorage.app",
    messagingSenderId: "519286222465",
    appId: "1:519286222465:web:b43695aaeace100498a780"
  };
  // 급똥 live.js가 같은 페이지에서 10.12.2를 쓰므로 버전을 맞춘다(한 앱에 두 버전이 섞이면 안 된다).
  var VER = "10.12.2";
  var BASE = "https://www.gstatic.com/firebasejs/" + VER + "/";

  var G_ICON = '<svg width="14" height="14" viewBox="0 0 48 48" aria-hidden="true" style="flex:none">' +
    '<path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>' +
    '<path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>' +
    '<path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>' +
    '<path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>';
  var PERSON = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23888' stroke-width='1.8' stroke-linecap='round'%3E%3Ccircle cx='12' cy='9' r='3.4'/%3E%3Cpath d='M5.5 19.5a6.8 6.8 0 0 1 13 0'/%3E%3C/svg%3E";

  var sdk = null, sdkP = null, user = null, known = false, ui = null;
  var subs = [];
  var opt = { key: "pkl", toast: null };

  /* ── 작은 도우미 ─────────────────────────────────────────────────────── */
  function toast(msg) { try { if (typeof opt.toast === "function") opt.toast(msg); } catch (e) {} }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function flagKey() { return (opt.key || "pkl") + "_google"; }
  function readFlag() { try { return localStorage.getItem(flagKey()) === "1"; } catch (e) { return false; } }
  function writeFlag(on) {
    try { if (on) localStorage.setItem(flagKey(), "1"); else localStorage.removeItem(flagKey()); } catch (e) {}
  }

  /* ── Firebase SDK (로그인 버튼을 처음 누를 때 내려받는다) ───────────────── */
  function ensure() {
    if (sdkP) return sdkP;
    sdkP = Promise.all([
      import(BASE + "firebase-app.js"),
      import(BASE + "firebase-auth.js"),
      import(BASE + "firebase-firestore.js")
    ]).then(function (m) {
      var appMod = m[0], authMod = m[1], dbMod = m[2];
      var app = (appMod.getApps && appMod.getApps().length) ? appMod.getApp() : appMod.initializeApp(CFG);
      var auth = authMod.getAuth(app);
      var db = dbMod.getFirestore(app);
      authMod.onAuthStateChanged(auth, function (u) {
        user = u || null; known = true;
        writeFlag(!!u);
        paint();
        subs.forEach(function (fn) { try { fn(user); } catch (e) {} });
      });
      // 팝업이 막혀 리디렉션으로 넘어간 경우의 결과를 받아 둔다
      authMod.getRedirectResult(auth).catch(function () {});
      sdk = { app: app, auth: auth, db: db, authMod: authMod, dbMod: dbMod };
      return sdk;
    }).catch(function (e) {
      sdkP = null; sdk = null;
      throw e;
    });
    return sdkP;
  }

  /* ── 헤더 버튼 ──────────────────────────────────────────────────────── */
  function paint() {
    if (!ui) return;
    var on = !!user;
    ui.btn.style.display = on ? "none" : "inline-flex";
    ui.av.style.display = on ? "block" : "none";
    if (on) {
      if (user.photoURL) {
        ui.av.src = user.photoURL;
        ui.av.style.background = "#e9e9ee";
      } else {
        ui.av.src = PERSON;
        ui.av.style.background = "#e9e9ee no-repeat center/60%";
        ui.av.style.backgroundImage = "url(\"" + PERSON + "\")";
        ui.av.style.backgroundSize = "60%";
        ui.av.style.backgroundPosition = "center";
        ui.av.style.backgroundRepeat = "no-repeat";
      }
      ui.av.alt = (user.displayName || "내 프로필") + " · 누르면 로그아웃";
      ui.av.title = (user.displayName || "내 프로필") + " · 누르면 로그아웃";
    } else {
      ui.av.removeAttribute("src");
      ui.av.alt = "내 프로필";
      ui.av.title = "내 프로필";
    }
  }

  function mount(el, options) {
    if (options) {
      if (options.key) opt.key = options.key;
      if (options.toast) opt.toast = options.toast;
    }
    if (!el) return;
    var dark = options && options.theme === "dark";
    var iconOnly = !!(options && options.iconOnly);
    var btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("aria-label", "구글 계정으로 로그인");
    btn.title = "로그인하면 내 목록이 기기 사이에 이어져요";
    btn.innerHTML = iconOnly ? G_ICON.replace('width="14" height="14"', 'width="18" height="18"') : G_ICON + '<span>로그인</span>';
    btn.style.cssText = iconOnly
      ? "display:inline-flex;align-items:center;justify-content:center;width:40px;height:40px;padding:0;" +
        "border-radius:999px;background:" + (dark ? "rgba(255,255,255,.10)" : "#fff") + ";" +
        "border:1px solid " + (dark ? "rgba(255,255,255,.22)" : "#e2e8f0") + ";cursor:pointer;" +
        "box-shadow:0 4px 6px -1px rgba(15,23,42,.12);vertical-align:middle"
      : "display:inline-flex;align-items:center;gap:5px;height:30px;padding:0 11px 0 8px;" +
        "border-radius:999px;" + (dark
          ? "background:rgba(255,255,255,.10);border:1px solid rgba(255,255,255,.22);color:#fff;"
          : "background:#fff;border:1px solid rgba(0,0,0,.14);color:#333;box-shadow:0 1px 2px rgba(0,0,0,.06);") +
        "font:600 11.5px/1 -apple-system,BlinkMacSystemFont,\"Apple SD Gothic Neo\",\"Malgun Gothic\",system-ui,sans-serif;" +
        "letter-spacing:-.2px;cursor:pointer;white-space:nowrap;vertical-align:middle";
    btn.addEventListener("click", signIn);

    var av = document.createElement("img");
    av.alt = "내 프로필";
    av.title = "내 프로필";
    av.style.cssText = "display:none;" + (iconOnly ? "width:40px;height:40px;" : "width:30px;height:30px;") +
      "border-radius:50%;object-fit:cover;border:1px solid rgba(0,0,0,.16);background:#e9e9ee;cursor:pointer;vertical-align:middle";
    av.addEventListener("click", signOut);

    el.appendChild(btn);
    el.appendChild(av);
    ui = { btn: btn, av: av };

    if (readFlag()) { ensure().catch(function () {}); }
    return { el: el };
  }

  function signIn() {
    ensure().then(function (s) {
      var provider = new s.authMod.GoogleAuthProvider();
      provider.setCustomParameters({ prompt: "select_account" });
      return s.authMod.signInWithPopup(s.auth, provider).then(function (res) {
        var n = res && res.user && res.user.displayName;
        toast(n ? (n + "님, 로그인했어요 · 내 목록이 기기 사이에 이어져요") : "로그인했어요 · 내 목록이 기기 사이에 이어져요");
      }).catch(function (err) {
        var code = (err && err.code) || "";
        if (code === "auth/popup-closed-by-user" || code === "auth/cancelled-popup-request") return; // 사용자가 닫았다
        if (/popup-blocked|operation-not-supported|web-storage-unsupported/.test(code)) {
          return s.authMod.signInWithRedirect(s.auth, provider).catch(function () { toast("로그인 창을 열 수 없어요"); });
        }
        if (code === "auth/unauthorized-domain") { toast("지금 주소에서는 로그인할 수 없어요"); return; }
        if (code === "auth/network-request-failed") { toast("인터넷 연결을 확인해 주세요"); return; }
        toast("로그인하지 못했어요");
      });
    }).catch(function () { toast("로그인 기능을 불러오지 못했어요"); });
  }

  function signOut() {
    if (!sdk) return;
    sdk.authMod.signOut(sdk.auth).then(function () {
      toast("로그아웃했어요 · 목록은 이 기기에 남아 있어요");
    }).catch(function () { toast("로그아웃하지 못했어요"); });
  }

  /* ── Firestore: users/<uid>/<이름> ─────────────────────────────────────── */
  function col(name) {
    if (!sdk) throw new Error("sdk-not-ready");
    if (!user) throw new Error("not-signed-in");
    return sdk.dbMod.collection(sdk.db, "users", user.uid, name);
  }
  function pull(name) {
    if (!user) return Promise.resolve({});
    return ensure().then(function (s) {
      return s.dbMod.getDocs(col(name)).then(function (snap) {
        var out = {};
        snap.forEach(function (d) { out[d.id] = d.data() || {}; });
        return out;
      });
    });
  }
  function put(name, id, data) {
    if (!user) return Promise.resolve();
    return ensure().then(function (s) {
      return s.dbMod.setDoc(s.dbMod.doc(col(name), String(id)), data || {}, { merge: true });
    }).catch(function () {});
  }
  function del(name, id) {
    if (!user) return Promise.resolve();
    return ensure().then(function (s) {
      return s.dbMod.deleteDoc(s.dbMod.doc(col(name), String(id)));
    }).catch(function () {});
  }
  function putMany(name, items) {
    if (!user || !items || !items.length) return Promise.resolve();
    return ensure().then(function (s) {
      var batch = s.dbMod.writeBatch(s.db);
      var c = col(name);
      items.forEach(function (it) {
        batch.set(s.dbMod.doc(c, String(it.id)), it.data || {}, { merge: true });
      });
      return batch.commit();
    }).catch(function () {});
  }

  /* ── 내 목록 시트 (즐겨찾기·찜·요청 등 앱들이 함께 쓴다) ─────────────────── */
  function sheet(build) {
    var old = document.getElementById("pklSheet");
    if (old && old.parentNode) old.parentNode.removeChild(old);

    var wrap = document.createElement("div");
    wrap.id = "pklSheet";
    wrap.style.cssText = "position:fixed;inset:0;z-index:2147483000;display:flex;align-items:flex-end;" +
      "justify-content:center;background:rgba(0,0,0,.45)";
    wrap.innerHTML =
      '<div style="background:#fff;width:100%;max-width:520px;border-radius:20px 20px 0 0;max-height:80vh;' +
        'display:flex;flex-direction:column;overflow:hidden;box-shadow:0 -10px 34px rgba(0,0,0,.28)">' +
        '<div style="padding:13px 14px 11px;border-bottom:1px solid #eee;display:flex;align-items:center;gap:7px">' +
          '<b data-t style="font-size:15px;color:#111;font-weight:800"></b>' +
          '<span data-s style="font-size:11px;color:#8a8a92;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap"></span>' +
          '<span style="flex:1"></span>' +
          '<button type="button" data-x aria-label="닫기" style="width:28px;height:28px;border-radius:50%;' +
            'background:#f2f2f5;border:0;color:#666;font-size:13px;cursor:pointer;line-height:1">✕</button>' +
        '</div>' +
        '<div data-body style="overflow-y:auto;padding:4px 8px calc(14px + env(safe-area-inset-bottom))"></div>' +
      '</div>';

    var body = wrap.querySelector("[data-body]");
    var titleEl = wrap.querySelector("[data-t]");
    var subEl = wrap.querySelector("[data-s]");

    function close() { if (wrap.parentNode) wrap.parentNode.removeChild(wrap); }
    wrap.addEventListener("click", function (e) { if (e.target === wrap) close(); });
    wrap.querySelector("[data-x]").addEventListener("click", close);

    function render() {
      var o = build() || {};
      titleEl.textContent = o.title || "내 목록";
      subEl.textContent = o.subtitle || "";
      var items = o.items || [];
      body.innerHTML = "";
      if (!items.length) {
        var empty = document.createElement("div");
        empty.style.cssText = "padding:26px 14px 22px;text-align:center;color:#8d8d96;font-size:12.5px;" +
          "font-weight:600;line-height:1.6;white-space:pre-line";
        empty.textContent = o.empty || "아직 담은 것이 없어요.";
        body.appendChild(empty);
        return;
      }
      items.forEach(function (it) {
        var row = document.createElement("div");
        row.style.cssText = "display:flex;align-items:center;gap:8px;padding:10px 6px;border-bottom:1px solid #f5f5f7";
        var txt = document.createElement("div");
        txt.style.cssText = "flex:1;min-width:0";
        txt.innerHTML = '<div style="font-size:13px;font-weight:800;color:#1b1b1f;overflow:hidden;' +
          'text-overflow:ellipsis;white-space:nowrap">' + esc(it.title) + "</div>" +
          (it.sub ? '<div style="font-size:11px;font-weight:600;color:#8a8a92;overflow:hidden;' +
            'text-overflow:ellipsis;white-space:nowrap;margin-top:2px">' + esc(it.sub) + "</div>" : "");
        row.appendChild(txt);

        if (typeof it.onOpen === "function") {
          var open = document.createElement("button");
          open.type = "button";
          open.textContent = it.openLabel || "보기";
          open.style.cssText = "flex:none;padding:6px 10px;border-radius:9px;border:0;cursor:pointer;" +
            "background:" + (o.accent || "#2f6fed") + ";color:#fff;font-size:11px;font-weight:800";
          open.addEventListener("click", function () { try { it.onOpen(it); } catch (e) {} close(); });
          row.appendChild(open);
        }
        if (typeof it.onRemove === "function") {
          var rm = document.createElement("button");
          rm.type = "button";
          rm.textContent = it.removeLabel || "빼기";
          rm.style.cssText = "flex:none;padding:6px 9px;border-radius:9px;border:1px solid #e6e6ea;" +
            "cursor:pointer;background:#fff;color:#8a8a92;font-size:11px;font-weight:800";
          rm.addEventListener("click", function () {
            try { it.onRemove(it); } catch (e) {}
            setTimeout(render, 60);
          });
          row.appendChild(rm);
        }
        body.appendChild(row);
      });
    }

    render();
    document.body.appendChild(wrap);
    return { refresh: render, close: close };
  }

  /* ── 공개 API ───────────────────────────────────────────────────────── */
  window.PKL = {
    mount: mount,
    signIn: signIn,
    signOut: signOut,
    user: function () { return user; },
    ready: function () { return ensure(); },
    onUser: function (fn) {
      if (typeof fn !== "function") return;
      subs.push(fn);
      if (known) { try { fn(user); } catch (e) {} }
    },
    pull: pull,
    put: put,
    del: del,
    putMany: putMany,
    sheet: sheet
  };
})();
