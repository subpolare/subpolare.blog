"""Private preview shared by the article editor and Godmode."""
from base64 import b64encode
from io import BytesIO

from django.http import JsonResponse
from PIL import Image

from posts.social_images import card_domain, card_fields, card_layers, cover_path


def image_data(image, fmt):
    output = BytesIO()
    image.save(output, fmt, quality=92)
    return f"data:image/{fmt.lower()};base64," + b64encode(output.getvalue()).decode("ascii")


def social_preview_response(request, post):
    title, subtitle, author, image, minutes, _ = card_fields(post)
    canvas, mask, colors = card_layers(title, subtitle, author, card_domain(request), cover_path(image), minutes)
    alpha = Image.new("L", canvas.size, 255)
    alpha.putalpha(mask)
    return JsonResponse({
        "background": image_data(canvas, "JPEG"),
        "mask": image_data(alpha, "PNG"),
        "colors": colors,
    })
