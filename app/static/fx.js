// Motion helpers: nav scroll progress and pointer-driven 3D tilt (off with reduced motion).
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
