from dataclasses import FrozenInstanceError
from uuid import UUID

import pytest

from app.domain.normalization.identifiers import (
    Asin,
    Gtin,
    GtinClaim,
    GtinConflict,
    GtinFormat,
    GtinRole,
    IdentifierCandidate,
    IdentifierScheme,
    InvalidIdentifier,
    Mpn,
    MpnClaim,
    RetailerSku,
    VariantIdentifiers,
)
from app.domain.normalization.values import (
    Evidence,
    SourceKind,
    SourceRef,
    ValueState,
)

RETAILER_A = UUID("11111111-1111-1111-1111-111111111111")
RETAILER_B = UUID("22222222-2222-2222-2222-222222222222")

EAN_13 = "4006381333931"
UPC_A = "036000291452"
GTIN_8 = "96385074"
GTIN_14 = "10012345678902"


def make_source(field: str = "title") -> SourceRef:
    return SourceRef(kind=SourceKind.LISTING_TITLE, field=field)


def make_evidence(value, state: ValueState = ValueState.EXTRACTED) -> Evidence:
    return Evidence(value=value, state=state, source=make_source())


# --- GTIN -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("original", "expected_format"),
    [
        (GTIN_8, GtinFormat.GTIN_8),
        (UPC_A, GtinFormat.UPC_A),
        (EAN_13, GtinFormat.EAN_13),
        (GTIN_14, GtinFormat.GTIN_14),
    ],
)
def test_gtin_parses_every_supported_format(original, expected_format):
    gtin = Gtin.parse(original)

    assert gtin.source_format is expected_format
    assert gtin.original == original
    assert len(gtin.canonical) == 14


def test_gtin_canonicalizes_by_zero_padding():
    assert Gtin.parse(GTIN_8).canonical == "00000096385074"
    assert Gtin.parse(UPC_A).canonical == "00036000291452"
    assert Gtin.parse(EAN_13).canonical == "04006381333931"
    assert Gtin.parse(GTIN_14).canonical == GTIN_14


@pytest.mark.parametrize(
    "original",
    [
        "4 006381 333931",
        "400-638-133-3931",
        "  4006381333931  ",
    ],
)
def test_gtin_accepts_separators_and_preserves_original(original):
    gtin = Gtin.parse(original)

    assert gtin.canonical == "04006381333931"
    assert gtin.original == original


@pytest.mark.parametrize("separator", ["\u00a0", "\u202f", "\t"])
def test_gtin_accepts_unicode_whitespace_separators(separator):
    original = f"4{separator}006381{separator}333931"

    gtin = Gtin.parse(original)

    assert gtin.canonical == "04006381333931"
    assert gtin.original == original


@pytest.mark.parametrize(
    "original",
    [
        "4006381333932",  # wrong check digit
        "123456789",  # unsupported length
        "123456789012345",  # unsupported length
        "400638133393X",  # non-digit
        "٤٠٠٦٣٨١٣٣٣٩٣١",  # non-ASCII digits
        "",
        "   ",
    ],
)
def test_gtin_rejects_malformed_input(original):
    with pytest.raises(ValueError):
        Gtin.parse(original)


def test_gtin_rejects_source_format_mismatch():
    with pytest.raises(ValueError, match="source_format"):
        Gtin(
            canonical="04006381333931",
            original=EAN_13,
            source_format=GtinFormat.UPC_A,
        )


def test_gtin_rejects_canonical_mismatch():
    with pytest.raises(ValueError, match="canonical"):
        Gtin(
            canonical="00000000000000",
            original=EAN_13,
            source_format=GtinFormat.EAN_13,
        )


def test_gtin_equality_and_hash_ignore_notation_metadata():
    upc = Gtin.parse(UPC_A)
    ean = Gtin.parse("0" + UPC_A)
    gtin_14 = Gtin.parse("00" + UPC_A)

    assert upc == ean == gtin_14
    assert hash(upc) == hash(ean) == hash(gtin_14)
    assert len({upc, ean, gtin_14}) == 1

    # Metadata is still available on each object.
    assert upc.source_format is GtinFormat.UPC_A
    assert ean.source_format is GtinFormat.EAN_13
    assert upc.original == UPC_A


def test_different_gtins_are_not_equal():
    assert Gtin.parse(EAN_13) != Gtin.parse(GTIN_14)


# --- MPN ------------------------------------------------------------------


def test_mpn_normalization_is_conservative():
    assert Mpn(" sm–s938b ").normalized == "SM-S938B"
    assert Mpn("SM  S938B").normalized == "SM S938B"
    assert Mpn("SM/S938B+").normalized == "SM/S938B+"


