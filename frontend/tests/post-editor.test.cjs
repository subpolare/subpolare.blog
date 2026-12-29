const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const {join} = require('node:path');

function setup(options = {}) {
    const requests = [];
    const events = {};
    const fileInput = {addEventListener: (name, callback) => events[name] = callback};
    const cm = {
        text: 'Selected text must survive.',
        cursor: 'Selected text must survive.'.length,
        getValue() { return this.text; },
        getCursor() { return this.cursor; },
        posFromIndex(index) { return index; },
        replaceRange(value, from, to = from) {
            this.text = this.text.slice(0, from) + value + this.text.slice(to);
            this.cursor = from + value.length;
        },
        getWrapperElement() { return {addEventListener: (name, callback) => events[name] = callback}; },
        on(name, callback) { events[name] = callback; },
    };
    const context = {
        document: {}, window: {},
        FormData: class {
            values = {};
            append(name, value) { this.values[name] = value; }
        },
        XMLHttpRequest: class {
            headers = {};
            upload = {};
            constructor() { requests.push(this); }
            open(method, url) { this.method = method; this.url = url; }
            setRequestHeader(name, value) { this.headers[name] = value; }
            send(data) { this.data = data; }
            finish(body, status = 200) { this.status = status; this.responseText = body; this.onload(); }
        },
    };
    const vendor = join(__dirname, '../static/js/vendor/inline-attachment');
    runInNewContext(readFileSync(join(vendor, 'core.js'), 'utf8'), context);
    context.inlineAttachment = context.window.inlineAttachment;
    runInNewContext(readFileSync(join(vendor, 'codemirror4.js'), 'utf8'), context);
    let pending = 0;
    let rejected = 0;
    context.inlineAttachment.editors.codemirror4.attach(cm, {
        fileInputEl: fileInput,
        uploadUrl: '/editor/upload/', uploadFieldName: 'media', jsonFieldName: 'uploaded',
        extraHeaders: {Accept: 'application/json', 'X-CSRFToken': 'test-csrf'},
        allowedTypes: ['image/png'], progressText: '![Загружаю файл...]()', urlText: '![]({filename})',
        onFileReceived() { pending++; },
        onFileUploaded() { pending--; },
        onFileUploadError() { pending--; },
        onFileRejected() { rejected++; },
        ...options,
    });
    return {cm, events, requests, get pending() { return pending; }, get rejected() { return rejected; }};
}

const png = {name: 'test.png', type: 'image/png', size: 12};

function articleEditor(text = '', selection = '', dataset = {}) {
    let toolbar, keys, attachments, renderPreview;
    const signals = [];
    const listeners = {};
    const previews = [];
    const root = {theme: 'light', getAttribute(name) { return this[name]; }};
    class MutationObserver {
        constructor(callback) { this.callback = callback; }
        observe(node, options) {
            assert.equal(node, root);
            assert.deepEqual([...options.attributeFilter], ['theme']);
            listeners.theme = this.callback;
        }
        disconnect() { delete listeners.theme; }
    }
    const field = {value: 'Title', defaultValue: 'Title'};
    const cm = {
        text, selection, cursor: {line: 0, ch: text.length},
        constructor: {Pass: Symbol('Pass'), countColumn: s => s.length},
        getValue() { return this.text; },
        getCursor() { return this.cursor; },
        coordsChar({left, top}) { return {line: top, ch: left}; },
        getLine(i) { return this.text.split('\n')[i]; },
        getSelection() { return this.selection; },
        listSelections() { return [{}]; },
        somethingSelected() { return !!this.selection; },
        getTokenAt() { return {type: 'formatting-quote', state: {}}; },
        getOption() { return 4; },
        replaceSelection(value) {
            if (this.selection) this.text = value;
            else this.replaceRange(value, this.cursor, this.cursor);
        },
        indexFromPos({line, ch}) {
            return this.text.split('\n').slice(0, line)
                .reduce((n, text) => n + text.length + 1, ch);
        },
        replaceRange(value, from, to = from) {
            this.text = this.text.slice(0, this.indexFromPos(from)) + value + this.text.slice(this.indexFromPos(to));
        },
        setCursor(line, ch) { this.cursor = {line, ch}; },
        addKeyMap(map) { keys = map; },
        focus() {}, on() {},
    };
    class EasyMDE {
        constructor(options) {
            this.codemirror = cm;
            toolbar = options.toolbar;
            renderPreview = options.previewRender;
        }
        value() { return cm.text; }
    }
    const listen = (name, callback) => { listeners[name] = callback; };
    const window = {EasyMDE, addEventListener: listen};
    const form = {dataset, isConnected: true, querySelector: () => ({}), addEventListener: listen,
        elements: {title: field, subtitle: {value: ''}, image: {value: ''}, type: {value: 'blog'}},
        querySelectorAll: selector => selector === '.post-editor-preview-frame' ? previews : [field]};
    const document = {
        documentElement: root,
        addEventListener(name, init) {
            if (name === 'DOMContentLoaded') init();
            else listen(name, init);
        },
        getElementById(id) {
            if (id === 'post-editor') return {closest: () => form, defaultValue: text};
            return id === 'post-editor-status' ? {} : null;
        },
        createElement() { return {}; },
    };
    const inlineAttachment = {editors: {codemirror4: {attach(cm, options) { attachments = options; }}}};
    runInNewContext(readFileSync(join(__dirname, '../static/js/post-editor.js'), 'utf8'),
        {document, window, EasyMDE, inlineAttachment, MutationObserver, URLSearchParams,
            AbortController: class extends AbortController {
                constructor() { super(); signals.push(this.signal); }
            },
            setTimeout() {}, clearTimeout() {}});

    return {cm, keys, window, attachments, field, listeners, previews, root, form, renderPreview, signals,
        click(name) { toolbar.find(b => b.name === name).action({codemirror: cm}); }};
}

