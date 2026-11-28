"""
GSM-7 SMS Sanitizer & Segment Estimator.

Prevents 70-char Unicode (UCS-2) SMS billing blowups & gateway drops by normalizing
smart quotes, typographic dashes, symbols (TM/(c)/(R)), and stripping emojis on SMS
channels while leaving WhatsApp & Email UTF-8 untouched.
"""
from __future__ import annotations

import unicodedata

GSM7_BASIC = set(
    "@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞ ÆæßÉ !\"#¤%&'()*+,-./0123456789:;<=>?"
    "¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§¿abcdefghijklmnopqrstuvwxyzäöñüà"
)
GSM7_EXTENDED = set("^{}\\[~]|€")

REPLACEMENTS = {
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2013": "-",
    "\u2014": "-",
    "\u2026": "...",
    "\u00a0": " ",
    "\u2122": "TM",
    "\u00a9": "(c)",
    "\u00ae": "(R)",
    "\u2022": "-",
}


def sanitize_gsm7(text: str) -> str:
    """Convert arbitrary UTF-8 message into strict GSM-7 plain text."""
    out = text
    for src, dst in REPLACEMENTS.items():
        out = out.replace(src, dst)

    cleaned: list[str] = []
    for ch in out:
        if ch in GSM7_BASIC or ch in GSM7_EXTENDED:
            cleaned.append(ch)
        else:
            # Attempt ASCII fold (e.g. accented characters not in GSM-7)
            folded = unicodedata.normalize("NFKD", ch).encode("ascii", "ignore").decode("ascii")
            for fch in folded:
                if fch in GSM7_BASIC or fch in GSM7_EXTENDED:
                    cleaned.append(fch)
    return "".join(cleaned).strip()


def count_gsm7_segments(text: str) -> tuple[int, int]:
    """Return (septet_length, segment_count) for a GSM-7 sanitized SMS."""
    sanitized = sanitize_gsm7(text)
    septets = sum(2 if ch in GSM7_EXTENDED else 1 for ch in sanitized)
    if septets == 0:
        return 0, 0
    if septets <= 160:
        return septets, 1
    return septets, (septets + 152) // 153


def render_template_vars(template: str, variables: dict[str, str]) -> str:
    rendered = template
    for key, val in variables.items():
        rendered = rendered.replace(f"[[{key}]]", str(val))
    return rendered
