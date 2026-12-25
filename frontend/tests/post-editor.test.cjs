const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const {join} = require('node:path');

function setup() {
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
    });
    return {cm, events, requests, get pending() { return pending; }, get rejected() { return rejected; }};
}

const png = {name: 'test.png', type: 'image/png', size: 12};

function articleEditor(text = '', selection = '') {
    let toolbar, keys;
    const cm = {
        text, selection, cursor: {line: 0, ch: text.length},
        constructor: {Pass: Symbol('Pass'), countColumn: s => s.length},
        getCursor() { return this.cursor; },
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
        replaceRange(value, from, to) {
            const offset = ({line, ch}) => this.text.split('\n').slice(0, line)
                .reduce((n, text) => n + text.length + 1, ch);
            this.text = this.text.slice(0, offset(from)) + value + this.text.slice(offset(to));
        },
        setCursor(line, ch) { this.cursor = {line, ch}; },
        addKeyMap(map) { keys = map; },
        focus() {}, on() {},
    };
    class EasyMDE {
        constructor(options) { this.codemirror = cm; toolbar = options.toolbar; }
    }
    const window = {EasyMDE, addEventListener() {}};
    const form = {dataset: {}, querySelector: () => ({}), addEventListener() {}};
    const document = {
        addEventListener(name, init) { if (name === 'DOMContentLoaded') init(); },
        getElementById(id) { return id === 'post-editor' ? {closest: () => form} : null; },
        createElement() { return {}; },
    };
    const inlineAttachment = {editors: {codemirror4: {attach() {}}}};
    runInNewContext(readFileSync(join(__dirname, '../static/js/post-editor.js'), 'utf8'),
        {document, window, EasyMDE, inlineAttachment, setTimeout() {}});
    return {cm, keys, window, click(name) { toolbar.find(b => b.name === name).action({codemirror: cm}); }};
}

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