test('reader preview invalidates a pending render when headline, cover or section changes', () => {
    const {renderPreview, form, signals} = articleEditor();
    const pane = {};
    renderPreview('Same body', pane);
    for (const [field, next] of Object.entries({
        title: 'Кофе', subtitle: 'Обжарка', image: 'https://img.test/cover.jpg', type: 'notes'
    })) {
        const previous = signals.at(-1);
        assert.equal(renderPreview('Same body', pane), null);
        assert.equal(previous.aborted, false);
        form.elements[field].value = next;
        renderPreview('Same body', pane);
        assert.equal(previous.aborted, true);
        assert.equal(signals.at(-1).aborted, false);
    }
    assert.equal(signals.length, 5);
});

test('open previews follow the blog theme until HTMX removes the editor', () => {
    const {root, previews, listeners, form} = articleEditor();
    const panes = [0, 1].map(() => ({setAttribute(name, value) { this[name] = value; }}));
    previews.push(...panes.map(documentElement => ({contentDocument: {documentElement}})), {contentDocument: null});
    listeners['htmx:beforeCleanupElement']({target: previews[0]});
    for (const theme of ['dark', 'light']) {
        root.theme = theme;
        listeners.theme();
        assert.deepEqual(panes.map(pane => pane.theme), [theme, theme]);
    }
    listeners['htmx:beforeCleanupElement']({target: form});
    assert.equal(listeners.theme, undefined);
});

test('one multi-file action reserves a gallery in order, ignoring rejected files', () => {
    const calls = [];
    const s = setup({insertFiles(markers, event) {
        calls.push(event.type);
        s.cm.inserted = markers.length;
        s.cm.replaceRange('{{{\n' + markers.join('\n') + '\n}}}', s.cm.cursor);
    }});
    s.events.drop(s.cm, {type: 'drop', dataTransfer: {files: [png, {type: 'text/plain'}, png]},
        preventDefault() {}, stopPropagation() {}});
    assert.equal(s.cm.inserted, 2);
    assert.equal(s.rejected, 1);
    assert.equal(s.pending, 2);
    s.requests[1].finish('{"uploaded":"https://i.test/2.png"}');
    s.requests[0].finish('{"uploaded":"https://i.test/1.png"}');
    assert.ok(s.cm.text.endsWith('{{{\n![](https://i.test/1.png)\n![](https://i.test/2.png)\n}}}'));
    s.cm.cursor = s.cm.text.length;
    s.events.change({target: {files: [png]}, stopPropagation() {}, preventDefault() {}});
    s.requests[2].finish('{"uploaded":"https://i.test/3.png"}');
    assert.deepEqual(calls, ['drop']);
    assert.ok(s.cm.text.endsWith('![](https://i.test/3.png)'));
});

