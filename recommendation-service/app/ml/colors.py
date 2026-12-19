"""Variant colour names as AI 2 should see them.

The Amazon products carry extra colours that were added only to illustrate the try-on page; their
name ends with "(tham khảo)". They are not real variants, so they must not count as a preference.
Sunglasses also name the lens tint after the frame colour ("Đen · tròng xám"); only the frame colour
is kept, so it matches the same colour on other products.
"""

from collections.abc import Iterable

_REFERENCE_SUFFIX = "(tham khảo)"
_LENS_SEPARATOR = " · tròng "


def is_real_color(name: str) -> bool:
    return not name.endswith(_REFERENCE_SUFFIX)


def model_colors(names: Iterable[str | None]) -> list[str]:
    """Sorted distinct real frame colours."""
    return sorted(
        {
            name.split(_LENS_SEPARATOR)[0]
            for name in names
            if name and is_real_color(name)
        }
    )
