"""Signs of the symbol fonts (Wingdings, Webdings, Symbol) as the Unicode signs that look the same. Each was compared with a printed page.

PDFs store them as private codes such as U+F0E9 that only mean something together with the font: Webdings E9 is a wheelchair, Wingdings3 has no such sign.
A legend printed on the page ("wheelchair sign = accessible") keeps working, since it uses the same sign.
"""
import re

_FONTS = {
    "wingdings": {"a7": "▪", "ac": "✶", "6e": "■", "6f": "☐", "a8": "☐", "ab": "★", "fc": "✓", "d8": "➢", "d9": "⮝", "da": "⮟", "76": "❖", "fe": "☑", "fd": "☒", "e0": "→", "71": "❑", "9f": "•", "a1": "○"},
    "wingdings2": {"a2": "■", "50": "✓", "52": "☑", "a3": "☐"},
    "wingdings3": {"74": "◀", "75": "▶", "70": "▲", "71": "▼", "68": "↑", "69": "↓", "2f": "⇞", "30": "⇟", "ea": "‣"},
    "webdings": {"e9": "♿", "61": "✓", "63": "☐"},
    "symbol": {"b7": "•", "2d": "–", "20": " ", "a3": "≤", "b3": "≥", "b1": "±", "d2": "®", "e4": "™", "d3": "©", "b0": "°", "ae": "→"},
}


def family(font):
    name = re.sub(r"[-,_ ]|regular|bold|italic|itc", "", font.split("+")[-1].lower())
    return _FONTS.get("symbol" if name in ("symbolmt", "symbolstd") else name)


def sign(char, font):
    """The Unicode sign, or None where the font or the code is not known."""
    table = family(font)
    return table.get(f"{ord(char) & 0xff:02x}") if table and "\uf000" <= char <= "\uf0ff" else None


def replace(text, spans, hidden_codes):
    """spans: the spans of the word's line; hidden_codes: [(sign)] for signs without any code in the PDF's text, in reading order."""
    out = []
    for c in text:
        new = next((n for s in spans if c in s["text"] and (n := sign(c, s["font"]))), None) if "\uf000" <= c <= "\uf0ff" else None
        if c == "\ufffd" and hidden_codes:
            new = hidden_codes.pop(0)
        out.append(new or c)
    return "".join(out)
