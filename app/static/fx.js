// Motion helpers: scroll reveal and pointer-driven 3D tilt. Both are off with reduced motion.
(function () {
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // ---- scroll progress bar in the nav
  var bar = document.querySelector(".nav .progress");
  if (bar) {
    var pending = false;
    var updateProgress = function () {
      pending = false;
      var max = document.documentElement.scrollHeight - innerHeight;
      bar.style.transform = "scaleX(" + (max > 0 ? Math.min(1, scrollY / max) : 0) + ")";
    };
    var onScroll = function () {
      if (pending) return;
      pending = true;
      requestAnimationFrame(updateProgress);
    };
    addEventListener("scroll", onScroll, { passive: true });
    updateProgress();
  }

  // ---- hero spotlight that follows the pointer (the "light" in Scopelight)
  var hero = document.querySelector(".hero");
  if (hero && !reduce && matchMedia("(hover: hover)").matches) {
    hero.addEventListener("pointermove", function (e) {
      var r = hero.getBoundingClientRect();
      hero.style.setProperty("--mx", (e.clientX - r.left) + "px");
      hero.style.setProperty("--my", (e.clientY - r.top) + "px");
      hero.classList.add("lit");
    });
    hero.addEventListener("pointerleave", function () { hero.classList.remove("lit"); });
  }

  // ---- scroll reveal: elements fade/rise in as they enter the viewport
  var targets = document.querySelectorAll(
    ".section .eyebrow, .section h2, .section .lede, .section .card, .callout, .fields, .cta-band");
  if (!reduce && "IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
      });
    }, { threshold: 0.12, rootMargin: "0px 0px -40px 0px" });
    targets.forEach(function (el) {
      var sibs = el.parentElement ? Array.prototype.indexOf.call(el.parentElement.children, el) : 0;
      el.style.setProperty("--d", Math.min(sibs, 6) * 70 + "ms");
      el.classList.add("reveal");
      io.observe(el);
    });
  }

  // ---- 3D tilt with a soft glare that follows the pointer
  if (reduce || !matchMedia("(hover: hover) and (pointer: fine)").matches) return;
  function bind(el) {
    if (el._tilt) return;
    el._tilt = true;
    el.addEventListener("pointermove", function (e) {
      var r = el.getBoundingClientRect();
      var px = (e.clientX - r.left) / r.width - 0.5, py = (e.clientY - r.top) / r.height - 0.5;
      var max = parseFloat(el.dataset.tilt || "7");
      el.style.transition = "transform .08s linear";
      el.style.transform = "perspective(900px) rotateX(" + (-py * max) + "deg) rotateY(" + (px * max * 1.2) + "deg) translateZ(6px)";
      el.style.setProperty("--gx", (px + 0.5) * 100 + "%");
      el.style.setProperty("--gy", (py + 0.5) * 100 + "%");
      el.classList.add("tilting");
    });
    el.addEventListener("pointerleave", function () {
      el.style.transition = "transform .5s cubic-bezier(.2,.8,.2,1)";
      el.style.transform = "";
      el.classList.remove("tilting");
    });
  }
  function scan() { document.querySelectorAll(".tilt").forEach(bind); }
  scan();
  window.ScopelightFX = { scan: scan };
})();