test('photo batches keep existing Markdown intact and reuse manual gallery tags', () => {
    const files = ['A', 'B', 'C', 'D', 'E'];
    const batch = '{{{\nA\nB\nC\nD\nE\n}}}';
    const s = articleEditor('Before\n[Link](/)\nAfter');
    s.attachments.insertFiles(files, {type: 'drop', clientX: 3, clientY: 1});
    assert.equal(s.cm.text, 'Before\n[Link](/)\n\n' + batch + '\n\nAfter');
    const manual = articleEditor('{{{.block-media__3\nOriginal\n}}}');
    manual.cm.setCursor(2, 0);
    manual.attachments.insertFiles(['A', 'B'], {type: 'paste'});
    assert.equal(manual.cm.text, '{{{.block-media__3\nOriginal\nA\nB\n}}}');
    const compact = articleEditor('{{{}}}');
    compact.cm.setCursor(0, 3);
    compact.attachments.insertFiles(['A', 'B'], {type: 'paste'});
    assert.equal(compact.cm.text, '{{{\nA\nB\n}}}');
    compact.cm.setCursor(3, 3);
    compact.attachments.insertFiles(files, {type: 'change'});
    assert.equal(compact.cm.text, '{{{\nA\nB\n}}}\n\n' + batch);
    const inside = articleEditor('[[[\n\n]]]');
    inside.cm.setCursor(1, 0);
    inside.attachments.insertFiles(files, {type: 'change'});
    assert.equal(inside.cm.text, '[[[\n\n' + batch + '\n\n]]]');
    assert.equal(articleEditor('', '', {rawHtml: '1'}).attachments.insertFiles, null);
});

test('leaving warns only for unsaved text, fields, rejected submissions or active uploads', () => {
    const s = articleEditor('Original');
    function warns(editor) {
        let prevented = false;
        editor.listeners.beforeunload({preventDefault() { prevented = true; }});
        return prevented;
    }
    assert.equal(warns(s), false);
    s.cm.text += '!';
    assert.equal(warns(s), true);
    s.cm.text = 'Original';
    assert.equal(warns(s), false);
    s.field.value = 'Changed';
    assert.equal(warns(s), true);
    s.listeners.submit({defaultPrevented: true});
    assert.equal(warns(s), true);
    s.listeners.submit({defaultPrevented: false});
    assert.equal(warns(s), false);
    s.listeners.pageshow();
    assert.equal(warns(s), true);
    s.field.value = 'Title';
    s.attachments.onFileReceived(png);
    assert.equal(warns(s), true);
    s.attachments.onFileUploaded();
    assert.equal(warns(s), false);
    assert.equal(warns(articleEditor('Invalid', '', {unsaved: '1'})), true);
});

test('only boosted navigation away from unsaved work goes through beforeunload', () => {
    const s = articleEditor('Original');
    let prevented = 0;
    const paths = [];
    s.window.location = {assign(path) { paths.push(path); }};
    const request = boosted => s.listeners['htmx:configRequest']({
        detail: {boosted, path: '/all/'}, preventDefault() { prevented++; },
    });
    request(true);
    s.cm.text += '!';
    request(false);
    request(true);
    assert.equal(prevented, 1);
    assert.deepEqual(paths, ['/all/']);
});

test('spoiler toolbar wraps non-empty selected lines or inserts a separate block', () => {
    const selected = articleEditor('one\n\ntwo', 'one\n\ntwo');
    selected.click('spoiler');
    assert.equal(selected.cm.text, '>!one!<\n\n>!two!<');
    const block = articleEditor('beforeafter');
    block.cm.setCursor(0, 6);
    block.click('spoiler');
    assert.equal(block.cm.text, 'before\n\n>! \n\nafter');
    assert.deepEqual(block.cm.cursor, {line: 2, ch: 3});
});

