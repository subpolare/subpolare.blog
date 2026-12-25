function initializeImageZoom() {
    Lightense(document.querySelectorAll(".post img"), {
        time: 50,
        padding: 40,
        offset: 40,
        keyboard: true,
        cubicBezier: "cubic-bezier(.2, 0, .1, 1)",
        background: "rgba(0, 0, 0, .1)",
        zIndex: 6,
    });
}

function initializeHighlightJS() {
  if (window.hljs) {
    hljs.highlightAll?.();
    hljs.initHighlightingOnLoad?.();
  }
}

function initializePoorManEmoji() {
    let isApple = /iPad|iPhone|iPod|OS X/.test(navigator.userAgent) && !window.MSStream;
    if (!isApple) {
        document.body = twemoji.parse(document.body, { base: "https://cdn.jsdelivr.net/gh/twitter/twemoji@14.0.2/assets/" });
    }
}

function initializeExternalLinks() {
    let anchors = document.querySelectorAll("a");
    anchors.forEach(anchor => {
        if (anchor.hostname !== window.location.hostname) {
            anchor.setAttribute("target", "_blank");
            anchor.setAttribute("rel", "noopener");
        }
    });
}

function initializeAutoResizableTextareas() {
    function onTextareaInput() {
        this.style.height = 0;
        this.style.height = (this.scrollHeight) + "px";
    }

    const textareas = document.querySelectorAll("textarea");
    textareas.forEach(textarea => {
        // EasyMDE owns both the source textarea and CodeMirror's clipboard input.
        if (textarea.id === "post-editor" || textarea.closest(".EasyMDEContainer")) return;

        textarea.style.height = textarea.scrollHeight + "px";
        textarea.style.overflowY = "hidden";
        textarea.addEventListener("input", onTextareaInput, false);
    });
}

// Adapted from vas3k.club (MIT, see vendor/vas3k-club/LICENSE).
function revealInlineSpoiler(event) {
    if (event.type === "keydown" && event.key !== "Enter" && event.key !== " ") return;
    const spoiler = event.target.closest(".post span.spoiler:not(.is-revealed)");
    if (!spoiler) return;
    event.preventDefault();
    spoiler.classList.add("is-revealed");
    spoiler.removeAttribute("tabindex");
}

function initializeSpoilers(root = document) {
    root.addEventListener("click", revealInlineSpoiler);
    root.addEventListener("keydown", revealInlineSpoiler);
    const spoilers = root.querySelectorAll(".block-spoiler");
    for (let i = 0; i < spoilers.length; i++) {
        const spoiler = spoilers[i];

        if (spoiler.dataset.spoilerBound === "1") continue;
        spoiler.dataset.spoilerBound = "1";

        spoiler.addEventListener("click", function () {
            const btn = this.querySelector(".block-spoiler-button");
            const txt = this.querySelector(".block-spoiler-text");
            if (btn) btn.classList.toggle("block-spoiler-button-hidden");
            if (txt) txt.classList.toggle("block-spoiler-text-visible");
        });
    }
}

function toggleTheme(event) {
    const theme = document.documentElement.getAttribute("theme") === "dark" ? "light" : "dark";
    document.documentElement.setAttribute("theme", theme);
    localStorage.setItem("theme", theme);
    document.querySelectorAll('.theme-switcher').forEach(function (button) {
        button.setAttribute('aria-pressed', String(theme === 'dark'));
    });
}

function toggleHeaderSearch(event, targetId) {
    let searchForm = document.querySelector(targetId);
    searchForm.classList.toggle("header-search-hidden");
    searchForm.querySelector(".header-search-form-input").focus();

    event.target.classList.toggle("header-menu-full");
}

window.addEventListener("DOMContentLoaded", function() {
    console.log("Initializing js...")
    initializeImageZoom();
    initializePoorManEmoji();
    initializeSpoilers();
    initializeExternalLinks();
    initializeAutoResizableTextareas();
    initializeHighlightJS();
    console.log("Done")
});

if (window.htmx) {
    htmx.onLoad(function () {
        initializeSpoilers();
    });
}