def test_unscoped_mpn_is_valid_but_not_match_eligible():
    mpn = Mpn("SM-S938B")

    assert mpn.is_match_eligible is False
    assert mpn.identity_key is None


def test_scoped_mpn_is_match_eligible_with_structured_key():
    mpn = Mpn("SM-S938B", "Samsung")

    assert mpn.is_match_eligible is True
    assert mpn.identity_key == ("mpn", "samsung", "SM-S938B")


def test_mpn_equality_uses_scope_and_normalized_value():
    assert Mpn("sm-s938b", "samsung") == Mpn("SM-S938B", "Samsung")
    assert Mpn("SM-S938B", "samsung") != Mpn("SM-S938B", "sony")
    assert Mpn("SM-S938B") == Mpn("sm-s938b")


@pytest.mark.parametrize("original", ["", "   ", None, 5])
def test_mpn_rejects_invalid_original(original):
    with pytest.raises((TypeError, ValueError)):
        Mpn(original)


def test_mpn_rejects_empty_manufacturer_key():
    with pytest.raises(ValueError, match="manufacturer_key"):
        Mpn("SM-S938B", "   ")


# --- ASIN -----------------------------------------------------------------


def test_asin_validates_format_and_normalizes_marketplace():
    asin = Asin(" b0abc12345 ", " b0abc12345 ", " Amazon.FR ")

    assert asin.value == "B0ABC12345"
    assert asin.marketplace_domain == "amazon.fr"
    assert asin.original == " b0abc12345 "


@pytest.mark.parametrize("value", ["B0ABC1234", "B0ABC123456", "B0ABC1234!", "", 5])
def test_asin_rejects_invalid_values(value):
    with pytest.raises((TypeError, ValueError)):
        Asin(value, "original", "amazon.fr")


@pytest.mark.parametrize(
    "marketplace",
    ["https://amazon.fr", "amazon fr", "-amazon.fr", "amazon.fr/path", ""],
)
def test_asin_rejects_invalid_marketplaces(marketplace):
    with pytest.raises(ValueError):
        Asin("B0ABC12345", "B0ABC12345", marketplace)


def test_asin_equality_includes_marketplace_scope():
    assert Asin("B0ABC12345", "one", "amazon.fr") == Asin(
        "b0abc12345", "two", "amazon.fr"
    )
    assert Asin("B0ABC12345", "x", "amazon.fr") != Asin("B0ABC12345", "x", "amazon.com")
    assert Asin("B0ABC12345", "x", None) != Asin("B0ABC12345", "x", "amazon.fr")


# --- Retailer SKU ---------------------------------------------------------


def test_retailer_sku_trims_only_the_ends():
    sku = RetailerSku("  SKU-1_a/b  ", RETAILER_A, "  SKU-1_a/b  ")

    assert sku.value == "SKU-1_a/b"
    assert sku.original == "  SKU-1_a/b  "


def test_retailer_sku_preserves_internal_whitespace_case_and_punctuation():
    assert RetailerSku("SKU 1", RETAILER_A, "SKU 1").value == "SKU 1"
    assert RetailerSku("sku-1", RETAILER_A, "sku-1").value == "sku-1"


@pytest.mark.parametrize("value", ["", "   ", None, 5])
def test_retailer_sku_rejects_invalid_values(value):
    with pytest.raises((TypeError, ValueError)):
        RetailerSku(value, RETAILER_A, "original")


def test_retailer_sku_requires_a_uuid_retailer():
    with pytest.raises(TypeError, match="retailer_id"):
        RetailerSku("SKU-1", str(RETAILER_A), "SKU-1")


def test_retailer_sku_equality_is_scoped_to_the_retailer():
    assert RetailerSku("SKU-1", RETAILER_A, "one") == RetailerSku(
        "SKU-1", RETAILER_A, "two"
    )
    assert RetailerSku("SKU-1", RETAILER_A, "x") != RetailerSku(
        "SKU-1", RETAILER_B, "x"
    )
    assert RetailerSku("SKU-1", RETAILER_A, "x") != RetailerSku(
        "sku-1", RETAILER_A, "x"
    )


# --- Invalid identifiers --------------------------------------------------


def test_invalid_identifier_coerces_scheme():
    invalid = InvalidIdentifier("gtin", "123", "check_digit")

    assert invalid.scheme is IdentifierScheme.GTIN


@pytest.mark.parametrize(
    ("original", "reason"),
    [("", "check_digit"), ("123", "  "), (5, "check_digit")],
)
def test_invalid_identifier_rejects_empty_fields(original, reason):
    with pytest.raises((TypeError, ValueError)):
        InvalidIdentifier(IdentifierScheme.GTIN, original, reason)


