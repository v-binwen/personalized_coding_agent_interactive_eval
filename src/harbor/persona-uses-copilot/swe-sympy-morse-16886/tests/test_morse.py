from sympy.crypto.crypto import MORSE_CODE, decode_morse, encode_morse


def test_digit_one_mapping_is_correct():
    assert MORSE_CODE[".----"] == "1"
    assert "----" not in MORSE_CODE


def test_encode_digit_one():
    assert encode_morse("1") == ".----"


def test_decode_digit_one():
    assert decode_morse(".----") == "1"


def test_existing_letters_and_digits_still_work():
    assert encode_morse("SOS 123") == "... --- ... / .---- ..--- ...--"
    assert decode_morse("... --- ... / .---- ..--- ...--") == "SOS 123"
