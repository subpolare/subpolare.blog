from datetime import datetime

from django.http import Http404
from django.shortcuts import render, redirect, get_object_or_404
from django.utils.translation import gettext_lazy as _, get_language
from django.views.decorators.cache import never_cache

from posts.forms import PostEditForm
from posts.editor import admin_only
from posts.models import Post
from posts.social_palettes import PALETTES
from posts.renderers import render_list, render_list_all, render_post
from subpolare.posts import POST_TYPES
from map.views import public_markers


def index(request):
    top_post = Post.visible_objects()\
        .filter(is_visible_on_home_page=True)\
        .order_by("-published_at")\
        .first()
    
    latest_posts = Post.visible_objects()\
        .filter(type__in=["blog", "world", "years"], is_visible_on_home_page=True)\
        .exclude(id=top_post.id if top_post else None)\
        .order_by("-published_at")[:6]

    return render(request, "index.html", {
        "map_markers": list(public_markers()),
        "blocks": [
            {
                "template": "index/main.html",
                "post": top_post
            },
            {
                "title": "",
                "template": "index/posts3.html",
                "posts": latest_posts
            },
            {
                "title": _("Обо мне"),
                "template": "index/about.html",
                "posts": [],
            },
            {
                "template": "index/map.html",
            },
        ],
    })


def list_posts(request, post_type="all"):
    posts = Post.visible_objects().select_related()

    if post_type and post_type != "all":
        if post_type not in POST_TYPES:
            raise Http404()

        posts = posts.filter(type=post_type)
        if not posts.exists():
            return render(request, "message.html", {
                "title": _("Здесь пока ничего нет"),
                "message": _("Я ещё не добавил посты в этот раздел"),
            })

        return render_list(request, post_type, posts)

    if not posts.exists():
        return render(request, "message.html", {
            "title": _("Здесь пока ничего нет"),
            "message": _("Я ещё не опубликовал ни одной записи"),
        })

    return render_list_all(request, posts)


def show_post(request, post_type, post_slug):
    post = get_object_or_404(Post, slug=post_slug, lang=get_language())

    # post_type can be changed
    if post.type != post_type:
        return redirect("show_post", post.type, post.slug)

    # post_type can be removed
    if post_type not in POST_TYPES:
        raise Http404()

    # A preview flag must not expose drafts to anonymous visitors or regular users.
    if not post.is_visible and not (
        request.GET.get("preview") and request.user.is_authenticated and request.user.is_superuser
    ):
        raise Http404()

    from mirrors.view_counts import record_view
    record_view(post.id)

    if post.url:
        return redirect(post.url)

    translations = Post.objects.filter(
        type=post.type,
        slug=post.slug,
        is_visible=True,
        published_at__lte=datetime.utcnow(),
    ).exclude(
        lang=get_language()
    ).order_by("lang")

    return render_post(request, post, {
        "post": post,
        "translations": translations,
    })


@never_cache
@admin_only
def edit_post(request, post_type, post_slug):
    post = get_object_or_404(Post, type=post_type, slug=post_slug, lang=get_language())

    if request.method == "POST":
        form = PostEditForm(request.POST, instance=post)
        if form.is_valid():
            form.save()
            target = "show_post" if post.is_published() else "edit_post"
            return redirect(target, post_type=post.type, post_slug=post.slug)
    else:
        form = PostEditForm(instance=post)

    return render(request, "posts/edit.html", {
        "form": form,
        "palettes": PALETTES,
        # Keep the working preview URL even if a submitted address failed validation.
        "post_type": post_type,
        "post_slug": post_slug,
    })
