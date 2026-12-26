"""The four approved swatches for each family of cover photographs."""
from colorsys import rgb_to_hsv
import re


PALETTES = {"fog": "Туман", "moss": "Мох", "tide": "Прилив", "heather": "Вереск"}
HEX_COLOR = re.compile(r"#[a-fA-F0-9]{6}")

# Order follows PALETTES. The lighter sets account for bright sky behind the title.
SWATCHES = {
    "neutral": ("#E1E3EB", "#DFE6D8", "#D0E8E7", "#E9DFE9"),
    "warm_dark": ("#ACBFC3", "#ADBD9E", "#93C4BD", "#CAAFBA"),
    "warm_light": ("#C4BFCD", "#C7C49E", "#ADCBBF", "#CDB9B0"),
    "cool_dark": ("#A2BBD1", "#99BCB2", "#8ABBC6", "#B6B1CC"),
    "cool_light": ("#D2E5ED", "#CFE8D7", "#C3EAEA", "#E4E0F2"),
    "blue_green": ("#D9DBE9", "#C5E2DB", "#C4E1ED", "#E8D8E0"),
}


def selected_color(post):
    value = post.social_title_color or ""
    if value in PALETTES or HEX_COLOR.fullmatch(value):
        return value
    return "moss" if (post.type, post.slug) == ("blog", "coffee") else "fog"


def cover_family(image):
    """Match the visible crop, giving the unobscured right side more weight."""
    sample = image.resize((180, 120))
    weights = [0.0] * 360
    brightness = [0.0] * 360
    count = 0
    for i, pixel in enumerate(sample.getdata()):
        value = max(pixel)
        chroma = value - min(pixel)
        if value < 30 or chroma < 14:
            continue
        count += 1
        hue = round(rgb_to_hsv(*pixel)[0] * 360) % 360
        weight = chroma ** 1.5 * (0.4 + ((i % sample.width + 0.5) / sample.width) ** 2)
        weights[hue] += weight
        brightness[hue] += weight * value
    if count < sample.width * sample.height * 0.03:
        return "neutral"

    # Smooth across adjacent hues and the red/360° boundary.
    def band(values, center):
        return sum(values[(center + d) % 360] * (28 - abs(d)) for d in range(-27, 28))

    peak = max(range(360), key=lambda h: band(weights, h))
    total = band(weights, peak)
    offset = sum(weights[(peak + d) % 360] * (28 - abs(d)) * d for d in range(-27, 28))
    hue = (peak + offset / total) % 360
    if 150 <= hue < 210:
        return "blue_green"
    temperature = "warm" if hue < 90 or hue >= 315 else "cool"
    lightness = "dark" if band(brightness, peak) / total < 125 else "light"
    return f"{temperature}_{lightness}"


def cover_colors(image):
    return dict(zip(PALETTES, SWATCHES[cover_family(image)], strict=True))