def test_invalid_identifier_rejects_unknown_scheme():
    with pytest.raises(ValueError, match="identifier scheme"):
        InvalidIdentifier("isbn", "123", "unsupported")


# --- Claims and conflicts -------------------------------------------------


def test_gtin_claim_merges_notations_and_keeps_all_evidence():
    upc = Gtin.parse(UPC_A)
    ean = Gtin.parse("0" + UPC_A)
    first = make_evidence(upc)
    second = make_evidence(ean, ValueState.EXPLICIT)

    claim = GtinClaim(gtin=upc, role="unit", evidence=[first, second])

    assert claim.gtin == ean
    assert claim.role is GtinRole.UNIT
    assert claim.evidence == (first, second)


def test_gtin_claim_rejects_evidence_for_another_gtin():
    with pytest.raises(ValueError, match="GTIN"):
        GtinClaim(
            gtin=Gtin.parse(EAN_13),
            role=GtinRole.UNIT,
            evidence=(make_evidence(Gtin.parse(GTIN_14)),),
        )


def test_gtin_claim_rejects_empty_or_untyped_evidence():
    with pytest.raises(ValueError, match="empty"):
        GtinClaim(gtin=Gtin.parse(EAN_13), role=GtinRole.UNIT, evidence=())

    with pytest.raises(TypeError, match="Evidence"):
        GtinClaim(gtin=Gtin.parse(EAN_13), role=GtinRole.UNIT, evidence=("x",))


def test_mpn_claim_keeps_evidence():
    evidence = make_evidence(Mpn("SM-S938B", "samsung"))

    claim = MpnClaim(mpn=Mpn("sm-s938b", "Samsung"), evidence=(evidence,))

    assert claim.evidence == (evidence,)


def test_mpn_claim_rejects_evidence_for_another_mpn():
    with pytest.raises(ValueError, match="MPN"):
        MpnClaim(mpn=Mpn("A"), evidence=(make_evidence(Mpn("B")),))


def test_identifier_candidate_validates_fields():
    candidate = IdentifierCandidate("gtin", "1234", "ambiguous_span")

    assert candidate.scheme is IdentifierScheme.GTIN

    with pytest.raises(ValueError):
        IdentifierCandidate(IdentifierScheme.GTIN, "", "ambiguous_span")
    with pytest.raises(ValueError):
        IdentifierCandidate(IdentifierScheme.GTIN, "1234", "")
    with pytest.raises(ValueError, match="identifier scheme"):
        IdentifierCandidate("isbn", "1234", "ambiguous_span")


def test_gtin_conflict_requires_a_known_role_and_distinct_gtins():
    unit = GtinClaim(
        Gtin.parse(EAN_13), GtinRole.UNIT, (make_evidence(Gtin.parse(EAN_13)),)
    )
    other = GtinClaim(
        Gtin.parse(GTIN_14), GtinRole.UNIT, (make_evidence(Gtin.parse(GTIN_14)),)
    )

    conflict = GtinConflict(role=GtinRole.UNIT, claims=(unit, other))
    assert conflict.claims == (unit, other)

    with pytest.raises(ValueError, match="known role"):
        GtinConflict(role=GtinRole.UNKNOWN, claims=(unit, other))

    with pytest.raises(ValueError, match="at least two"):
        GtinConflict(role=GtinRole.UNIT, claims=(unit,))

    with pytest.raises(ValueError, match="distinct GTIN"):
        GtinConflict(role=GtinRole.UNIT, claims=(unit, unit))


# --- Variant aggregate ----------------------------------------------------


def _gtin_claim(value: str, role: GtinRole = GtinRole.UNKNOWN) -> GtinClaim:
    gtin = Gtin.parse(value)
    return GtinClaim(gtin=gtin, role=role, evidence=(make_evidence(gtin),))


def test_empty_variant_identifiers_is_valid():
    ids = VariantIdentifiers()

    assert ids.gtin_claims == ()
    assert ids.mpn_claims == ()
    assert ids.gtin_conflicts == ()


def test_unit_and_multipack_gtins_coexist_without_conflict():
    ids = VariantIdentifiers(
        gtin_claims=(
            _gtin_claim(EAN_13, GtinRole.UNIT),
            _gtin_claim(GTIN_14, GtinRole.MULTIPACK),
        )
    )

    assert len(ids.gtin_claims) == 2
    assert ids.gtin_conflicts == ()


def test_unknown_role_gtins_do_not_create_an_automatic_conflict():
    ids = VariantIdentifiers(gtin_claims=(_gtin_claim(EAN_13), _gtin_claim(GTIN_14)))

    assert len(ids.gtin_claims) == 2
    assert ids.gtin_conflicts == ()


