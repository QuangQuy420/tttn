"""Tidies the punctuation and capital letters of an answer. The system prompt asks Gemini for
proper Vietnamese; this makes sure of the parts that code can check."""
import re

_SPACE_BEFORE_MARK = re.compile(r"[ \t]+([,.;:!?])(?=\s|$)")
# "nhé.Bạn" -> "nhé. Bạn". Only between a lower-case and an upper-case letter, so prices
# ("1.290.000đ") and abbreviations ("TP.HCM") stay as they are.
_MISSING_SPACE = re.compile(r"([^\W\d_])([.!?])([^\W\d_])")
# Start of the text or of a line (after an optional list marker), or after . ! ? and a space.
# "v.v." does not end a sentence.
_SENTENCE_START = re.compile(
    r"((?:^|\n)[ \t]*(?:[-*•][ \t]+|\d+[.)][ \t]+)?[\"“(]?|(?<!v\.v)[.!?][\"”)]?[ \t]+[\"“(]?)"
    r"([^\W\d_])"
)

# The widget shows plain text: one bullet style, no markdown bold.
_BULLET = re.compile(r"^[ \t]*[*•–][ \t]+", re.MULTILINE)
_BOLD = re.compile(r"\*\*([^*\n]+)\*\*")
_NO_FULL_STOP = re.compile(r"(?:\w|₫|(?<![.!?])[)”\"])$")


def polish(text: str) -> str:
    text = _BOLD.sub(r"\1", _BULLET.sub("- ", text.strip()))
    text = _SPACE_BEFORE_MARK.sub(r"\1", text)
    text = _MISSING_SPACE.sub(_add_space, text)
    text = _SENTENCE_START.sub(lambda match: match.group(1) + match.group(2).upper(), text)
    # An answer that stops on a word or a price gets its full stop.
    return f"{text}." if _NO_FULL_STOP.search(text) else text


def _add_space(match: re.Match[str]) -> str:
    before, mark, after = match.groups()
    return f"{before}{mark} {after}" if before.islower() and after.isupper() else match.group(0)
