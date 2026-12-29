(function () {
    // vas3k.club Markdown editor (MIT, see vendor/vas3k-club/LICENSE).
    const linkButton = {
        name: "link",
        className: "fa fa-link",
        title: "Вставить ссылку",
        action: ({ codemirror: cm }) => {
            const url = window.prompt("Адрес ссылки")?.trim();
            if (!url) return;

            const label = window.prompt("Текст ссылки", cm.getSelection() || url);
            if (label === null) return;

            const href = url.replaceAll(" ", "%20").replace(/[()]/g, "\\$&");
            cm.replaceSelection(`[${(label.trim() || url).replace(/[\[\]]/g, "\\$&")}](${href})`);
            cm.focus();
        },
    };

    const spoilerButton = {
        name: "spoiler",
        title: "Спойлер",
        className: "fa fa-eye-slash",
        action: ({ codemirror: cm }) => {
            const selected = cm.getSelection();
            if (selected) {
                cm.replaceSelection(selected.replace(/^.+$/gm, ">!$&!<"), "end");
            } else {
                const { line, ch } = cm.getCursor();
                const before = ch ? "\n\n" : cm.getLine(line - 1)?.trim() ? "\n" : "";
                const after = ch < cm.getLine(line).length ? "\n\n" : cm.getLine(line + 1)?.trim() ? "\n" : "";
                cm.replaceSelection(before + ">! " + after, "end");
                cm.setCursor(line + before.length, 3);
            }
            cm.focus();
        },
    };

    // Ordinary lists, code and > quotes keep EasyMDE's keymap.
    function spoilerLine(cm, line) {
        const text = cm.getLine(line);
        if (!/^ {0,3}>!/.test(text)) return null;
        const token = cm.getTokenAt({ line, ch: text.indexOf(">") + 1 });
        if (!token.type?.includes("quote") || token.state.base?.fencedEndRE) return null;
        if (text.includes("!<")) return { inline: true };

        const [, quote, indent, item = ""] = text.match(/^( {0,3}>! ?(?:> ?)*)(\s*)([-*+](?: \[[ xX]\])? |\d+[.)] )?/);
        const prefix = quote + indent + item;
        const width = cm.constructor.countColumn(indent, null, cm.getOption("tabSize"));
        return { quote, indent, item, width, prefix, body: text.slice(prefix.length) };
    }

    function continueCitation(cm, line, text) {
        const token = cm.getTokenAt({ line, ch: 1 });
        if (token.state.base?.fencedEndRE || token.state.fencedEndRE || token.type?.includes("comment")) {
            return cm.constructor.Pass;
        }
        if (text.slice(2).trim()) {
            cm.replaceSelection("\n%\n% ", "end");
            return;
        }
        // A second Enter removes both pending lines, even after the form trimmed the final space.
        const separator = line >= 2 && /^%[ \t]*$/.test(cm.getLine(line - 1))
            && cm.getLine(line - 2).startsWith("% ");
        if (text === "%" && !separator) return cm.constructor.Pass;
        cm.replaceRange("\n", { line: separator ? line - 1 : line, ch: 0 }, { line, ch: text.length });
    }

    function continueArticleBlock(cm) {
        if (cm.somethingSelected() || cm.listSelections().length > 1) return cm.constructor.Pass;
        const { line, ch } = cm.getCursor();
        const text = cm.getLine(line);
        if (ch === text.length && /^%( |$)/.test(text)) return continueCitation(cm, line, text);

        const block = spoilerLine(cm, line);
        if (block?.inline) return cm.execCommand("newlineAndIndent");
        if (!block || ch < block.prefix.length) return cm.constructor.Pass;

        const { quote, indent, item, body } = block;
        if (!body && item && indent) return indentSpoiler(cm, true);
        if (!body) {
            const parent = item ? quote : quote.replace(/>!? ?$/, "");
            cm.replaceRange(parent.trim() ? parent : "\n", { line, ch: 0 }, { line, ch });
        } else {
            const next = item.replace(/^\d+/, n => String(Number(n) + 1)).replace(/\[x\]/i, "[ ]");
            cm.replaceSelection("\n" + quote + indent + next, "end");
        }
    }

    function indentSpoiler(cm, outdent) {
        if (cm.listSelections().length > 1) return cm.constructor.Pass;
        const start = cm.getCursor("from").line;
        const to = cm.getCursor("to");
        const end = to.ch || to.line === start ? to.line : to.line - 1;
        const first = spoilerLine(cm, start);
        if (!first) return cm.constructor.Pass;
        if (first.inline) return;

        // Without a parent item, indenting a list would turn it into a code block.
        if (!outdent && first.item) {
            const parent = start > 0 && spoilerLine(cm, start - 1);
            if (!parent?.item || parent.quote !== first.quote || parent.width < first.width) return;
        }

        const delta = cm.getOption("indentUnit") * (outdent ? -1 : 1);
        let number = 1;
        if (/^\d/.test(first.item)) {
            // Continue a sibling list at the target depth, or start a new one at 1.
            const target = Math.max(0, first.width + delta);
            for (let i = start - 1; i >= 0; i--) {
                const prev = spoilerLine(cm, i);
                if (!prev || prev.quote !== first.quote || prev.width < target) break;
                if (prev.width === target) {
                    number = parseInt(prev.item, 10) + 1 || 1;
                    break;
                }
            }
        }

        for (let line = start; line <= end; line++) {
            const block = spoilerLine(cm, line);
            if (!block || block.inline) continue;
            const { quote, indent, item, width } = block;

            if (!item) {
                const replacement = outdent ? quote.replace(/>!? ?$/, "") : quote + "> ";
                cm.replaceRange(replacement, { line, ch: 0 }, { line, ch: quote.length });
                continue;
            }

            if (outdent && !indent) continue;
            const marker = item.replace(/^\d+/, () => String(number++));
            const ch = quote.length + indent.length;
            if (marker !== item) cm.replaceRange(marker, { line, ch }, { line, ch: ch + item.length });
            cm.replaceRange(" ".repeat(Math.max(0, width + delta)), { line, ch: quote.length }, { line, ch });
        }
    }

    function copyText(value) {
        if (navigator.clipboard && window.isSecureContext) {
            return navigator.clipboard.writeText(value);
        }

        const element = document.createElement("textarea");

        element.value = value;
        element.setAttribute("readonly", "");
        element.style.position = "fixed";
        element.style.left = "-9999px";

        document.body.appendChild(element);
        element.select();
        document.execCommand("copy");
        document.body.removeChild(element);

        return Promise.resolve();
    }

    function attachCopyButton(editor) {
        const button = document.getElementById("post-editor-copy");

        if (!button) {
            return;
        }

        const initialText = button.innerText;

        button.addEventListener("click", function () {
            copyText(editor.value()).then(function () {
                button.innerText = "Скопировано";
                setTimeout(function () {
                    button.innerText = initialText;
                }, 1200);
            });
        });
    }

    function attachSaveShortcut(form) {
        document.addEventListener("keydown", function (event) {
            const isSave = (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s";

            if (!isSave) {
                return;
            }

            event.preventDefault();

            if (form.requestSubmit) {
                form.requestSubmit();
            } else {
                form.querySelector('[type="submit"]').click();
            }
        });
    }

    function insertPhotos(cm, markers, event) {
        const point = event.type === "drop"
            ? cm.coordsChar({left: event.clientX, top: event.clientY}, "window")
            : cm.getCursor("to");
        // Never split a sentence, a Markdown link or a block delimiter on drop.
        const line = cm.getLine(point.line);
        const closing = line.match(/(?:\]\]\]|\}\}\})\s*$/);
        const pos = {line: point.line, ch: line.length};
        if (closing && point.ch < closing.index + 3) pos.ch = closing.index;
        else if (!point.ch && !/^\s*(?:\[\[\[|\{\{\{)/.test(line)) pos.ch = 0;
        const source = cm.getValue();
        const offset = cm.indexFromPos(pos);
        const left = source.slice(0, offset);
        const right = source.slice(offset);
        const inside = left.lastIndexOf("{{{") > left.lastIndexOf("}}}") && right.includes("}}}");
        const photos = markers.join("\n");
        const block = inside ? photos : "{{{\n" + photos + "\n}}}";
        const gap = inside ? "\n" : "\n\n";
        const prefix = !left || left.endsWith(gap) ? "" : left.endsWith("\n") ? "\n" : gap;
        const suffix = !right || right.startsWith(gap) ? "" : right.startsWith("\n") ? "\n" : gap;
        cm.replaceRange(prefix + block + suffix, pos, pos, "insertPhotos");
    }

    function galleryNode(rows) {
        const node = document.createElement("div");
        node.className = "post post-editor-gallery";
        for (const {classes, images} of rows) {
            const group = document.createElement("div");
            group.className = "block-media";
            for (const name of classes) {
                if (/^(?:block-media__(?:full|2|3|body|left|right)|width-(?:50|75))$/.test(name)) {
                    group.classList.add(name);
                }
            }
            for (const {src, caption, width, height} of images) {
                const figure = document.createElement("figure");
                const image = document.createElement("img");
                image.loading = "lazy";
                image.draggable = false;
                image.alt = caption;
                if (width && height) {
                    image.width = width;
                    image.height = height;
                }
                image.src = src;
                figure.append(image);
                if (caption) {
                    const label = document.createElement("figcaption");
                    label.textContent = caption;
                    figure.append(label);
                }
                group.append(figure);
            }
            node.append(group);
        }
        return node;
    }

    function attachGalleries(cm, previewUrl, csrfToken) {
        const widgets = new Map();
        let timer, controller;

        function remove(line, item) {
            item.observer.disconnect();
            item.widget.clear();
            for (const handle of item.source) cm.removeLineClass(handle, "wrap", "post-gallery-source");
            widgets.delete(line);
        }

        function show(galleries) {
            cm.operation(() => {
                const pending = new Map();
                for (const {start, end, rows} of galleries) {
                    const line = cm.getLineHandle(end);
                    if (!line) continue;
                    if (pending.has(line)) pending.get(line).rows.push(...rows);
                    else pending.set(line, {start, end, rows});
                }
                // Remove the previous line classes before marking overlapping ranges.
                for (const [line, item] of widgets) {
                    const next = pending.get(line);
                    if (next && item.key === JSON.stringify(next.rows) &&
                        item.source.length === next.end - next.start + 1 &&
                        item.source.every((handle, i) => handle === cm.getLineHandle(next.start + i))) {
                        pending.delete(line);
                    } else {
                        remove(line, item);
                    }
                }
                for (const [line, {start, end, rows}] of pending) {
                    const source = [];
                    for (let i = start; i <= end; i++) {
                        source.push(cm.addLineClass(i, "wrap", "post-gallery-source"));
                    }
                    const node = galleryNode(rows);
                    const widget = cm.addLineWidget(line, node);
                    const observer = new ResizeObserver(() => {
                        // CodeMirror can detach a line while its images are loading.
                        if (node.isConnected && cm.getLineNumber(line) !== null) widget.changed();
                    });
                    observer.observe(node);
                    widgets.set(line, {widget, observer, key: JSON.stringify(rows), source});
                }
            });
        }

        async function refresh() {
            const text = cm.getValue();
            if (!text.includes("{{{")) return show([]);
            const request = new AbortController();
            controller = request;
            const timeout = setTimeout(() => request.abort(), 15000);
            try {
                const response = await fetch(previewUrl, {
                    method: "POST",
                    headers: {"X-CSRFToken": csrfToken, "Accept": "application/json"},
                    body: new URLSearchParams({text, mode: "galleries"}),
                    signal: request.signal
                });
                if (!response.ok) throw new Error("Gallery preview failed");
                const {galleries} = await response.json();
                if (controller !== request) return;
                if (cm.getValue() !== text) return schedule();
                show(galleries);
            } catch (error) {
                // Fall back to EasyMDE's regular image previews until the next edit.
                if (controller === request) show([]);
            } finally {
                clearTimeout(timeout);
            }
        }

        function schedule(delay = 400) {
            clearTimeout(timer);
            controller?.abort();
            controller = null;
            timer = setTimeout(refresh, delay);
        }

        cm.on("changes", (cm, changes) => {
            for (const change of changes) {
                const lines = [...change.text, ...change.removed, cm.getLine(change.from.line)];
                if (lines.some(line => /[{}\[\]~`]/.test(line))) return schedule();
                const left = cm.getRange({line: 0, ch: 0}, change.from);
                if (left.lastIndexOf("{{{") > left.lastIndexOf("}}}")) return schedule();
            }
        });
        schedule(0);
    }

    function stylePreviewLinks(root) {
        // srcdoc cannot execute external-link-favicons.js. Reserve exactly the same
        // space for link icons in text blocks and captions as the reader does.
        const internal = location.hostname.replace(/^www\./i, "");
        const links = root.querySelectorAll(".post .block-text a, .post figcaption a");
        for (const link of links) {
            const domain = link.hostname.replace(/^www\./i, "").toLowerCase();
            if (!domain || domain.includes(internal) ||
                link.hasAttribute("data-markdown-button") || link.querySelector(".link-favicon")) continue;
            const host = domain === "maps.app.goo.gl" ? "maps.google.com" :
                domain.endsWith(".goo.gl") ? "google.com" : domain;
            const img = root.createElement("img");
            img.className = "link-favicon";
            img.alt = "";
            img.decoding = "async";
            img.loading = "lazy";
            img.referrerPolicy = "no-referrer";
            img.src = "https://www.google.com/s2/favicons?domain=" + encodeURIComponent(host) + "&sz=32";
            link.prepend(img, "\u00a0");
        }
    }

    function keepCaretVisible(cm, actions) {
        if (window.ResizeObserver) {
            new ResizeObserver(() => {
                actions.closest("form").style.setProperty("--editor-actions-height", actions.offsetHeight + "px");
            }).observe(actions, {box: "border-box"});
        }
        let frame;
        cm.on("cursorActivity", () => {
            cancelAnimationFrame(frame);
            frame = requestAnimationFrame(() => {
                if (!cm.hasFocus() || cm.getOption("fullScreen") || cm.somethingSelected()) return;
                const bottom = cm.cursorCoords(null, "window").bottom;
                const limit = actions.getBoundingClientRect().top - 12;
                if (bottom > limit) window.scrollBy(0, bottom - limit);
            });
        });
    }

    document.addEventListener("DOMContentLoaded", function () {
        const textarea = document.getElementById("post-editor");

        if (!textarea || !window.EasyMDE) {
            return;
        }

        const form = textarea.closest("form");
        const csrfToken = form.querySelector('[name="csrfmiddlewaretoken"]').value;
        const status = document.getElementById("post-editor-status");
        const submitButton = form.querySelector('[type="submit"]');
        const fileInput = document.createElement("input");
        fileInput.type = "file";
        fileInput.name = "attach-image";
        fileInput.multiple = true;
        const allowedTypes = ["image/jpeg", "image/png", "image/webp", "image/jpg", "image/gif"];
        fileInput.accept = allowedTypes.join();
        let uploads = 0;
        let uploadError = "";
        let submission;
        const unfinishedUpload = /!\[(?:Загружаю файл|Ошибка загрузки файла)\.\.\. \d+\]\(\)/;

        // The sandboxed previews have their own documents. Keep both in sync without
        // rerendering a draft or resetting the reader's scroll position.
        function syncPreviewTheme(frame) {
            const theme = document.documentElement.getAttribute("theme") || "light";
            frame.contentDocument?.documentElement?.setAttribute("theme", theme);
        }

        const themeObserver = new MutationObserver(() => {
            form.querySelectorAll(".post-editor-preview-frame").forEach(syncPreviewTheme);
        });
        themeObserver.observe(document.documentElement, {attributeFilter: ["theme"]});
        form.addEventListener("htmx:beforeCleanupElement", event => {
            if (event.target === form) themeObserver.disconnect();
        });

        // Each EasyMDE preview pane owns its request: stale responses cannot replace new text.
        const previews = new WeakMap();
        function previewRender(text, pane) {
            const previous = previews.get(pane);
            const params = new URLSearchParams({text});
            for (const key of ["title", "subtitle", "image", "type"]) {
                params.set(key, form.elements[key].value);
            }
            const signature = params.toString();
            if (previous && previous.signature === signature && !previous.failed) return null;
            if (previous) {
                clearTimeout(previous.timer);
                previous.controller.abort();
            }
            const state = {controller: new AbortController(), signature};
            previews.set(pane, state);
            state.timer = setTimeout(async function () {
                const timeout = setTimeout(() => state.controller.abort(), 15000);
                try {
                    const response = await fetch(form.dataset.previewUrl, {
                        method: "POST",
                        credentials: "same-origin",
                        headers: {"X-CSRFToken": csrfToken, "Accept": "application/json"},
                        body: params,
                        signal: state.controller.signal
                    });
                    if (!response.ok) throw new Error("Preview failed");
                    const result = await response.json();
                    if (previews.get(pane) !== state) return;
                    const oldFrame = pane.querySelector("iframe");
                    const position = oldFrame?.contentWindow?.scrollY || 0;
                    const frame = document.createElement("iframe");
                    frame.className = "post-editor-preview-frame";
                    frame.title = "Предпросмотр поста";
                    // Keep local fonts/styles working, but never execute raw post scripts/forms.
                    // Only this parent page binds the blog's read-only preview interactions.
                    frame.setAttribute("sandbox", "allow-same-origin");
                    frame.addEventListener("load", function () {
                        const document = frame.contentDocument;
                        if (!document) return;
                        syncPreviewTheme(frame);
                        initializeSpoilers(document);
                        stylePreviewLinks(document);
                        if (!/iPad|iPhone|iPod|OS X/.test(navigator.userAgent) && window.twemoji) {
                            window.twemoji.parse(document.body, {
                                base: "https://cdn.jsdelivr.net/gh/twitter/twemoji@14.0.2/assets/"
                            });
                        }
                        if (position) frame.contentWindow.scrollTo(0, position);
                        document.querySelectorAll("pre code").forEach(code => window.hljs?.highlightBlock(code));
                        document.addEventListener("click", function (event) {
                            const link = event.target.closest("a");
                            if (link && !link.getAttribute("href")?.startsWith("#")) event.preventDefault();
                        });
                    });
                    frame.srcdoc = result.html;
                    pane.replaceChildren(frame);
                } catch (error) {
                    if (previews.get(pane) === state) {
                        state.failed = true;
                        pane.textContent = "Не удалось загрузить предпросмотр. Откройте его ещё раз. Текст сохранён в редакторе.";
                    }
                } finally {
                    clearTimeout(timeout);
                }
            }, 300);
            return previous && !previous.failed ? null : "Загружаю предпросмотр…";
        }

        // EasyMDE defaults and the basic toolbar follow the Club's markdown-editor.js / App.js.
        const editor = new EasyMDE({
            element: textarea,
            autoDownloadFontAwesome: false,
            previewImagesInEditor: true,
            spellChecker: false,
            forceSync: true,
            status: false,
            tabSize: 4,
            previewRender: previewRender,
            lineWrapping: true,
            autofocus: false,
            blockStyles: {
                bold: "**",
                italic: "_"
            },
            autosave: {
                enabled: false
            },
            toolbar: [
                {
                    name: "bold",
                    action: EasyMDE.toggleBold,
                    className: "fa fa-bold",
                    title: "Жирный"
                },
                {
                    name: "italic",
                    action: EasyMDE.toggleItalic,
                    className: "fa fa-italic",
                    title: "Курсив"
                },
                {
                    name: "heading",
                    action: EasyMDE.toggleHeadingSmaller,
                    className: "fa fa-heading",
                    title: "Заголовок"
                },
                {
                    name: "quote",
                    action: EasyMDE.toggleBlockquote,
                    className: "fa fa-quote-right",
                    title: "Цитата"
                },
                "|",
                {
                    name: "unordered-list",
                    action: EasyMDE.toggleUnorderedList,
                    className: "fa fa-list-ul",
                    title: "Список"
                },
                {
                    name: "ordered-list",
                    action: EasyMDE.toggleOrderedList,
                    className: "fa fa-list-ol",
                    title: "Нумерованный список"
                },
                "|",
                linkButton,
                {
                    name: "image",
                    action: EasyMDE.drawImage,
                    className: "fa fa-image",
                    title: "Картинка"
                },
                {
                    name: "upload-file",
                    action: () => fileInput.click(),
                    className: "fa fa-paperclip",
                    title: "Загрузить изображение"
                },
                {
                    name: "code",
                    action: EasyMDE.toggleCodeBlock,
                    className: "fa fa-code",
                    title: "Код"
                },
                spoilerButton,
                "|",
                {
                    name: "preview",
                    action: EasyMDE.togglePreview,
                    className: "fa fa-eye no-disable",
                    title: "Предпросмотр"
                },
                {
                    name: "side-by-side",
                    action: EasyMDE.toggleSideBySide,
                    className: "fa fa-columns no-disable no-mobile",
                    title: "Редактор и предпросмотр"
                },
                {
                    name: "fullscreen",
                    action: EasyMDE.toggleFullScreen,
                    className: "fa fa-arrows-alt no-disable no-mobile",
                    title: "На весь экран"
                }
            ]
        });

        editor.codemirror.addKeyMap({
            Home: "goLineLeft",
            End: "goLineRight",
            Enter: continueArticleBlock,
            Tab: cm => indentSpoiler(cm, false),
            "Shift-Tab": cm => indentSpoiler(cm, true)
        });

        function updateUploadStatus() {
            submitButton.disabled = uploads > 0;
            if (uploads) {
                status.textContent = "Загружаю файлов: " + uploads + ". Дождитесь ответа хранилища.";
            } else if (unfinishedUpload.test(editor.value())) {
                status.textContent = (uploadError || "Есть незавершённые загрузки.") + " Повторите загрузку и удалите её старую отметку из текста.";
            } else {
                uploadError = "";
                status.textContent = "";
            }
        }

        inlineAttachment.editors.codemirror4.attach(editor.codemirror, {
            fileInputEl: fileInput,
            insertFiles: form.dataset.rawHtml ? null : (markers, event) => insertPhotos(editor.codemirror, markers, event),
            uploadUrl: form.dataset.uploadUrl,
            uploadMethod: "POST",
            uploadFieldName: "media",
            jsonFieldName: "uploaded",
            progressText: "![Загружаю файл...]()",
            urlText: "![]({filename})",
            allowedTypes: allowedTypes,
            extraHeaders: {Accept: "application/json", "X-CSRFToken": csrfToken},
            onFileReceived: function (file) {
                if (!file.size || file.size > 14 * 1024 * 1024) {
                    status.textContent = "Нужен непустой файл размером до 14 МБ.";
                    return false;
                }
                uploads++;
                updateUploadStatus();
            },
            onFileRejected: function () {
                status.textContent = "Выберите изображение JPEG, PNG, WebP или GIF.";
            },
            onUploadProgress: function (event) {
                if (event.lengthComputable) {
                    status.textContent = "Загружаю файлов: " + uploads + ". Передано " + Math.round(event.loaded / event.total * 100) + "% текущего файла. Ожидаю хранилище…";
                }
            },
            onFileUploaded: function () {
                uploads--;
                updateUploadStatus();
            },
            onFileUploadError: function (xhr) {
                try {
                    uploadError = JSON.parse(xhr.responseText).error || "Не удалось загрузить файл.";
                } catch (error) {
                    uploadError = "Не удалось загрузить файл. Проверьте соединение.";
                }
                uploads--;
                updateUploadStatus();
                return true;
            }
        });

        if (!form.dataset.rawHtml) attachGalleries(editor.codemirror, form.dataset.previewUrl, csrfToken);
        keepCaretVisible(editor.codemirror, form.querySelector(".post-editor-actions"));
        editor.codemirror.on("change", updateUploadStatus);
        form.addEventListener("submit", function (event) {
            if (uploads || unfinishedUpload.test(editor.value())) {
                event.preventDefault();
                updateUploadStatus();
            } else {
                submission = event;
            }
        });
        function refreshPreview() {
            for (const pane of form.querySelectorAll(".editor-preview-active, .editor-preview-active-side")) {
                previewRender(editor.value(), pane);
            }
        }
        const propertiesChanged = window.initializePostProperties?.(form, editor, csrfToken, refreshPreview);
        function hasUnsavedChanges() {
            return uploads || form.dataset.unsaved || editor.value() !== textarea.defaultValue ||
                (propertiesChanged ? propertiesChanged() : Array.from(form.querySelectorAll('input[type="text"], input[type="url"]'))
                    .some(input => input.value !== input.defaultValue));
        }

        window.addEventListener("pageshow", () => { submission = null; });
        window.addEventListener("beforeunload", function (event) {
            if (submission && !submission.defaultPrevented) return;
            if (hasUnsavedChanges()) {
                event.preventDefault();
                event.returnValue = "";
            }
        });
        // The header's boosted links otherwise replace the form without a beforeunload event.
        document.addEventListener("htmx:configRequest", function (event) {
            if (event.detail.boosted && form.isConnected && hasUnsavedChanges()) {
                event.preventDefault();
                window.location.assign(event.detail.path);
            }
        });

        attachCopyButton(editor);
        attachSaveShortcut(form);

        setTimeout(function () {
            editor.codemirror.refresh();
        }, 50);
    });
})();
