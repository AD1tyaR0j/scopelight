// Intro splash: plays the animated Scopelight logo on load, then transitions to login/guest gate (if needed) or into the page.
// Clicking the logo (or pressing Escape) proceeds immediately. Skipped when returning from within the app or with reduced motion.
(function () {
  var root = document.documentElement;
  var intro = document.getElementById("sl-intro");
  var isLanding = Boolean(document.querySelector(".ch"));
  var A = window.ScopelightAccount;

  function hasAccess() {
    if (A && A.hasAccess) return A.hasAccess();
    try {
      return Boolean(localStorage.getItem("scopelight-session") || sessionStorage.getItem("sl_guest") === "1");
    } catch (e) {
      return false;
    }
  }

  function needsAuth() {
    if (hasAccess()) return false;
    // Direct share, answer, sample or demo links into /app bypass the intro gate cleanly.
    if (!isLanding && (location.search || location.hash)) return false;
    return isLanding || location.pathname === "/app";
  }

  function markNav(selector, key) {
    document.addEventListener("click", function (e) {
      if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
      var link = e.target && e.target.closest ? e.target.closest(selector) : null;
      if (!link) return;
      try { sessionStorage.setItem(key, "1"); } catch (err) {}
    });
  }

  // Keep transitions between / and /app seamless in the same tab without replaying the intro.
  if (isLanding) markNav('a[href^="/app"]', "sl_from_home");
  else markNav('a[href="/"], a[href^="/#"]', "sl_to_home");

  function authUrl() {
    var next = isLanding ? (location.pathname + location.search + location.hash) : "/";
    return "/login?next=" + encodeURIComponent(next);
  }

  if (!intro || root.classList.contains("sl-no-intro")) {
    if (needsAuth()) {
      location.replace(authUrl());
      return;
    }
    root.classList.remove("sl-intro-lock");
    if (intro) intro.remove();
    return;
  }

  var done = false;
  var timer = 0;

  function enterHome() {
    if (done) return;
    done = true;
    clearTimeout(timer);
    if (needsAuth()) {
      // Fade only the inner content while the paper/chalkboard layer stays opaque until /login paints.
      intro.classList.add("to-auth");
      intro.setAttribute("aria-hidden", "true");
      var url = authUrl();
      setTimeout(function () { location.replace(url); }, 220);
      return;
    }
    if (isLanding && !location.hash) {
      window.scrollTo(0, 0);
    }
    root.classList.remove("sl-intro-lock");
    intro.classList.add("is-leaving");
    intro.setAttribute("aria-hidden", "true");
    if (isLanding && location.hash) {
      var target = document.querySelector(location.hash);
      if (target) target.scrollIntoView();
    }
    setTimeout(function () {
      if (intro.parentNode) intro.parentNode.removeChild(intro);
    }, 660);
  }

  var enterBtn = document.getElementById("sl-intro-enter");
  if (enterBtn) enterBtn.addEventListener("click", enterHome);

  document.addEventListener("keydown", function onKey(e) {
    if (e.key === "Escape") {
      document.removeEventListener("keydown", onKey);
      enterHome();
    }
  });

  // Auto-transition after the logo animation finishes (failsafe keeps page accessible)
  timer = setTimeout(enterHome, 2850);
})();
