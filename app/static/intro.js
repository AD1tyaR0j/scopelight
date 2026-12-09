// Intro splash: plays the animated Scopelight logo on load, then transitions smoothly into the home page.
// Clicking the logo (or pressing Escape) enters immediately. Skipped for reduced motion / webdriver / #hash.
(function () {
  var root = document.documentElement;
  var intro = document.getElementById("sl-intro");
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
    root.classList.remove("sl-intro-lock");
    intro.classList.add("is-leaving");
    intro.setAttribute("aria-hidden", "true");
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