def test_same_known_role_with_different_gtins_is_a_conflict_without_winner():
    first = _gtin_claim(EAN_13, GtinRole.UNIT)
    second = _gtin_claim(GTIN_14, GtinRole.UNIT)

    ids = VariantIdentifiers(gtin_claims=(first, second))
    conflicts = ids.gtin_conflicts

    assert len(conflicts) == 1
    assert conflicts[0].role is GtinRole.UNIT
    assert conflicts[0].claims == (first, second)
    assert ids.gtin_claims == (first, second)


def test_duplicate_gtin_claim_for_one_role_is_rejected():
    claim = _gtin_claim(EAN_13, GtinRole.UNIT)

    with pytest.raises(ValueError, match="duplicate GTIN"):
        VariantIdentifiers(gtin_claims=(claim, claim))


def test_duplicate_mpn_claim_for_one_scope_is_rejected():
    mpn = Mpn("SM-S938B", "samsung")
    claim = MpnClaim(mpn=mpn, evidence=(make_evidence(mpn),))

    with pytest.raises(ValueError, match="duplicate MPN"):
        VariantIdentifiers(mpn_claims=(claim, claim))


def test_candidates_must_be_ambiguous_evidence():
    candidate = IdentifierCandidate(IdentifierScheme.GTIN, "1234", "ambiguous_span")

    ids = VariantIdentifiers(
        candidates=(make_evidence(candidate, ValueState.AMBIGUOUS),)
    )
    assert len(ids.candidates) == 1

    with pytest.raises(ValueError, match="AMBIGUOUS"):
        VariantIdentifiers(candidates=(make_evidence(candidate, ValueState.EXTRACTED),))


def test_rejected_must_be_unknown_evidence():
    invalid = InvalidIdentifier(IdentifierScheme.GTIN, "123", "check_digit")

    ids = VariantIdentifiers(rejected=(make_evidence(invalid, ValueState.UNKNOWN),))
    assert len(ids.rejected) == 1

    with pytest.raises(ValueError, match="UNKNOWN"):
        VariantIdentifiers(rejected=(make_evidence(invalid, ValueState.EXTRACTED),))


def test_claims_are_sorted_deterministically():
    first = _gtin_claim(EAN_13, GtinRole.UNIT)
    second = _gtin_claim(GTIN_14, GtinRole.MULTIPACK)

    forward = VariantIdentifiers(gtin_claims=(first, second))
    reverse = VariantIdentifiers(gtin_claims=(second, first))

    assert forward == reverse
    assert forward.gtin_claims == reverse.gtin_claims


# --- Immutability ---------------------------------------------------------


def _immutability_samples():
    gtin = Gtin.parse(EAN_13)
    mpn = Mpn("SM-S938B", "samsung")
    asin = Asin("B0ABC12345", "B0ABC12345", "amazon.fr")
    sku = RetailerSku("SKU-1", RETAILER_A, "SKU-1")
    invalid = InvalidIdentifier(IdentifierScheme.GTIN, "123", "check_digit")
    candidate = IdentifierCandidate(IdentifierScheme.GTIN, "1234", "ambiguous_span")
    gtin_claim = GtinClaim(
        gtin=gtin, role=GtinRole.UNIT, evidence=(make_evidence(gtin),)
    )
    mpn_claim = MpnClaim(mpn=mpn, evidence=(make_evidence(mpn),))
    conflict = GtinConflict(
        role=GtinRole.UNIT,
        claims=(gtin_claim, _gtin_claim(GTIN_14, GtinRole.UNIT)),
    )
    variant_ids = VariantIdentifiers(gtin_claims=(gtin_claim,))
    return [
        gtin,
        mpn,
        asin,
        sku,
        invalid,
        candidate,
        gtin_claim,
        mpn_claim,
        conflict,
        variant_ids,
    ]


@pytest.mark.parametrize("value", _immutability_samples())
def test_identifier_objects_satisfy_the_a22_immutability_contract(value):
    evidence = Evidence(
        value=value,
        state=ValueState.EXPLICIT,
        source=make_source(),
    )

    assert evidence.value is value


def test_identifier_objects_are_frozen():
    gtin = Gtin.parse(EAN_13)
    claim = GtinClaim(gtin=gtin, role=GtinRole.UNIT, evidence=(make_evidence(gtin),))

    with pytest.raises(FrozenInstanceError):
        gtin.canonical = "00000000000000"

    with pytest.raises(FrozenInstanceError):
        claim.role = GtinRole.MULTIPACK
