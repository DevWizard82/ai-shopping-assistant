from dataclasses import FrozenInstanceError

import pytest

from app.domain.normalization.text import (
    NOISE_WORDS,
    NormalizedText,
    normalize_display,
    normalize_match_key,
    tokenize_match_key,
)


def test_original_input_is_preserved_exactly():
    raw = "  Samsung\u00a0Galaxy\u200b  S25+  "
    text = NormalizedText(raw)

    assert text.original == raw
    assert text.original is raw


def test_nfkc_normalizes_full_width_and_compatibility_characters():
    assert normalize_display("ＧＡＬＡＸＹ　Ｓ２５") == "GALAXY S25"
    assert normalize_display("ﬁnal ①") == "final 1"


def test_non_breaking_spaces_become_regular_spaces():
    assert normalize_display("Galaxy\u00a0S25") == "Galaxy S25"
    assert normalize_display("Galaxy\u202fS25") == "Galaxy S25"


def test_zero_width_formatting_characters_are_removed():
    assert normalize_display("Sam\u200bsung\u2060 S\u200d25\ufeff") == "Samsung S25"


def test_whitespace_is_collapsed():
    assert normalize_display("  a \n\t  b  ") == "a b"


def test_punctuation_spacing_is_conservative():
    assert normalize_display("Samsung , Galaxy  S25 ; 256 Go") == (
        "Samsung, Galaxy S25; 256 Go"
    )
    # French decimal commas stay attached to their digits.
    assert normalize_display("Écran 6,7 pouces") == "Écran 6,7 pouces"


def test_case_and_accents_are_preserved_in_display():
    display = normalize_display("ÉCRAN Côté")

    assert display == "ÉCRAN Côté"


def test_accents_are_folded_only_in_match_key():
    assert normalize_match_key("Écran Côté") == "ecran cote"
    assert normalize_display("Écran Côté") == "Écran Côté"


def test_plus_is_meaningful_and_never_dropped():
    assert normalize_match_key("iPhone 15+") == "iphone 15 plus"
    assert normalize_match_key("iPhone 15 Plus") == "iphone 15 plus"
    assert normalize_match_key("iPhone 15") == "iphone 15"
    assert normalize_match_key("iPhone 15+") != normalize_match_key("iPhone 15")


def test_plus_distinguishes_pro_from_pro_plus():
    assert normalize_match_key("Pixel 9 Pro+") == "pixel 9 pro plus"
    assert normalize_match_key("Pixel 9 Pro") == "pixel 9 pro"


def test_decimal_numbers_stay_whole():
    assert normalize_match_key("6.7 pouces") == "6.7 pouces"
    assert normalize_match_key("6.7") != normalize_match_key("6 7")
    assert normalize_match_key("6.7") != normalize_match_key("67")


def test_french_decimal_comma_is_treated_as_a_decimal_point():
    assert normalize_match_key("6,7") == "6.7"


def test_storage_notation_is_token_compatible():
    assert normalize_match_key("256GB") == normalize_match_key("256 GB")
    assert normalize_match_key("256GB") == "256 gb"
    # Binary units are not relabeled as decimal ones by the text engine.
    assert normalize_match_key("8 GiB") != normalize_match_key("8 GB")
    # Go/To aliases are a unit-normalization concern (A2.3), not text.
    assert normalize_match_key("512 Go") == "512 go"


def test_letter_digit_boundaries_are_normalized():
    assert normalize_match_key("S25") == normalize_match_key("S 25")
    assert normalize_match_key("S25") == "s 25"
    assert normalize_match_key("A54 5G") == "a 54 5 g"


def test_french_retail_noise_is_removed_from_match_key_only():
    raw = "Écran 6.7 pouces Neuf"
    text = NormalizedText(raw)

    assert tokenize_match_key(raw) == ("ecran", "6.7", "pouces")
    assert text.display == raw
    assert "neuf" in text.display.casefold()


def test_english_retail_noise_is_removed():
    assert normalize_match_key("Refurbished Sealed iPhone 15") == "iphone 15"


@pytest.mark.parametrize("word", ["plus", "pro", "max", "ultra"])
def test_model_words_are_never_treated_as_noise(word):
    assert word not in NOISE_WORDS
    assert word in normalize_match_key(f"Phone {word}")


def test_brand_words_that_look_like_noise_are_preserved():
    # "New" is part of the brand "New Balance", so it is not a noise word.
    assert normalize_match_key("New Balance 574") == "new balance 574"


def test_casefold_is_used():
    assert normalize_match_key("IPHONE") == "iphone"
    assert normalize_match_key("Straße") == normalize_match_key("STRASSE") == "strasse"


def test_unicode_scripts_are_preserved_as_letters():
    assert normalize_match_key("سامسونغ S25") == "سامسونغ s 25"


def test_ligatures_are_expanded_for_matching():
    assert normalize_match_key("cœur") == "coeur"
    assert normalize_match_key("encyclopædia") == "encyclopaedia"


def test_curly_apostrophes_separate_tokens():
    assert normalize_display("L’Écran") == "L’Écran"
    assert normalize_match_key("L’Écran") == "l ecran"


@pytest.mark.parametrize(
    "raw",
    ["Galaxy–S25", "Galaxy—S25", "Galaxy_S25", "Galaxy/S25"],
)
def test_separators_between_tokens_are_equivalent(raw):
    assert normalize_match_key(raw) == "galaxy s 25"


@pytest.mark.parametrize("raw", ["", "   ", "\u00a0\u200b"])
def test_empty_and_blank_text(raw):
    text = NormalizedText(raw)

    assert text.display == ""
    assert text.match_key == ""
    assert text.original == raw


def test_emoji_only_text_has_no_match_key():
    text = NormalizedText("🔥🛍️")

    assert text.match_key == ""
    assert text.display == "🔥🛍️"


def test_composed_and_decomposed_input_produce_the_same_output():
    composed = "café"
    decomposed = "cafe\u0301"

    assert normalize_display(composed) == normalize_display(decomposed)
    assert normalize_match_key(composed) == normalize_match_key(decomposed)


def test_output_is_deterministic():
    raw = "  Samsung Galaxy S25 Ultra 256GB / 12 Go , Neuf  "

    results = [NormalizedText(raw) for _ in range(5)]

    assert len({text.display for text in results}) == 1
    assert len({text.match_key for text in results}) == 1
    assert len({text.original for text in results}) == 1


def test_tokens_are_returned_as_an_immutable_tuple():
    tokens = tokenize_match_key("Galaxy S25")

    assert tokens == ("galaxy", "s", "25")
    assert isinstance(tokens, tuple)


def test_normalized_text_is_immutable():
    text = NormalizedText("Galaxy S25")

    with pytest.raises(FrozenInstanceError):
        text.display = "changed"

    with pytest.raises(FrozenInstanceError):
        text.match_key = "changed"


@pytest.mark.parametrize("value", [None, 5, b"bytes"])
def test_non_string_text_is_rejected(value):
    with pytest.raises(TypeError, match="string"):
        NormalizedText(value)
