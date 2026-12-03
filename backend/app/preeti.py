import re

# Multi-character Preeti sequences (checked longest-first)
PREETI_MULTI = {
    "cf}": "औ",
    "cf]": "ओ",
    "cf": "आ",
    "O{": "ई",
    "pm": "ऊ",
    "P]": "ऐ",
    "c+": "अं",
    "cM": "अः",
    "em": "झ",
    "km": "फ",
    "If": "क्ष",
    "if": "ष",
    "0f": "ण",
    "Qm": "क्त",
    "1f": "ज्ञा",
}

# Single-character Preeti mapping
PREETI_SINGLE = {
    # Vowels & matras
    "c": "अ", "O": "इ", "p": "उ", "P": "ए", "C": "ऋ",
    "f": "\u093e",  # ा
    "l": "\u093f",  # ि (moved after consonant below)
    "L": "\u0940",  # ी
    "'": "\u0941",  # ु
    '"': "\u0942",  # ू
    "[": "\u0943",  # ृ
    "]": "\u0947",  # े
    "}": "\u0948",  # ै
    "+": "\u0902",  # ं
    "F": "\u0901",  # ँ
    "M": "\u0903",  # ः
    "\\": "\u094d", # ्
    "|": "\u094d\u0930",  # ्र (e.g. प्र)
    "«": "\u094d\u0930",  # ्र

    # Full consonants
    "s": "क", "v": "ख", "u": "ग", "3": "घ", "ª": "ङ",
    "r": "च", "5": "छ", "h": "ज", "`": "ञ",
    "6": "ट", "7": "ठ", "8": "ड", "9": "ढ", "0": "ण्",
    "t": "त", "y": "थ", "b": "द", "w": "ध", "g": "न",
    "k": "प", "a": "ब", "e": "भ", "d": "म",
    "o": "य", "/": "र", "n": "ल", "j": "व", "z": "श", ";": "स", "x": "ह",
    "1": "ज्ञ", "2": "द्ध", "4": "द्य", "q": "त्र",

    # Half consonants
    "S": "क्", "V": "ख्", "U": "ग्", "R": "च्", "H": "ज्",
    "T": "त्", "Y": "थ्", "W": "ध्", "G": "न्",
    "K": "प्", "A": "ब्", "E": "भ्", "D": "म्",
    "N": "ल्", "J": "व्", "Z": "श्", "I": "ष्", ":": "स्", "X": "ह्",
    "Q": "त्त",

    # Nepali digits & punctuation
    "!": "१", "@": "२", "#": "३", "$": "४", "%": "५",
    "^": "६", "&": "७", "*": "८", "(": "९", ")": "०",
    ".": "।", "=": ".",
}


def looks_like_preeti(text: str, font_names: list[str] | None = None) -> bool:
    """Detect whether a PDF page uses legacy Preeti/Kantipur font."""
    if font_names:
        joined = " ".join(font_names).lower()
        if any(f in joined for f in ("preeti", "kantipur", "sagarmatha", "kanchan")):
            return True

    # If it already contains Unicode Nepali characters, it's NOT Preeti
    if re.search("[\u0900-\u097F]", text):
        return False

    # Look for classic Preeti symbol combos like g], sf], sd{
    preeti_markers = len(re.findall(r"[a-zA-Z0-9][\]\}\{]", text))
    return preeti_markers >= 3


def preeti_to_unicode(text: str) -> str:
    """Convert Preeti-encoded text into clean Unicode Devanagari."""
    out = []
    i = 0

    while i < len(text):
        if text[i : i + 3] in PREETI_MULTI:
            out.append(PREETI_MULTI[text[i : i + 3]])
            i += 3
        elif text[i : i + 2] in PREETI_MULTI:
            out.append(PREETI_MULTI[text[i : i + 2]])
            i += 2
        elif text[i] in PREETI_SINGLE:
            out.append(PREETI_SINGLE[text[i]])
            i += 1
        else:
            out.append(text[i])
            i += 1

    result = "".join(out)

    # Combine ा + े -> ो and ा + ै -> ौ
    result = result.replace("\u093e\u0947", "\u094b")
    result = result.replace("\u093e\u0948", "\u094c")

    # Rule 1: Move ि (\u093f) AFTER the consonant cluster
    result = re.sub(
        "\u093f((?:[\u0915-\u0939]\u094d)*[\u0915-\u0939])",
        "\\1\u093f",
        result,
    )

    # Rule 2: Move { (reph र्) BEFORE the preceding syllable
    result = re.sub(
        "((?:[\u0915-\u0939]\u094d)*[\u0915-\u0939][\u093e-\u094c\u0901\u0902\u0903]*)\\{",
        "\u0930\u094d\\1",
        result,
    )

    return result