(() => {
    'use strict';

    function initialize(root) {
        const form = root.closest('form');
        const image = root.querySelector('img');
        const ink = root.querySelector('.social-ink');
        const status = root.querySelector('.social-status');
        const choices = root.querySelectorAll('input[type="radio"]');
        const custom = root.querySelector('input[value="custom"]');
        const picker = root.querySelector('input[type="color"]');
        const hex = root.querySelector('input[type="text"]');
        let colors = {};
        let timer;
        let pending;

        function updateColor() {
            const selected = root.querySelector('input[type="radio"]:checked');
            const value = hex.value.trim().replace(/^#?([a-f0-9]{6})$/i, '#$1').toUpperCase();
            const valid = /^#[A-F0-9]{6}$/.test(value);
            if (custom.checked && valid) {
                picker.value = value;
            }
            if (!custom.checked && !hex.dataset.edited && colors[selected.value]) {
                picker.value = hex.value = colors[selected.value];
            }
            hex.setCustomValidity(custom.checked && !valid ? 'Укажи цвет в формате #AABBCC.' : '');
            ink.style.backgroundColor = custom.checked ? picker.value : (colors[selected.value] || '');
        }

        if (custom.checked) {
            hex.dataset.edited = '1';
        }
        choices.forEach(input => input.addEventListener('change', updateColor));
        picker.addEventListener('input', () => {
            custom.checked = true;
            hex.dataset.edited = '1';
            hex.value = picker.value.toUpperCase();
            updateColor();
        });
        hex.addEventListener('input', () => {
            custom.checked = true;
            hex.dataset.edited = '1';
            updateColor();
        });
        hex.addEventListener('change', () => {
            if (hex.validity.valid) {
                hex.value = picker.value.toUpperCase();
            }
        });

        async function preview() {
            const controller = new AbortController();
            pending = controller;
            const data = new FormData();
            data.set('csrfmiddlewaretoken', form.elements.csrfmiddlewaretoken.value);
            data.set('post_id', root.dataset.postId);
            for (const field of fields) {
                data.set(field.name, field.value);
            }
            try {
                const response = await fetch(root.dataset.previewUrl, {
                    method: 'POST', body: data, signal: controller.signal, mode: 'same-origin',
                });
                if (!response.ok) {
                    throw new Error('preview');
                }
                const result = await response.json();
                if (controller.signal.aborted) {
                    return;
                }
                colors = result.colors;
                for (const input of choices) {
                    if (input !== custom) {
                        input.closest('label').querySelector('.social-swatch').style.backgroundColor = colors[input.value];
                    }
                }
                image.src = result.background;
                ink.style.maskImage = 'url("' + result.mask + '")';
                updateColor();
                status.hidden = true;
                image.hidden = ink.hidden = false;
            } catch (error) {
                if (!controller.signal.aborted) {
                    image.hidden = ink.hidden = true;
                    status.hidden = false;
                    status.textContent = 'Не удалось загрузить превью';
                }
            }
        }

        const fields = ['title', 'og_title', 'subtitle', 'author', 'image', 'og_image']
            .map(name => form.elements[name]).filter(Boolean);
        fields.forEach(field => field.addEventListener('input', () => {
            if (pending) {
                pending.abort();
            }
            clearTimeout(timer);
            timer = setTimeout(preview, 350);
        }));
        preview();
    }

    document.addEventListener('DOMContentLoaded', () => {
        document.querySelectorAll('.social-picker').forEach(initialize);
    });
})();
