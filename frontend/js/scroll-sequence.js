// POWERFLOW Pinned Scroll Experience
// Integrates the 94-frame WebP animation sequence (frame_0001.webp..frame_0094.webp)
// on #scroll-energy-canvas synchronized with forward & backward page scrolling,
// while keeping the original hero smart-home image (#pinned-home-img) as fallback.

(function () {
  const STAGES = [
    {
      chapter: "01 / 04 · Grid Ingress",
      kicker: "CHAPTER 01 — GRID INGRESS",
      heading: "Electricity Enters the Home",
      body: "High-resolution minute-level meter telemetry tracks active power, reactive load, and line voltage as energy crosses into the residence.",
      scale: 1.0,
      tx: 0,
      ty: 18,
      brightness: 0.96,
      gridOffset: 0,
      auraScale: 1.0,
      auraOpacity: 0.72,
    },
    {
      chapter: "02 / 04 · Appliance Circuits",
      kicker: "CHAPTER 02 — SMART DISTRIBUTION",
      heading: "Flowing to Kitchen, Laundry & HVAC",
      body: "Dedicated sub-metering isolates major household loads—routing energy across kitchen appliances, laundry cycles, lighting, and climate control.",
      scale: 1.12,
      tx: -26,
      ty: -4,
      brightness: 1.08,
      gridOffset: -24,
      auraScale: 1.15,
      auraOpacity: 0.92,
    },
    {
      chapter: "03 / 04 · Diurnal Living",
      kicker: "CHAPTER 03 — DAILY RHYTHM",
      heading: "Demand Shifts Throughout the Day",
      body: "Morning routines, midday quiet hours, and evening surges shape distinct weekday and weekend electricity curves across every season.",
      scale: 1.18,
      tx: 24,
      ty: -12,
      brightness: 1.16,
      gridOffset: -48,
      auraScale: 1.24,
      auraOpacity: 1.0,
    },
    {
      chapter: "04 / 04 · Predictive Foresight",
      kicker: "CHAPTER 04 — MACHINE LEARNING",
      heading: "Forecasting the Next Hour",
      body: "Historical patterns feed Scikit-learn models to predict next-hour Global_active_power with measured MAE and RMSE accuracy.",
      scale: 1.05,
      tx: 0,
      ty: 0,
      brightness: 1.04,
      gridOffset: -72,
      auraScale: 1.08,
      auraOpacity: 0.85,
    },
  ];

  const section = document.getElementById("scroll-experience");
  const homeImg = document.getElementById("pinned-home-img");
  const gridLayer = document.getElementById("parallax-grid");
  const auraLayer = document.getElementById("parallax-aura");
  const canvas = document.getElementById("scroll-energy-canvas");

  if (!section || !homeImg || !canvas) return;

  const ctx = canvas.getContext("2d");
  const chapterEl = document.getElementById("sequence-chapter");
  const progressPctEl = document.getElementById("sequence-progress-pct");
  const captionEl = document.getElementById("sequence-caption");
  const kickerEl = document.getElementById("sequence-kicker");
  const headingEl = document.getElementById("sequence-heading");
  const bodyEl = document.getElementById("sequence-body");
  const modeLabelEl = document.getElementById("sequence-mode-label");
  const stepDots = Array.from(document.querySelectorAll("#sequence-steps .pf-step-dot"));

  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  let targetProgress = 0;
  let currentProgress = 0;
  let rafId = null;
  let lastStageIdx = -1;

  homeImg.style.transition = "opacity 0.35s ease";

  const frameAdapter = {
    enabled: false,
    frames: [],
    total: 0,
    loaded: 0,
    hasFirstFrame: false,
    pad: 4,
    activeIndex: 0,
  };

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function computeScrollProgress() {
    const rect = section.getBoundingClientRect();
    const scrollable = Math.max(1, section.offsetHeight - window.innerHeight);
    return Math.min(1, Math.max(0, -rect.top / scrollable));
  }

  function interpolateVisuals(progress) {
    const scaled = progress * (STAGES.length - 1);
    const idx = Math.min(STAGES.length - 2, Math.floor(scaled));
    const t = scaled - idx;
    const a = STAGES[idx];
    const b = STAGES[idx + 1];

    return {
      scale: lerp(a.scale, b.scale, t),
      tx: lerp(a.tx, b.tx, t),
      ty: lerp(a.ty, b.ty, t),
      brightness: lerp(a.brightness, b.brightness, t),
      gridOffset: lerp(a.gridOffset, b.gridOffset, t),
      auraScale: lerp(a.auraScale, b.auraScale, t),
      auraOpacity: lerp(a.auraOpacity, b.auraOpacity, t),
    };
  }

  function resizeCanvas() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    render(currentProgress);
  }

  function drawConduitPulse(points, progress, color, lineWidth) {
    if (points.length < 2) return;
    ctx.save();
    ctx.lineCap = "round";
    ctx.lineJoin = "round";

    ctx.beginPath();
    ctx.moveTo(points[0][0], points[0][1]);
    for (let i = 1; i < points.length; i++) {
      ctx.lineTo(points[i][0], points[i][1]);
    }
    ctx.strokeStyle = "rgba(34, 211, 238, 0.12)";
    ctx.lineWidth = lineWidth;
    ctx.stroke();

    const segs = points.length - 1;
    const head = progress * segs;
    const tail = Math.max(0, head - 0.9);

    const sample = (t) => {
      const clamped = Math.max(0, Math.min(segs, t));
      const idx = Math.min(segs - 1, Math.floor(clamped));
      const frac = clamped - idx;
      return [
        lerp(points[idx][0], points[idx + 1][0], frac),
        lerp(points[idx][1], points[idx + 1][1], frac),
      ];
    };

    const startPt = sample(tail);
    const endPt = sample(head);

    ctx.beginPath();
    ctx.moveTo(startPt[0], startPt[1]);
    for (let i = Math.floor(tail) + 1; i <= Math.floor(head); i++) {
      if (i > 0 && i < points.length) ctx.lineTo(points[i][0], points[i][1]);
    }
    ctx.lineTo(endPt[0], endPt[1]);
    ctx.shadowColor = color;
    ctx.shadowBlur = 16;
    ctx.strokeStyle = color;
    ctx.lineWidth = lineWidth + 0.8;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(endPt[0], endPt[1], lineWidth * 1.8, 0, Math.PI * 2);
    ctx.fillStyle = "#e0f2fe";
    ctx.fill();
    ctx.restore();
  }

  function findNearestLoadedFrame(targetIdx) {
    if (frameAdapter.frames[targetIdx]) return frameAdapter.frames[targetIdx];
    for (let offset = 1; offset < frameAdapter.total; offset++) {
      if (targetIdx - offset >= 0 && frameAdapter.frames[targetIdx - offset]) {
        return frameAdapter.frames[targetIdx - offset];
      }
      if (targetIdx + offset < frameAdapter.total && frameAdapter.frames[targetIdx + offset]) {
        return frameAdapter.frames[targetIdx + offset];
      }
    }
    return null;
  }

  function drawSequenceFrame(w, h, progress) {
    const idx = Math.min(
      frameAdapter.total - 1,
      Math.max(0, Math.round(progress * (frameAdapter.total - 1)))
    );
    frameAdapter.activeIndex = idx;

    const frameImg = findNearestLoadedFrame(idx);
    if (!frameImg) return false;

    // Fit cleanly inside viewport while preserving full smart-home framing on desktop & mobile
    const scale = Math.min(w / frameImg.width, h / frameImg.height);
    const dw = frameImg.width * scale;
    const dh = frameImg.height * scale;
    const dx = (w - dw) / 2;
    const dy = (h - dh) / 2;

    ctx.drawImage(frameImg, dx, dy, dw, dh);

    // Subtle top/bottom vignette for HUD legibility
    const vignette = ctx.createLinearGradient(0, 0, 0, h);
    vignette.addColorStop(0, "rgba(2, 4, 10, 0.55)");
    vignette.addColorStop(0.22, "rgba(2, 4, 10, 0)");
    vignette.addColorStop(0.78, "rgba(2, 4, 10, 0)");
    vignette.addColorStop(1, "rgba(2, 4, 10, 0.72)");
    ctx.fillStyle = vignette;
    ctx.fillRect(0, 0, w, h);

    if (homeImg.style.opacity !== "0") {
      homeImg.style.opacity = "0";
    }
    return true;
  }

  function drawFallbackOverlay(w, h, progress) {
    const cx = w * 0.5;
    const cy = h * 0.52;
    const sx = Math.min(w * 0.4, 480);
    const sy = Math.min(h * 0.28, 210);

    const feedLeft = [
      [cx - sx * 1.05, cy + sy * 0.85],
      [cx - sx * 0.42, cy + sy * 0.82],
      [cx - sx * 0.28, cy + sy * 0.45],
      [cx - sx * 0.28, cy - sy * 0.25],
      [cx + sx * 0.34, cy - sy * 0.44],
    ];

    const feedRight = [
      [cx + sx * 1.08, cy + sy * 0.88],
      [cx + sx * 0.46, cy + sy * 0.82],
      [cx + sx * 0.34, cy + sy * 0.44],
      [cx + sx * 0.34, cy + sy * 0.04],
      [cx - sx * 0.04, cy + sy * 0.04],
    ];

    drawConduitPulse(feedLeft, progress, "#22d3ee", 2.0);
    drawConduitPulse(feedRight, Math.min(1, progress * 1.08), "#3b82f6", 1.8);
  }

  function updateHud(progress) {
    if (progressPctEl) {
      progressPctEl.textContent = `${Math.round(progress * 100)}%`;
    }

    if (modeLabelEl && frameAdapter.enabled && frameAdapter.loaded > 0) {
      const activeStr = String(frameAdapter.activeIndex + 1).padStart(3, "0");
      const totalStr = String(frameAdapter.total).padStart(3, "0");
      modeLabelEl.textContent =
        frameAdapter.loaded >= frameAdapter.total
          ? `FRAME ${activeStr} / ${totalStr}`
          : `FRAME ${activeStr} / ${totalStr} · LOADING ${frameAdapter.loaded}/${frameAdapter.total}`;
    }

    const stageIdx = Math.min(STAGES.length - 1, Math.floor(progress * STAGES.length));
    if (stageIdx !== lastStageIdx) {
      lastStageIdx = stageIdx;
      const st = STAGES[stageIdx];
      if (captionEl) {
        captionEl.classList.add("is-updating");
        setTimeout(() => captionEl.classList.remove("is-updating"), 140);
      }
      if (chapterEl) chapterEl.textContent = st.chapter;
      if (kickerEl) kickerEl.textContent = st.kicker;
      if (headingEl) headingEl.textContent = st.heading;
      if (bodyEl) bodyEl.textContent = st.body;
      stepDots.forEach((dot, i) => dot.classList.toggle("is-active", i === stageIdx));
    }
  }

  function render(progress) {
    const rect = canvas.getBoundingClientRect();
    const w = rect.width;
    const h = rect.height;
    if (w <= 0 || h <= 0) return;

    ctx.clearRect(0, 0, w, h);

    const renderedSequence = frameAdapter.enabled && drawSequenceFrame(w, h, progress);

    if (!renderedSequence) {
      homeImg.style.opacity = "1";
      const v = interpolateVisuals(progress);
      if (!reducedMotion) {
        homeImg.style.transform = `translate3d(${v.tx.toFixed(2)}px, ${v.ty.toFixed(2)}px, 0) scale(${v.scale.toFixed(4)})`;
        homeImg.style.filter = `brightness(${v.brightness.toFixed(3)}) contrast(1.06) drop-shadow(0 0 38px rgba(34, 211, 238, 0.2))`;
      }
      drawFallbackOverlay(w, h, progress);
    }

    if (!reducedMotion) {
      const v = interpolateVisuals(progress);
      if (gridLayer) {
        gridLayer.style.transform = `translate3d(0, ${v.gridOffset.toFixed(2)}px, 0) scale(${(1 + progress * 0.08).toFixed(4)})`;
      }
      if (auraLayer) {
        auraLayer.style.transform = `scale(${v.auraScale.toFixed(4)})`;
        auraLayer.style.opacity = v.auraOpacity.toFixed(3);
      }
    }

    updateHud(progress);
  }

  function tick() {
    const diff = targetProgress - currentProgress;
    if (Math.abs(diff) > 0.002) {
      currentProgress = reducedMotion ? targetProgress : currentProgress + diff * 0.22;
      render(currentProgress);
      rafId = requestAnimationFrame(tick);
    } else {
      currentProgress = targetProgress;
      render(currentProgress);
      rafId = null;
    }
  }

  function onScroll() {
    targetProgress = computeScrollProgress();
    if (rafId === null) {
      rafId = requestAnimationFrame(tick);
    }
  }

  function initScrollRevealCards() {
    const targets = document.querySelectorAll(".pf-scroll-reveal");
    if (!("IntersectionObserver" in window) || targets.length === 0) {
      targets.forEach((el) => el.classList.add("is-visible"));
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.14 }
    );
    targets.forEach((el) => observer.observe(el));
  }

  function buildFrameUrl(basePath, index, pad, ext) {
    const normalizedBase = basePath.endsWith("/") ? `${basePath}frame_` : basePath;
    return `${normalizedBase}${String(index + 1).padStart(pad, "0")}.${ext}`;
  }

  window.PowerFlowScroll = {
    enableFrameSequence({ basePath, count, ext = "webp", pad = 4 }) {
      frameAdapter.enabled = true;
      frameAdapter.total = count;
      frameAdapter.frames = new Array(count).fill(null);
      frameAdapter.loaded = 0;
      frameAdapter.hasFirstFrame = false;
      frameAdapter.pad = pad;

      if (modeLabelEl) modeLabelEl.textContent = `PRELOADING 0 / ${count} FRAMES`;

      // Prioritize frame 0 first, then stride keyframes, then remaining frames
      const queue = [0];
      const seen = new Set([0]);
      for (let i = 8; i < count; i += 8) {
        queue.push(i);
        seen.add(i);
      }
      for (let i = 1; i < count; i++) {
        if (!seen.has(i)) queue.push(i);
      }

      let cursor = 0;
      const concurrency = 10;

      const loadNext = () => {
        if (cursor >= queue.length) return;
        const idx = queue[cursor++];
        const img = new Image();
        img.decoding = "async";
        img.onload = () => {
          frameAdapter.frames[idx] = img;
          frameAdapter.loaded += 1;
          if (idx === 0 || !frameAdapter.hasFirstFrame) {
            frameAdapter.hasFirstFrame = true;
            render(currentProgress);
          } else if (Math.abs(idx - frameAdapter.activeIndex) <= 2) {
            render(currentProgress);
          } else {
            updateHud(currentProgress);
          }
          loadNext();
        };
        img.onerror = () => {
          loadNext();
        };
        img.src = buildFrameUrl(basePath, idx, pad, ext);
      };

      for (let c = 0; c < Math.min(concurrency, queue.length); c++) {
        loadNext();
      }
    },
    getFrameState() {
      return {
        enabled: frameAdapter.enabled,
        total: frameAdapter.total,
        loaded: frameAdapter.loaded,
        activeIndex: frameAdapter.activeIndex,
      };
    },
  };

  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", resizeCanvas);
  initScrollRevealCards();
  resizeCanvas();

  window.PowerFlowScroll.enableFrameSequence({
    basePath: "/assets/frames/frame_",
    count: 94,
    ext: "webp",
    pad: 4,
  });

  onScroll();
})();
