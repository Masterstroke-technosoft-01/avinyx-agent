(function () {
  if (typeof window === "undefined" || window.__CIVIC_CARE_WIDGET_LOADED__) return;
  window.__CIVIC_CARE_WIDGET_LOADED__ = true;

  var scriptEl = document.currentScript;
  var scriptSrc = scriptEl && scriptEl.src ? scriptEl.src : "";
  var inferredOrigin = "";
  try {
    inferredOrigin = scriptSrc ? new URL(scriptSrc).origin : window.location.origin;
  } catch (e) {
    inferredOrigin = window.location.origin;
  }

  var baseUrl = (
    (scriptEl && scriptEl.getAttribute("data-base-url")) ||
    inferredOrigin
  ).replace(/\/+$/, "");
  var defaultTab = (scriptEl && scriptEl.getAttribute("data-tab")) || "scan";
  var widgetUrl = baseUrl + "/widget?tab=" + encodeURIComponent(defaultTab);

  var showLauncher = scriptEl && scriptEl.getAttribute("data-launcher") === "true";
  var autoOpenOnScroll = !(scriptEl && scriptEl.getAttribute("data-auto-open") === "false");
  var targetSelector =
    (scriptEl && scriptEl.getAttribute("data-target")) || "#civiccare-widget-container";
  var inlineTarget = document.querySelector(targetSelector);
  var isInlineMode = Boolean(inlineTarget);

  var host = document.createElement("div");
  host.id = "civiccare-widget-root";
  if (isInlineMode) {
    host.style.cssText = "display:block;width:100%;min-height:1px;position:relative;";
    inlineTarget.appendChild(host);
  } else {
    host.style.cssText = "position:fixed;z-index:2147483000;inset:0;pointer-events:none;";
    document.body.appendChild(host);
  }

  var shadow = host.attachShadow({ mode: "open" });

  var style = document.createElement("style");
  style.textContent = [
    ":host { all: initial; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }",
    "* { box-sizing: border-box; }",

    "@keyframes ccFloat3d {",
    "  0%, 100% { transform: translateY(0) rotateX(0deg) rotateY(0deg); }",
    "  33% { transform: translateY(-5px) rotateX(8deg) rotateY(-8deg); }",
    "  66% { transform: translateY(-2px) rotateX(-6deg) rotateY(8deg); }",
    "}",
    "@keyframes ccPulseRing {",
    "  0% { transform: scale(0.95); opacity: 0.65; }",
    "  70% { transform: scale(1.24); opacity: 0; }",
    "  100% { transform: scale(1.24); opacity: 0; }",
    "}",
    "@keyframes ccLauncherSwoop3d {",
    "  0% { transform: perspective(700px) scale(0.92) rotateX(-14deg) rotateY(-18deg) translateZ(-12px); }",
    "  35% { transform: perspective(700px) scale(1.08) rotateX(12deg) rotateY(16deg) translate3d(-4px, -10px, 24px); }",
    "  70% { transform: perspective(700px) scale(0.98) rotateX(-4deg) rotateY(-6deg) translate3d(0, -2px, 6px); }",
    "  100% { transform: perspective(700px) scale(1) rotateX(0deg) rotateY(0deg) translateZ(0); }",
    "}",
    "@keyframes ccOrbFlip {",
    "  0% { transform: translateZ(10px) rotateX(0deg) rotateY(0deg) scale(1); }",
    "  50% { transform: translateZ(26px) rotateX(180deg) rotateY(180deg) scale(1.22); }",
    "  100% { transform: translateZ(10px) rotateX(360deg) rotateY(360deg) scale(1); }",
    "}",
    "@keyframes ccOrbit3d {",
    "  0% { transform: translate(-50%, -50%) rotateX(70deg) rotateZ(0deg) scale(0.5); opacity: 0.95; }",
    "  100% { transform: translate(-50%, -50%) rotateX(70deg) rotateZ(360deg) scale(2.15); opacity: 0; }",
    "}",
    "@keyframes ccParticle3d {",
    "  0% { transform: translate3d(0, 0, 0) rotateX(0deg) rotateY(0deg) scale(1); opacity: 1; }",
    "  100% { transform: translate3d(var(--tx), var(--ty), var(--tz)) rotateX(320deg) rotateY(260deg) scale(0.2); opacity: 0; }",
    "}",

    ".cc-launcher-wrap {",
    "  position: fixed;",
    "  right: 20px;",
    "  bottom: 20px;",
    "  perspective: 700px;",
    "  pointer-events: auto;",
    "  z-index: 2147483002;",
    "}",

    ".cc-launcher {",
    "  position: relative;",
    "  display: inline-flex;",
    "  align-items: center;",
    "  gap: 10px;",
    "  padding: 12px 18px 12px 14px;",
    "  border: 1px solid rgba(255, 255, 255, 0.45);",
    "  border-radius: 9999px;",
    "  background: linear-gradient(135deg, rgba(29, 78, 216, 0.92), rgba(37, 99, 235, 0.9), rgba(79, 70, 229, 0.92));",
    "  backdrop-filter: blur(14px) saturate(160%);",
    "  -webkit-backdrop-filter: blur(14px) saturate(160%);",
    "  color: #ffffff;",
    "  font-size: 14px;",
    "  font-weight: 600;",
    "  letter-spacing: -0.01em;",
    "  cursor: pointer;",
    "  transform-style: preserve-3d;",
    "  box-shadow:",
    "    0 14px 30px -6px rgba(29, 78, 216, 0.55),",
    "    0 4px 12px rgba(15, 23, 42, 0.2),",
    "    inset 0 1px 1px rgba(255, 255, 255, 0.55),",
    "    inset 0 -3px 6px rgba(15, 23, 42, 0.25);",
    "  transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.28s ease;",
    "  animation: ccFloat3d 4.8s ease-in-out infinite;",
    "}",

    ".cc-launcher:hover {",
    "  animation-play-state: paused;",
    "  transform: translateY(-3px) scale(1.03) rotateX(6deg) rotateY(-4deg);",
    "  box-shadow:",
    "    0 20px 38px -6px rgba(29, 78, 216, 0.65),",
    "    0 6px 16px rgba(15, 23, 42, 0.22),",
    "    inset 0 1px 1px rgba(255, 255, 255, 0.65);",
    "}",

    ".cc-launcher:active {",
    "  transform: translateY(0) scale(0.95) rotateX(-6deg);",
    "}",

    ".cc-launcher.cc-clicked {",
    "  animation: ccLauncherSwoop3d 0.68s cubic-bezier(0.22, 1, 0.36, 1);",
    "}",

    ".cc-launcher.cc-clicked .cc-orb {",
    "  animation: ccOrbFlip 0.68s cubic-bezier(0.22, 1, 0.36, 1);",
    "}",

    ".cc-orbit-ring {",
    "  position: absolute;",
    "  left: 50%;",
    "  top: 50%;",
    "  width: 96px;",
    "  height: 96px;",
    "  border-radius: 9999px;",
    "  border: 2.5px solid rgba(147, 197, 253, 0.9);",
    "  box-shadow: 0 0 18px rgba(59, 130, 246, 0.7), inset 0 0 12px rgba(255, 255, 255, 0.55);",
    "  pointer-events: none;",
    "  transform-style: preserve-3d;",
    "  animation: ccOrbit3d 0.75s cubic-bezier(0.16, 1, 0.3, 1) forwards;",
    "}",

    ".cc-particle-3d {",
    "  position: absolute;",
    "  left: 50%;",
    "  top: 50%;",
    "  width: 11px;",
    "  height: 11px;",
    "  margin-left: -5.5px;",
    "  margin-top: -5.5px;",
    "  border-radius: 3px;",
    "  background: linear-gradient(135deg, #ffffff, #60a5fa 60%, #4f46e5);",
    "  border: 1px solid rgba(255, 255, 255, 0.85);",
    "  box-shadow: 0 4px 12px rgba(37, 99, 235, 0.6);",
    "  pointer-events: none;",
    "  transform-style: preserve-3d;",
    "  animation: ccParticle3d 0.72s cubic-bezier(0.16, 1, 0.3, 1) forwards;",
    "}",

    ".cc-launcher-ring {",
    "  position: absolute;",
    "  inset: -4px;",
    "  border-radius: 9999px;",
    "  border: 2px solid rgba(59, 130, 246, 0.55);",
    "  pointer-events: none;",
    "  animation: ccPulseRing 2.6s cubic-bezier(0.2, 0.7, 0.3, 1) infinite;",
    "}",

    ".cc-orb {",
    "  display: inline-flex;",
    "  align-items: center;",
    "  justify-content: center;",
    "  width: 30px;",
    "  height: 30px;",
    "  border-radius: 9999px;",
    "  background: radial-gradient(circle at 30% 25%, rgba(255, 255, 255, 0.95), rgba(219, 234, 254, 0.85) 55%, rgba(147, 197, 253, 0.7));",
    "  color: #1d4ed8;",
    "  box-shadow: 0 4px 10px rgba(15, 23, 42, 0.22), inset 0 -2px 4px rgba(29, 78, 216, 0.25);",
    "  transform: translateZ(10px);",
    "}",

    ".cc-panel {",
    "  position: fixed;",
    "  left: 50%;",
    "  top: 50%;",
    "  right: auto;",
    "  bottom: auto;",
    "  width: min(1120px, calc(100vw - 48px));",
    "  height: min(860px, calc(100dvh - 48px));",
    "  border-radius: 26px;",
    "  overflow: hidden;",
    "  pointer-events: none;",
    "  opacity: 0;",
    "  transform: perspective(1200px) translate3d(-50%, -44%, -90px) scale(0.84) rotateX(10deg) rotateY(-8deg);",
    "  transform-origin: center center;",
    "  background: rgba(248, 249, 250, 0.82);",
    "  backdrop-filter: blur(22px) saturate(170%);",
    "  -webkit-backdrop-filter: blur(22px) saturate(170%);",
    "  border: 1px solid rgba(255, 255, 255, 0.78);",
    "  box-shadow:",
    "    0 32px 72px -14px rgba(15, 23, 42, 0.38),",
    "    0 12px 32px -8px rgba(29, 78, 216, 0.32),",
    "    inset 0 1px 0 rgba(255, 255, 255, 0.9);",
    "  transition: opacity 0.32s cubic-bezier(0.16, 1, 0.3, 1), transform 0.46s cubic-bezier(0.16, 1, 0.3, 1);",
    "  z-index: 2147483001;",
    "}",

    ".cc-panel.cc-open {",
    "  opacity: 1;",
    "  pointer-events: auto;",
    "  transform: perspective(1200px) translate3d(-50%, -50%, 0) scale(1) rotateX(0deg) rotateY(0deg);",
    "}",

    ".cc-iframe {",
    "  width: 100%;",
    "  height: 100%;",
    "  border: 0;",
    "  display: block;",
    "  background: transparent;",
    "}",

    ".cc-backdrop {",
    "  display: block;",
    "  position: fixed;",
    "  inset: 0;",
    "  background: rgba(15, 23, 42, 0.42);",
    "  backdrop-filter: blur(6px);",
    "  -webkit-backdrop-filter: blur(6px);",
    "  opacity: 0;",
    "  pointer-events: none;",
    "  transition: opacity 0.28s ease;",
    "  z-index: 2147483000;",
    "}",

    ".cc-backdrop.cc-open {",
    "  opacity: 1;",
    "  pointer-events: auto;",
    "}",

    ".cc-inline-shell {",
    "  width: 100%;",
    "  max-width: 980px;",
    "  box-sizing: border-box;",
    "  height: 0;",
    "  max-height: 0;",
    "  margin: 0 auto;",
    "  opacity: 0;",
    "  overflow: hidden;",
    "  border-radius: 24px;",
    "  transform: perspective(1200px) rotateX(-10deg) translateY(14px) scale(0.98);",
    "  transform-origin: top center;",
    "  background: rgba(248, 249, 250, 0.85);",
    "  backdrop-filter: blur(20px) saturate(165%);",
    "  -webkit-backdrop-filter: blur(20px) saturate(165%);",
    "  border: 0 solid rgba(255, 255, 255, 0.78);",
    "  box-shadow: none;",
    "  transition: height 0.4s cubic-bezier(0.16, 1, 0.3, 1), max-height 0.55s cubic-bezier(0.16, 1, 0.3, 1), opacity 0.36s ease, transform 0.52s cubic-bezier(0.16, 1, 0.3, 1), margin 0.35s ease;",
    "}",

    ".cc-inline-shell.cc-open {",
    "  max-height: calc(100dvh - 120px);",
    "  height: min(var(--cc-inline-height, 560px), calc(100dvh - 120px));",
    "  margin: 12px auto 24px;",
    "  opacity: 1;",
    "  border-width: 1px;",
    "  transform: perspective(1200px) rotateX(0deg) translateY(0) scale(1);",
    "  box-shadow:",
    "    0 24px 56px -16px rgba(15, 23, 42, 0.18),",
    "    0 10px 26px -10px rgba(29, 78, 216, 0.2),",
    "    inset 0 1px 0 rgba(255, 255, 255, 0.9);",
    "}",

    "@media (max-width: 640px) {",
    "  .cc-launcher-wrap {",
    "    right: 14px;",
    "    bottom: 14px;",
    "  }",
    "  .cc-launcher {",
    "    padding: 10px 14px 10px 11px;",
    "    font-size: 13px;",
    "  }",
    "  .cc-panel {",
    "    width: calc(100vw - 16px);",
    "    height: calc(100dvh - 24px);",
    "    border-radius: 22px;",
    "  }",
    "  .cc-launcher-wrap.cc-hidden-mobile {",
    "    opacity: 0;",
    "    pointer-events: none;",
    "    transform: scale(0.85);",
    "    transition: opacity 0.2s ease, transform 0.2s ease;",
    "  }",
    "}",

    "@media (prefers-reduced-motion: reduce) {",
    "  .cc-launcher, .cc-launcher-ring, .cc-launcher.cc-clicked, .cc-launcher.cc-clicked .cc-orb, .cc-orbit-ring, .cc-particle-3d { animation: none !important; }",
    "  .cc-panel, .cc-launcher { transition: none !important; }",
    "}"
  ].join("\n");

  var backdrop = document.createElement("div");
  backdrop.className = "cc-backdrop";

  var panel = document.createElement("div");
  panel.className = isInlineMode ? "cc-inline-shell" : "cc-panel";
  panel.setAttribute("role", isInlineMode ? "region" : "dialog");
  panel.setAttribute("aria-label", "CivicCare AI Widget");

  var iframe = document.createElement("iframe");
  iframe.className = "cc-iframe";
  iframe.title = "CivicCare AI Assistant";
  iframe.setAttribute("allow", "geolocation; camera; microphone");
  iframe.setAttribute("loading", "lazy");
  panel.appendChild(iframe);

  var launcherWrap = document.createElement("div");
  launcherWrap.className = "cc-launcher-wrap";

  var launcher = document.createElement("button");
  launcher.type = "button";
  launcher.className = "cc-launcher";
  launcher.setAttribute("aria-expanded", "false");
  launcher.setAttribute("aria-label", "Open CivicCare AI Widget");
  launcher.innerHTML =
    '<span class="cc-launcher-ring" aria-hidden="true"></span>' +
    '<span class="cc-orb" aria-hidden="true">' +
      '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">' +
        '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>' +
        '<path d="m9 12 2 2 4-4"/>' +
      "</svg>" +
    "</span>" +
    '<span class="cc-label">CivicCare AI</span>';

  var burstLayer = document.createElement("div");
  burstLayer.style.cssText = "position:fixed;inset:0;pointer-events:none;z-index:2147483002;perspective:900px;";

  shadow.appendChild(style);
  if (!isInlineMode) {
    shadow.appendChild(backdrop);
  }
  shadow.appendChild(panel);
  shadow.appendChild(burstLayer);
  if (showLauncher && !isInlineMode) {
    launcherWrap.appendChild(launcher);
    shadow.appendChild(launcherWrap);
  }

  var isOpen = false;
  var hasLoadedIframe = false;
  var activeTab = defaultTab;

  function openWidget(tab) {
    if (tab && tab !== activeTab) {
      activeTab = tab;
      iframe.src = baseUrl + "/widget?tab=" + encodeURIComponent(tab);
      hasLoadedIframe = true;
    } else if (!hasLoadedIframe) {
      iframe.src = baseUrl + "/widget?tab=" + encodeURIComponent(activeTab);
      hasLoadedIframe = true;
    }
    setOpen(true);
  }

  function setOpen(next) {
    isOpen = next;
    if (isOpen && !hasLoadedIframe) {
      iframe.src = baseUrl + "/widget?tab=" + encodeURIComponent(activeTab);
      hasLoadedIframe = true;
    }
    panel.classList.toggle("cc-open", isOpen);
    backdrop.classList.toggle("cc-open", isOpen && !isInlineMode);
    launcherWrap.classList.toggle("cc-hidden-mobile", isOpen);
    launcher.setAttribute("aria-expanded", String(isOpen));
    var labelEl = launcher.querySelector(".cc-label");
    if (labelEl) {
      labelEl.textContent = isOpen ? "Close CivicCare" : "CivicCare AI";
    }
    if (isOpen && isInlineMode && !autoOpenOnScroll && inlineTarget.scrollIntoView) {
      window.setTimeout(function () {
        inlineTarget.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }, 150);
    }
  }

  window.CivicCareWidget = {
    open: function (tab, sourceEl) {
      triggerButtonClickAnimation(sourceEl);
      openWidget(tab);
    },
    close: function () {
      setOpen(false);
    },
    toggle: function (sourceEl) {
      triggerButtonClickAnimation(sourceEl);
      setOpen(!isOpen);
    }
  };

  document.addEventListener("click", function (event) {
    var trigger = event.target && event.target.closest ? event.target.closest("[data-civic-widget-open]") : null;
    if (!trigger) return;
    event.preventDefault();
    var tab = trigger.getAttribute("data-civic-tab") || undefined;
    if (isOpen && (!tab || tab === activeTab)) {
      window.CivicCareWidget.close();
    } else {
      window.CivicCareWidget.open(tab, trigger);
    }
  });

  function triggerButtonClickAnimation(sourceEl) {
    if (showLauncher) {
      launcher.classList.remove("cc-clicked");
      void launcher.offsetWidth;
      launcher.classList.add("cc-clicked");
    }

    var cx = window.innerWidth / 2;
    var cy = window.innerHeight / 2;
    if (sourceEl && sourceEl.getBoundingClientRect) {
      var rect = sourceEl.getBoundingClientRect();
      cx = rect.left + rect.width / 2;
      cy = rect.top + rect.height / 2;
    }

    var origin = document.createElement("div");
    origin.style.cssText =
      "position:fixed;left:" + cx + "px;top:" + cy + "px;width:0;height:0;pointer-events:none;transform-style:preserve-3d;";

    var orbit = document.createElement("span");
    orbit.className = "cc-orbit-ring";
    origin.appendChild(orbit);

    var vectors = [
      { tx: "-84px", ty: "-62px", tz: "38px" },
      { tx: "82px", ty: "-68px", tz: "32px" },
      { tx: "-96px", ty: "16px", tz: "44px" },
      { tx: "92px", ty: "24px", tz: "26px" },
      { tx: "-34px", ty: "-92px", tz: "54px" },
      { tx: "32px", ty: "-86px", tz: "42px" }
    ];
    vectors.forEach(function (v) {
      var p = document.createElement("span");
      p.className = "cc-particle-3d";
      p.style.setProperty("--tx", v.tx);
      p.style.setProperty("--ty", v.ty);
      p.style.setProperty("--tz", v.tz);
      origin.appendChild(p);
    });

    burstLayer.appendChild(origin);
    window.setTimeout(function () {
      if (origin.parentNode) origin.parentNode.removeChild(origin);
    }, 780);
  }

  launcher.addEventListener("click", function () {
    triggerButtonClickAnimation(launcher);
    setOpen(!isOpen);
  });

  backdrop.addEventListener("click", function () {
    setOpen(false);
  });

  window.addEventListener("message", function (event) {
    if (!event || !event.data) return;
    if (event.data.type === "civic-widget:close") {
      setOpen(false);
    } else if (
      event.data.type === "civic-widget:resize" &&
      isInlineMode &&
      typeof event.data.height === "number" &&
      event.data.height > 200
    ) {
      panel.style.setProperty("--cc-inline-height", Math.ceil(event.data.height) + "px");
    }
  });

  window.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && isOpen && !isInlineMode) {
      setOpen(false);
    }
  });

  if (isInlineMode && autoOpenOnScroll) {
    if (typeof IntersectionObserver !== "undefined") {
      var observer = new IntersectionObserver(
        function (entries) {
          for (var i = 0; i < entries.length; i++) {
            if (entries[i].isIntersecting) {
              openWidget();
              observer.disconnect();
              break;
            }
          }
        },
        { threshold: 0.05 }
      );
      observer.observe(inlineTarget);
    } else {
      openWidget();
    }
  }
})();
