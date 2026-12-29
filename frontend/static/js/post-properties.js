// Behaviours specific to the private article form. The body stays in EasyMDE.
window.initializePostProperties = function (form, editor, csrfToken, refreshPreview) {
    const find = selector => form.querySelector(selector);
    const all = selector => form.querySelectorAll(selector);
    const field = name => form.elements.namedItem(name);
    const properties = find("#properties");
    const cover = find("#cover");
    const zoom = find("#zoom");
    const address = field("slug");
    const image = field("image");
    const tone = field("social_title_color");
    const picker = find("#picker");
    const hex = find("#hex");
    const pictureUrl = find("#picture-url");
    const card = properties.querySelector(".social-art");
    const status = find("#properties-status");
    const note = status.textContent;
    let uploading = false;
    let activeCard;
    let activePhotos;
    let lastCard;
    let colors = {};
    let refreshTimer;
    let feedback;

    const glyphs = {
        bold:'M7 4h6a4 4 0 0 1 0 8H7ZM7 12h7a4 4 0 0 1 0 8H7Z',
        italic:'M10 4h9M5 20h9M15 4 9 20',
        heading:'M5 5v14M19 5v14M5 12h14',
        quote:'M4 5h5a1 1 0 0 1 1 1v6c0 4-2 6-6 7v-2.5c2-1 2.5-2.5 2.5-4H4a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Zm11 0h5a1 1 0 0 1 1 1v6c0 4-2 6-6 7v-2.5c2-1 2.5-2.5 2.5-4H15a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1Z',
        bullet:'M9 6h12M9 12h12M9 18h12M3.3 6H4M3.3 12H4M3.3 18H4',
        numbers:'M10 6h11M10 12h11M10 18h11M3 5l1.5-1v6M3 10h3M2.6 15a2 2 0 0 1 3.8 1L3 20h4',
        link:'M10 14a5 5 0 0 0 7.1 0l3.2-3.2a5 5 0 0 0-7.1-7.1L11.4 5.5M14 10a5 5 0 0 0-7.1 0l-3.2 3.2a5 5 0 0 0 7.1 7.1l1.8-1.8',
        image:'M6 3.5h12A2.5 2.5 0 0 1 20.5 6v12a2.5 2.5 0 0 1-2.5 2.5H6A2.5 2.5 0 0 1 3.5 18V6A2.5 2.5 0 0 1 6 3.5ZM20.5 16l-5-5a1.6 1.6 0 0 0-2.3 0L4 20M10 8a1.5 1.5 0 1 0-3 0 1.5 1.5 0 1 0 3 0',
        clip:'m20.6 11.6-8.5 8.5a6.05 6.05 0 1 1-8.55-8.55L12.1 3a4.05 4.05 0 1 1 5.73 5.73l-8.52 8.5a2.04 2.04 0 0 1-2.89-2.89L14 6.8',
        code:'m7 7-5 5 5 5m10-10 5 5-5 5M14 4 10 20',
        hide:'m3 3 18 18M9.6 5.4A10 10 0 0 1 12 5c6.5 0 10 7 10 7a21 21 0 0 1-3.2 4.1M6.1 6.9A18.2 18.2 0 0 0 2 12s3.5 7 10 7a11 11 0 0 0 5-1.3M10 10a2.83 2.83 0 0 0 4 4',
        eye:'M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12ZM15 12a3 3 0 1 0-6 0 3 3 0 1 0 6 0',
        split:'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM12 4v16',
        full:'M4 9V4h5m6 0h5v5M4 15v5h5m6 0h5v-5',
        sun:'M17 12a5 5 0 1 0-10 0 5 5 0 1 0 10 0M12 2v2m0 16v2M2 12h2m16 0h2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42',
        moon:'M20.5 13.4A9 9 0 0 1 10.6 3.5 9 9 0 1 0 20.5 13.4Z',
        settings:'M3 7h3m5 0h10M3 17h10m5 0h3M11 7a2.5 2.5 0 1 0-5 0 2.5 2.5 0 1 0 5 0M18 17a2.5 2.5 0 1 0-5 0 2.5 2.5 0 1 0 5 0',
        check:'m4.5 12.5 5 5 10-11',
        copy:'M10 8h9a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2ZM15.5 5V4.5A1.5 1.5 0 0 0 14 3H5a2 2 0 0 0-2 2v9a1.5 1.5 0 0 0 1.5 1.5H5',
        article:'M5 3h10l4 4v14H5Z M14 3v5h5M9 12h6M9 16h6',
        close:'m6 6 12 12M18 6 6 18',
        plus:'M5 12h14M12 5v14',
    };
    function icon(name,size=20) {
        const weight = ['bold','italic','heading'].includes(name) ? 2.7 : name==='bullet' ? 2.2 : 1.75;
        return '<svg aria-hidden="true" width="'+size+'" height="'+size+'" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="'+weight+'"><path d="'+glyphs[name]+'"/></svg>';
    }

    for (const element of all("[data-icon]")) {
        element.innerHTML = icon(element.dataset.icon);
    }
    const names = { "unordered-list": "bullet", "ordered-list": "numbers", "upload-file": "clip",
        spoiler: "hide", preview: "eye", "side-by-side": "split", fullscreen: "full" };
    for (const [action, button] of Object.entries(editor.toolbarElements)) {
        const name = names[action] || action;
        if (!glyphs[name]) continue;
        button.innerHTML = icon(name);
        button.dataset.tool = action;
        button.setAttribute("aria-label", button.title);
    }

    // Setting .value on a hidden input also updates its defaultValue.
    const originalImage = image.value;
    const originalTone = tone.value;
    const check = () => {
        if (uploading || image.value !== originalImage || tone.value !== originalTone) return true;
        return [...form.elements].some(input => {
            if (!input.name || input.type === "hidden" || input.id === "post-editor") return false;
            if (input.type === "checkbox") return input.checked !== input.defaultChecked;
            if (input.type === "select-one") return !input.selectedOptions[0]?.defaultSelected;
            return input.value !== input.defaultValue;
        });
    };
    function state() {
        const dirty = check() || form.dataset.unsaved || editor.value() !== find("#post-editor").defaultValue;
        find("#editor-state").textContent = dirty ? "Есть изменения" :
            (find("#id_is_visible").checked ? "Опубликовано" : "Черновик");
    }
    function feedbackMessage(message) {
        clearTimeout(feedback);
        status.textContent = message;
        feedback = setTimeout(() => { status.textContent = note; }, 2500);
    }
    function updateAddress() {
        const prefix = find("#address-prefix");
        prefix.textContent = prefix.dataset.host + "/" + field("type").value + "/";
        address.style.width = (address.value.length + 0.6) + "ch";
        find("#address-note").hidden = address.value === address.defaultValue;
    }
    find("#copy-address").addEventListener("click", async () => {
        const url = "https://" + find("#address-prefix").textContent + encodeURIComponent(address.value.trim()) + "/";
        try {
            await navigator.clipboard.writeText(url);
            feedbackMessage("Адрес скопирован");
        } catch {
            feedbackMessage(url);
        }
    });
    address.addEventListener("input", updateAddress);
    field("type").addEventListener("change", updateAddress);
    updateAddress();

    function growTitles() {
        for (const el of all(".headings textarea")) {
            el.style.height = "auto";
            el.style.height = el.scrollHeight + "px";
        }
    }
    for (const el of all(".headings textarea")) el.addEventListener("input", growTitles);
    window.addEventListener("resize", growTitles);
    window.addEventListener("load", growTitles);
    document.fonts.ready.then(growTitles);
    growTitles();

    function paint(choice) {
        const custom = !findTone(choice);
        find(".custom").hidden = !custom;
        for (const option of all("[data-tone]")) {
            const key = option.dataset.tone;
            option.setAttribute("aria-pressed", key === (custom ? "custom" : choice));
            if (colors[key]) option.style.setProperty("--swatch", colors[key]);
        }
        const color = colors[choice] || choice;
        if (/^#[0-9a-f]{6}$/i.test(color)) {
            for (const ink of all(".ink")) ink.style.backgroundColor = color;
            if (custom) {
                picker.value = color;
                find('[data-tone="custom"]').style.setProperty("--swatch", color);
            }
        }
    }
    function findTone(choice) {
        return [...all("[data-tone]")].some(b => b.dataset.tone !== "custom" && b.dataset.tone === choice);
    }
    function setTone(value) {
        tone.value = value;
        paint(value);
        state();
    }
    for (const button of all("[data-tone]")) {
        button.addEventListener("click", () => {
            let choice = button.dataset.tone;
            if (choice === "custom") {
                if (!hex.value) hex.value = colors[tone.value] || "#C7C49E";
                choice = hex.value;
            }
            setTone(choice);
        });
    }
    picker.addEventListener("input", () => setTone(hex.value = picker.value.toUpperCase()));
    hex.addEventListener("input", () => {
        const value = hex.value.trim().replace(/^#?([0-9a-f]{6})$/i, "#$1").toUpperCase();
        setTone(value);
    });
    hex.addEventListener("blur", () => { if (!findTone(tone.value)) hex.value = tone.value; });
    if (!findTone(tone.value)) hex.value = tone.value;
    paint(tone.value);

    async function request(mode, params, controller) {
        const response = await fetch(form.dataset.previewUrl, {
            method: "POST", mode: "same-origin", signal: controller.signal,
            headers: {"X-CSRFToken": csrfToken, Accept: "application/json"},
            body: new URLSearchParams({mode, ...params})
        });
        if (!response.ok) throw new Error("Preview failed");
        return response.json();
    }
    async function loadCard() {
        if (!properties.open) return;
        const params = {text: editor.value()};
        for (const key of ["title", "subtitle", "author", "image"]) params[key] = field(key).value;
        const key = JSON.stringify(params);
        if (key === lastCard) {
            card.disabled = false;
            return;
        }
        activeCard?.abort();
        const controller = activeCard = new AbortController();
        const message = card.querySelector("[role=status]");
        card.disabled = true;
        const timer = setTimeout(() => controller.abort(), 15000);
        try {
            const result = await request("social", params, controller);
            if (activeCard !== controller) return;
            colors = result.colors;
            for (const art of all(".social-art")) {
                art.querySelector("img").src = result.background;
                art.querySelector(".ink").style.maskImage = 'url("' + result.mask + '")';
            }
            paint(tone.value);
            message.hidden = true;
            card.querySelector("img").hidden = card.querySelector(".ink").hidden = false;
            card.disabled = false;
            lastCard = key;
        } catch {
            if (activeCard !== controller) return;
            message.textContent = "Не удалось загрузить превью. Нажми, чтобы повторить";
            message.hidden = false;
            card.querySelector("img").hidden = card.querySelector(".ink").hidden = true;
            lastCard = null;
            card.disabled = false;
        } finally {
            clearTimeout(timer);
        }
    }
    for (const name of ["image", "author"]) {
        field(name).addEventListener("input", () => {
            clearTimeout(refreshTimer);
            activeCard?.abort();
            activeCard = null;
            card.disabled = true;
            lastCard = null;
            refreshTimer = setTimeout(loadCard, 350);
        });
    }
    function zoomCard() {
        const title = ["title", "subtitle"].map(key => field(key).value.trim().replace(/[. ]+$/, ""));
        zoom.querySelector(".card-copy strong").textContent = title.filter(Boolean).join(". ");
        zoom.querySelector(".card-copy span").textContent = field("og_description").value;
    }

    const samples = find(".samples");
    const coverStatus = find("#cover-status");
    function markPhoto() {
        for (const button of samples.children) {
            button.setAttribute("aria-pressed", button.dataset.src === pictureUrl.value.trim());
        }
    }
    async function showPhotos() {
        pictureUrl.value = image.value;
        coverStatus.textContent = "";
        samples.replaceChildren();
        const controller = activePhotos = new AbortController();
        const urls = new Set();
        function addPhoto(url) {
            if (!/^https?:\/\//i.test(url) || urls.has(url)) return;
            urls.add(url);
            const item = document.createElement("button");
            item.type = "button";
            item.setAttribute("aria-label", "Фото " + urls.size);
            item.dataset.src = url;
            const img = new Image();
            img.alt = "";
            img.loading = "lazy";
            img.src = url;
            item.append(img);
            item.addEventListener("click", () => {
                pictureUrl.value = url;
                markPhoto();
            });
            samples.append(item);
        }
        addPhoto(image.value);
        markPhoto();
        try {
            const data = await request("covers", {text: editor.value()}, controller);
            if (activePhotos !== controller) return;
            data.photos.forEach(addPhoto);
            markPhoto();
        } catch {
            if (!controller.signal.aborted) coverStatus.textContent = "Фотографии статьи не загрузились. Можно указать адрес.";
        }
    }
    pictureUrl.addEventListener("input", markPhoto);
    const file = find("#cover-file");
    const apply = find("#apply-cover");
    const browse = find("#browse-cover");
    browse.addEventListener("click", () => file.click());
    file.addEventListener("change", async () => {
        const chosen = file.files[0];
        if (!chosen) return;
        file.value = "";
        if (!chosen.size || chosen.size > 14 * 1024 * 1024) {
            coverStatus.textContent = "Выбери непустой файл размером до 14 МБ.";
            return;
        }
        uploading = browse.disabled = apply.disabled = true;
        coverStatus.textContent = "Загружаю изображение…";
        const data = new FormData();
        data.append("media", chosen);
        try {
            const response = await fetch(form.dataset.uploadUrl, {
                method: "POST", mode: "same-origin", headers: {"X-CSRFToken": csrfToken},
                body: data, signal: AbortSignal.timeout(60000)
            });
            const result = await response.json();
            if (!response.ok || !result.uploaded) throw new Error(result.error);
            pictureUrl.value = result.uploaded;
            markPhoto();
            coverStatus.textContent = "Изображение загружено";
        } catch {
            coverStatus.textContent = "Загрузить изображение не удалось. Попробуй ещё раз.";
        } finally {
            uploading = browse.disabled = apply.disabled = false;
        }
    });
    apply.addEventListener("click", () => {
        const value = pictureUrl.value.trim();
        if (!/^https?:\/\//i.test(value) || !pictureUrl.validity.valid || value.length > 200) {
            coverStatus.textContent = "Вставь полный адрес изображения, начиная с https:// или http://";
            return;
        }
        image.value = value;
        for (const img of all("[data-cover]")) img.src = value;
        image.dispatchEvent(new Event("input", {bubbles: true}));
        cover.close();
        refreshPreview();
    });

    function colorValid() {
        return findTone(tone.value) || /^#[0-9a-f]{6}$/i.test(tone.value);
    }
    for (const button of all("[data-open]")) {
        button.addEventListener("click", () => {
            const dialog = find("#" + button.dataset.open);
            if (dialog === cover) showPhotos();
            if (dialog === zoom) {
                if (!lastCard) return loadCard();
                zoomCard();
            }
            dialog.showModal();
            dialog.scrollTop = 0;
            if (dialog === properties) loadCard();
        });
    }
    for (const dialog of all("dialog")) {
        const close = () => {
            if (dialog === cover && uploading) return;
            if (dialog === properties && !colorValid()) {
                feedbackMessage("Укажи цвет в формате #AABBCC");
                hex.focus();
                return;
            }
            dialog.close();
        };
        dialog.addEventListener("cancel", event => { event.preventDefault(); close(); });
        dialog.addEventListener("click", event => { if (event.target === dialog) close(); });
        dialog.querySelectorAll("[data-close]").forEach(b => b.addEventListener("click", close));
    }
    cover.addEventListener("close", () => activePhotos?.abort());
    properties.addEventListener("close", refreshPreview);
    for (const input of all(".headings textarea")) input.addEventListener("change", refreshPreview);
    form.addEventListener("input", state);
    editor.codemirror.on("change", state);
    state();
    form.addEventListener("submit", event => {
        if (cover.open || zoom.open || uploading) {
            event.preventDefault();
            return;
        }
        if (!colorValid()) {
            event.preventDefault();
            if (!properties.open) properties.showModal();
            feedbackMessage("Укажи цвет в формате #AABBCC");
            hex.focus();
        }
    });
    return check;
};
