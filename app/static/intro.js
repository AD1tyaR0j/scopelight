// Intro splash: plays the animated Scopelight logo on load, then transitions smoothly into the page.
// Clicking the logo (or pressing Escape) enters immediately. Skipped when prefers-reduced-motion is set.
(function () {
  var root = document.documentElement;
  var intro = document.getElementById("sl-intro");
  var isLanding = Boolean(document.querySelector(".ch"));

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

  if (!intro || root.classList.contains("sl-no-intro")) {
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
