import re

from django import forms
from django.forms import ModelForm

from posts.models import Post
from posts.social_palettes import HEX_COLOR, PALETTES, selected_color
from subpolare.posts import POST_TYPES


class PostEditForm(ModelForm):
    type = forms.ChoiceField(label="Раздел", choices=[(key, item.name) for key, item in POST_TYPES.items()])
    slug = forms.SlugField(label="Адрес статьи", max_length=64, allow_unicode=True)
    social_title_color = forms.CharField(widget=forms.HiddenInput, max_length=7)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.initial["social_title_color"] = selected_color(self.instance)
        # Older tabs submit only the four original fields. Never clear omitted properties.
        if self.is_bound:
            for name in self.Meta.fields[4:]:
                if name not in self.data:
                    self.fields[name].disabled = True
                    self.fields[name].required = False

    def clean_slug(self):
        slug = self.cleaned_data["slug"]
        if slug != self.instance.slug and Post.objects.filter(lang=self.instance.lang, slug=slug).exclude(
            pk=self.instance.pk
        ).exists():
            raise forms.ValidationError("Этот адрес уже занят другой статьёй.")
        return slug

    def clean_social_title_color(self):
        choice = self.cleaned_data["social_title_color"]
        if choice in PALETTES:
            return choice
        if HEX_COLOR.fullmatch(choice):
            return choice.upper()
        raise forms.ValidationError("Выбери палитру или укажи цвет в формате #AABBCC.")

    def clean(self):
        cleaned = super().clean()
        # A browser normalizes textarea newlines, even if only the palette changed.
        for name in ("text", "og_description", "title", "subtitle"):
            before, after = self.initial.get(name), self.data.get(name)
            if isinstance(before, str) and isinstance(after, str) and name in cleaned:
                if before.replace("\r\n", "\n") == after.replace("\r\n", "\n"):
                    cleaned[name] = before
        return cleaned

    def save(self, commit=True):
        post = super().save(commit=False)
        if not commit:
            return post
        fields = {name for name in self.changed_data if self.cleaned_data[name] != self.initial.get(name)}
        # The default palette for Coffee is bound to its old address.
        if {"type", "slug"} & fields and "social_title_color" in self.fields:
            fields.add("social_title_color")
        if fields:
            if "text" in fields:
                fields.update(("html_cache", "word_count"))
            post.save(flush_cache="text" in fields, update_fields=fields | {"updated_at"})
        return post

    def clean_text(self):
        text = self.cleaned_data["text"]
        if re.search(r"!\[(?:Загружаю файл|Ошибка загрузки файла)\.\.\. \d+\]\(\)", text):
            raise forms.ValidationError("Дождитесь загрузки изображений или удалите отметки неудачных загрузок.")
        return text

    title = forms.CharField(
        label="Заголовок", max_length=512,
        widget=forms.Textarea(attrs={"rows": 1, "placeholder": "Заголовок", "aria-label": "Заголовок"}),
    )

    subtitle = forms.CharField(
        label="Подзаголовок", max_length=512, required=False,
        widget=forms.Textarea(attrs={"rows": 1, "placeholder": "Подзаголовок", "aria-label": "Подзаголовок"}),
    )

    image = forms.URLField(
        label="Картинка",
        required=False,
    )

    text = forms.CharField(
        label="Текст",
        min_length=0,
        max_length=100000,
        required=True,
        widget=forms.Textarea(
            attrs={
                "id": "post-editor",
            }
        ),
    )

    class Meta:
        model = Post
        fields = [
            "title",
            "subtitle",
            "image",
            "text",
            "slug",
            "type",
            "author",
            "is_visible",
            "is_visible_on_home_page",
            "og_description",
            "social_title_color",
        ]
        widgets = {
            "og_description": forms.Textarea(attrs={"rows": 3}),
            "is_visible": forms.CheckboxInput(attrs={"role": "switch"}),
            "is_visible_on_home_page": forms.CheckboxInput(attrs={"role": "switch"}),
        }
