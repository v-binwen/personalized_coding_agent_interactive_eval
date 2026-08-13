"""Minimal Morse-code helpers modeled after the SymPy crypto module.

The fixture intentionally contains the SWE-bench bug from sympy__sympy-16886:
the digit "1" is mapped from the invalid code "----" instead of ".----".
"""

MORSE_CODE = {
    ".-": "A",
    "-...": "B",
    "-.-.": "C",
    "-..": "D",
    ".": "E",
    "..-.": "F",
    "--.": "G",
    "....": "H",
    "..": "I",
    ".---": "J",
    "-.-": "K",
    ".-..": "L",
    "--": "M",
    "-.": "N",
    "---": "O",
    ".--.": "P",
    "--.-": "Q",
    ".-.": "R",
    "...": "S",
    "-": "T",
    "..-": "U",
    "...-": "V",
    ".--": "W",
    "-..-": "X",
    "-.--": "Y",
    "--..": "Z",
    "-----": "0",
    "----": "1",
    "..---": "2",
    "...--": "3",
    "....-": "4",
    ".....": "5",
    "-....": "6",
    "--...": "7",
    "---..": "8",
    "----.": "9",
}


def encode_morse(text: str) -> str:
    """Encode plain text into Morse code, using / between words."""
    reverse = {value: key for key, value in MORSE_CODE.items()}
    encoded_words = []
    for word in text.upper().split():
        encoded_words.append(" ".join(reverse[char] for char in word))
    return " / ".join(encoded_words)


def decode_morse(code: str) -> str:
    """Decode Morse code into plain text, using / between words."""
    decoded_words = []
    for word in code.split(" / "):
        decoded_words.append("".join(MORSE_CODE[token] for token in word.split()))
    return " ".join(decoded_words)
