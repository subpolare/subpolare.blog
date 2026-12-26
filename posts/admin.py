from base64 import b64encode
from io import BytesIO

from django import forms
from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.template.loader import render_to_string
from django.urls import path
from django.utils.decorators import method_decorator
from django.views.decorators.http import require_POST
from PIL import Image

from posts.models import Post
from posts.social_images import card_domain, card_fields, card_layers, cover_path
from posts.social_palettes import HEX_COLOR, PALETTES, selected_color


class SocialColorWidget(forms.Widget):
    post_id = ""

    class Media:
        css = {"all": ("css/post-social.css",)}
        js = ("js/post-social.js",)

    def id_for_label(self, id_):
        return ""

    def value_from_datadict(self, data, files, name):
        value = data.get(name)
        if value == "custom":
            code = data.get(f"{name}_hex", "").strip()
            return code if code.startswith("#") else f"#{code}"
        return value

    def render(self, name, value, attrs=None, renderer=None):
        return render_to_string("admin/posts/social-color.html", {
            "name": name, "value": value, "id": (attrs or {}).get("id", name), "palettes": PALETTES,
            "custom": value not in PALETTES,
            "hex": value if HEX_COLOR.fullmatch(value or "") else "",
            "post_id": self.post_id,
        })


class PostAdminForm(forms.ModelForm):
    class Meta:
        model = Post
        fields = "__all__"
        widgets = {"social_title_color": SocialColorWidget}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "social_title_color" in self.fields:
            self.initial["social_title_color"] = selected_color(self.instance)
            self.fields["social_title_color"].widget.post_id = "" if self.instance._state.adding else self.instance.pk

    def clean_social_title_color(self):
        value = self.cleaned_data["social_title_color"]
        if "social_title_color" not in self.data:
            return self.instance.social_title_color
        if value in PALETTES:
            return value
        if HEX_COLOR.fullmatch(value or ""):
            return value.upper()
        raise forms.ValidationError("Выбери палитру или укажи цвет в формате #AABBCC.")

    def clean(self):
        cleaned = super().clean()
        if "social_title_color" in self.changed_data:
            # Browsers submit textarea line breaks as CRLF, including untouched Markdown.
            for name in self.changed_data.copy():
                if isinstance(self.fields[name].widget, forms.Textarea):
                    before, after = self.initial.get(name), self.data.get(name)
                    if (isinstance(before, str) and isinstance(after, str)
                            and before.replace("\r\n", "\n") == after.replace("\r\n", "\n")):
                        cleaned[name] = before
                        self.changed_data.remove(name)
        return cleaned


def image_data(image, fmt):
    output = BytesIO()
    image.save(output, fmt, quality=92)
    return f"data:image/{fmt.lower()};base64," + b64encode(output.getvalue()).decode("ascii")


class PostAdmin(admin.ModelAdmin):
    form = PostAdminForm
    list_display = (
        "title", "slug", "type", "lang", "created_at",
        "published_at", "total_views",
        "is_visible"
    )
    ordering = ("-created_at",)
    readonly_fields = ("total_views",)
    exclude = ("view_count",)

    def get_urls(self):
        return [
            path("social-preview/", self.admin_site.admin_view(self.social_preview), name="posts_post_social_preview"),
        ] + super().get_urls()

    @method_decorator(require_POST)
    def social_preview(self, request):
        pk = request.POST.get("post_id")
        if pk:
            post = self.get_object(request, pk)
            if post is None or not self.has_change_permission(request, post):
                raise PermissionDenied
        else:
            if not self.has_add_permission(request):
                raise PermissionDenied
            post = Post()

        # Unsaved edits are used only for this private preview. No remote image fetches.
        for key in ("image", "og_image", "title", "og_title", "subtitle", "author"):
            if key in request.POST:
                setattr(post, key, request.POST[key].strip()[:Post._meta.get_field(key).max_length])
        title, subtitle, author, image, minutes, _ = card_fields(post)
        canvas, mask, colors = card_layers(title, subtitle, author, card_domain(request), cover_path(image), minutes)
        alpha = Image.new("L", canvas.size, 255)
        alpha.putalpha(mask)
        return JsonResponse({
            "background": image_data(canvas, "JPEG"),
            "mask": image_data(alpha, "PNG"),
            "colors": colors,
        })

    def save_model(self, request, obj, form, change):
        if change and form.changed_data == ["social_title_color"]:
            obj.save(flush_cache=False, update_fields=["social_title_color"])
        else:
            super().save_model(request, obj, form, change)

    @admin.display(description="Просмотры на RU и COM")
    def total_views(self, obj):
        return obj.total_view_count


admin.site.register(Post, PostAdmin)
