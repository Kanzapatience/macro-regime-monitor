"""Colour themes shared by the social-media video scripts (same palettes as the dashboard).

Accent colours are for marks (lines, fills, borders). Text in an accent colour uses ink(), which in
light mode swaps the pastel for a deeper shade of the same hue so it stays readable on white.
"""
THEMES = {
    "dark": dict(PAGE="#120d1f", SURF="#1b1430", TEXT="#f1eafc", MUTED="#a99bc4", GRID="#2a2140", AXIS="#4a3d66",
                 TEAL="#3aaabf", VIOLET="#9a7cf0", AMBER="#c29026", PINK="#d9468c", GREY="#8a7fa3", SHADE="#c0a0ff",
                 SHADE_ALPHA=0.18, ON_ACCENT="#120d1f"),
    "light": dict(PAGE="#faf7fc", SURF="#ffffff", TEXT="#2a2238", MUTED="#6f6585", GRID="#e2d9ee", AXIS="#d9d0e6",
                  TEAL="#38a9c9", VIOLET="#9a7cf0", AMBER="#c9a227", PINK="#f06f9f", GREY="#a59cb8", SHADE="#c9b8f7",
                  SHADE_ALPHA=0.35, ON_ACCENT="#ffffff"),
}
_INK_LIGHT = {"#38a9c9": "#1f7f97", "#9a7cf0": "#6b4fd8", "#c9a227": "#8a6a0c", "#f06f9f": "#c8346f", "#a59cb8": "#6f6585"}


def apply(name: str, namespace: dict) -> dict:
    """Write the theme's colours into a module's globals and return them."""
    t = THEMES[name]
    namespace.update(t)
    namespace["THEME"] = name
    return t


def ink(colour: str, theme: str) -> str:
    return _INK_LIGHT.get(colour, colour) if theme == "light" else colour