test('Enter inserts a separated percent paragraph and repeated Enter exits cleanly', () => {
    const {cm, keys} = articleEditor('% One');
    keys.Enter(cm);
    assert.equal(cm.text, '% One\n%\n% ');
    cm.text += 'Two';
    cm.setCursor(2, 5);
    keys.Enter(cm);
    assert.equal(cm.text, '% One\n%\n% Two\n%\n% ');
    cm.setCursor(4, 2);
    keys.Enter(cm);
    assert.equal(cm.text, '% One\n%\n% Two\n\n');
    const saved = articleEditor('% One\n%\n%');
    saved.cm.setCursor(2, 1);
    saved.keys.Enter(saved.cm);
    assert.equal(saved.cm.text, '% One\n\n');
});

test('percent continuation only handles a single caret at the end of a citation', () => {
    for (const text of ['50% discount', '%value', '  % indented', '%', '> % quote']) {
        const {cm, keys} = articleEditor(text);
        assert.equal(keys.Enter(cm), cm.constructor.Pass);
    }
    const {cm, keys} = articleEditor('% code');
    cm.setCursor(0, 3);
    assert.equal(keys.Enter(cm), cm.constructor.Pass);
    cm.setCursor(0, 6);
    cm.selection = 'code';
    assert.equal(keys.Enter(cm), cm.constructor.Pass);
    cm.selection = '';
    cm.getTokenAt = () => ({state: {base: {fencedEndRE: /~~~/}}});
    assert.equal(keys.Enter(cm), cm.constructor.Pass);
    assert.equal(cm.text, '% code');
});

test('Enter and Tab continue and exit spoiler lines without intercepting plain quotes', () => {
    for (const [source, key, expected] of [
        ['>! text', 'Enter', '>! text\n>! '],
        ['>! ', 'Enter', '\n'],
        ['>! 1. item', 'Enter', '>! 1. item\n>! 2. '],
        ['>! - ', 'Enter', '>! '],
        ['>! quote', 'Tab', '>! > quote'],
        ['>! > quote', 'Shift-Tab', '>! quote'],
        ['>!short!<', 'Tab', '>!short!<'],
    ]) {
        const {cm, keys} = articleEditor(source);
        keys[key](cm);
        assert.equal(cm.text, expected, source);
    }
    const {cm, keys} = articleEditor('> plain quote');
    assert.equal(keys.Enter(cm), cm.constructor.Pass);
    assert.equal(keys.Tab(cm), cm.constructor.Pass);
});

test('link prompts use the selection, escape delimiters and respect cancellation', () => {
    const {cm, window, click} = articleEditor('Read', 'Read');
    const answers = ['https://example.test/a (b)', null, 'https://example.test/a (b)', '.button [Read]'];
    window.prompt = (title, label) => {
        if (title === 'Текст ссылки') assert.equal(label, 'Read');
        return answers.shift();
    };
    click('link');
    assert.equal(cm.text, 'Read');
    click('link');
    assert.equal(cm.text, '[.button \\[Read\\]](https://example.test/a%20\\(b\\))');
});

test('inline spoilers reveal once on click, Enter or Space, never on a stray key', () => {
    const context = {window: {addEventListener() {}}};
    runInNewContext(readFileSync(join(__dirname, '../static/js/main.js'), 'utf8'), context);
    for (const [type, key] of [['click'], ['keydown', 'Enter'], ['keydown', ' ']]) {
        const events = {};
        const root = {addEventListener(name, fn) { events[name] = fn; }, querySelectorAll: () => []};
        context.initializeSpoilers(root);
        const calls = [];
        const target = {closest: () => calls.length ? null : {
            classList: {add: name => calls.push(name)}, removeAttribute: name => calls.push(name),
        }};
        events.keydown({type: 'keydown', key: 'Tab', target});
        for (let i = 0; i < 2; i++) events[type]({type, key, target, preventDefault() { calls.push('prevent'); }});
        assert.deepEqual(calls, ['prevent', 'is-revealed', 'tabindex']);
    }
});

