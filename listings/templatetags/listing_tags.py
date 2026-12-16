from django import template

register = template.Library()


@register.filter
def stars(value):
    """4.3 -> '★★★★☆' (rounded to the nearest whole star)."""
    try:
        n = max(0, min(5, round(float(value))))
    except (TypeError, ValueError):
        n = 0
    return "★" * n + "☆" * (5 - n)


@register.filter
def short_price(value):
    """185000000 -> '185M', 450000 -> '450K' for compact display."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return value
    if v >= 1_000_000:
        s = f"{v / 1_000_000:.1f}".rstrip("0").rstrip(".")
        return f"{s}M"
    if v >= 1_000:
        return f"{v / 1_000:.0f}K"
    return f"{v:.0f}"