test('page textarea resizing preserves the editor source and clipboard input', () => {
    function textarea(id, inEditor, style) {
        return {
            id, style, scrollHeight: 0, events: {},
            closest(selector) {
                assert.equal(selector, '.EasyMDEContainer');
                return inEditor ? {} : null;
            },
            setAttribute(name, value) {
                assert.equal(name, 'style');
                this.style = value;
            },
            addEventListener(name, callback) { this.events[name] = callback; },
        };
    }
    const source = textarea('post-editor', false, {display: 'none'});
    const input = textarea('', true, {position: 'absolute', width: '1px', height: '1em'});
    const comment = textarea('comment-text', false, {color: 'red'});
    comment.scrollHeight = 80;
    const context = {
        document: {querySelectorAll(selector) {
            assert.equal(selector, 'textarea');
            return [source, input, comment];
        }},
        window: {addEventListener() {}},
    };
    runInNewContext(readFileSync(join(__dirname, '../static/js/main.js'), 'utf8'), context);
    context.initializeAutoResizableTextareas();

    assert.deepEqual(source.style, {display: 'none'});
    assert.deepEqual(input.style, {position: 'absolute', width: '1px', height: '1em'});
    assert.deepEqual(source.events, {});
    assert.deepEqual(input.events, {});
    assert.deepEqual(comment.style, {color: 'red', height: '80px', overflowY: 'hidden'});
    comment.scrollHeight = 120;
    comment.events.input.call(comment);
    assert.equal(comment.style.height, '120px');
});

test('concurrent uploads replace only their own markers and preserve text typed in between', () => {
    const s = setup();
    const event = {target: {files: [png, png], value: 'file'}, stopPropagation() {}, preventDefault() {}};
    s.events.change(event);
    assert.equal(s.pending, 2);
    assert.equal(event.target.value, '');
    s.cm.text += '\nKeep typing';
    s.requests[1].finish(JSON.stringify({uploaded: 'https://media.example.test/second.png'}));
    s.requests[0].finish(JSON.stringify({uploaded: 'https://media.example.test/first.png'}));
    assert.equal(s.cm.text, 'Selected text must survive.![](https://media.example.test/first.png)![](https://media.example.test/second.png)\nKeep typing');
    assert.equal(s.pending, 0);
    assert.equal(s.requests[0].data.values.media, png);
    assert.equal(s.requests[0].headers.Accept, 'application/json');
    assert.equal(s.requests[0].headers['X-CSRFToken'], 'test-csrf');
    assert.equal(s.requests[0].data.values.code, undefined);
});

test('paste and drop upload images, while plain text paste is left to CodeMirror', () => {
    const s = setup();
    let prevented = 0;
    s.events.paste({clipboardData: {items: [{kind: 'string'}]}, preventDefault() { prevented++; }});
    assert.equal(prevented, 0);
    s.events.paste({clipboardData: {items: [{kind: 'file', getAsFile: () => png}]}, preventDefault() { prevented++; }});
    s.events.drop(s.cm, {dataTransfer: {files: [png]}, stopPropagation() {}, preventDefault() { prevented++; }});
    assert.equal(prevented, 2);
    assert.equal(s.requests.length, 2);
});

test('unsupported dropped files are consumed with an explicit rejection', () => {
    const s = setup();
    let prevented = false;
    s.events.drop(s.cm, {dataTransfer: {files: [{type: 'text/html'}]}, stopPropagation() {}, preventDefault() { prevented = true; }});
    assert.equal(prevented, true);
    assert.equal(s.rejected, 1);
    assert.equal(s.requests.length, 0);
});

test('invalid JSON, missing URL, HTTP failures and timeouts leave a visible failed marker', () => {
    for (const result of ['null', '{}', 'not JSON', '{"uploaded":"javascript:bad"}', 'http-error', 'timeout', 'abort', 'network']) {
        const s = setup();
        s.events.change({target: {files: [png]}, stopPropagation() {}, preventDefault() {}});
        const xhr = s.requests[0];
        if (result === 'timeout') xhr.ontimeout();
        else if (result === 'abort') xhr.onabort();
        else if (result === 'network') xhr.onerror();
        else xhr.finish(result, result === 'http-error' ? 503 : 200);
        assert.equal(s.pending, 0, result);
        assert.match(s.cm.text, /Ошибка загрузки файла/, result);
        assert.ok(s.cm.text.startsWith('Selected text must survive.'), result);
    }
});

test('a deliberately deleted placeholder is not reinserted by a late upload response', () => {
    const s = setup();
    s.events.change({target: {files: [png]}, stopPropagation() {}, preventDefault() {}});
    s.cm.text = 'User removed the placeholder.';
    s.requests[0].finish(JSON.stringify({uploaded: 'https://media.example.test/late.png'}));
    assert.equal(s.cm.text, 'User removed the placeholder.');
    assert.equal(s.pending, 0);
});
