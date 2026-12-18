"""Product and listing identifiers with explicit identity semantics.

Variant-owned identifiers (GTIN, MPN) describe a product configuration.
Listing-owned identifiers (ASIN, retailer SKU) describe a retailer offer.
Source metadata stays in :class:`~app.domain.normalization.values.Evidence`;
value objects never embed a ``SourceRef``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import StrEnum
from uuid import UUID

from app.domain.normalization.values import Evidence, ValueState

__all__ = [
    "Asin",
    "Gtin",
    "GtinClaim",
    "GtinConflict",
    "GtinFormat",
    "GtinRole",
    "IdentifierCandidate",
    "IdentifierScheme",
    "InvalidIdentifier",
    "Mpn",
    "MpnClaim",
    "RetailerSku",
    "VariantIdentifiers",
]

_GTIN_CANONICAL_LENGTH = 14
_GTIN_FORMATS = {
    8: "GTIN_8",
    12: "UPC_A",
    13: "EAN_13",
    14: "GTIN_14",
}
_ASIN_PATTERN = re.compile(r"[A-Z0-9]{10}")
_MARKETPLACE_PATTERN = re.compile(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?")
_MPN_DASHES = "\u2010\u2011\u2012\u2013\u2014\u2212"


class IdentifierScheme(StrEnum):
    """The kind of identifier, independent of who owns it."""

    GTIN = "gtin"
    MPN = "mpn"
    ASIN = "asin"
    RETAILER_SKU = "retailer_sku"


class GtinFormat(StrEnum):
    """The notation a GTIN was written in."""

    GTIN_8 = "gtin_8"
    UPC_A = "upc_a"
    EAN_13 = "ean_13"
    GTIN_14 = "gtin_14"


class GtinRole(StrEnum):
    """Packaging level a GTIN describes, when known."""

    UNIT = "unit"
    MULTIPACK = "multipack"
    CASE = "case"
    UNKNOWN = "unknown"


def _require_str(value: object, name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string, got {type(value).__name__}")
    return value


def _require_non_empty_str(value: object, name: str) -> str:
    text = _require_str(value, name)
    if not text.strip():
        raise ValueError(f"{name} must not be empty")
    return text


def _coerce_enum(enum_type, value: object, name: str):
    try:
        return enum_type(value)
    except ValueError as exc:
        raise ValueError(f"unknown {name}: {value!r}") from exc


def _freeze_tuple(value: object, name: str) -> tuple:
    try:
        return tuple(value)  # type: ignore[arg-type]
    except TypeError as exc:
        raise TypeError(f"{name} must be an iterable") from exc


def _freeze_evidence(value: object, name: str) -> tuple[Evidence, ...]:
    frozen = _freeze_tuple(value, name)

    if not frozen:
        raise ValueError(f"{name} must not be empty")

    for item in frozen:
        if not isinstance(item, Evidence):
            raise TypeError(f"{name} must contain only Evidence records")

    return frozen


def _gtin_check_digit(body: str) -> int:
    total = 0
    for index, char in enumerate(reversed(body)):
        total += int(char) * (3 if index % 2 == 0 else 1)
    return (10 - total % 10) % 10


def _extract_gtin_digits(original: str) -> str:
    digits: list[str] = []

    for char in original.strip():
        if char == "-" or char.isspace():
            continue
        if "0" <= char <= "9":
            digits.append(char)
        else:
            raise ValueError(f"GTIN contains a non-digit character: {char!r}")

    if not digits:
        raise ValueError("GTIN must contain at least one digit")

    return "".join(digits)


@dataclass(frozen=True, slots=True)
class Gtin:
    """A validated GTIN, canonicalized to 14 digits.

    ``canonical`` is the identity: GTIN-8, UPC-A and EAN-13 notations of the
    same code are equal. ``original`` and ``source_format`` are display
    metadata excluded from equality and hashing.
    """

    canonical: str
    original: str = field(compare=False)
    source_format: GtinFormat = field(compare=False)

    def __post_init__(self) -> None:
        canonical = _require_str(self.canonical, "canonical")
        original = _require_str(self.original, "original")
        source_format = _coerce_enum(GtinFormat, self.source_format, "GTIN format")

        digits = _extract_gtin_digits(original)
        expected_format = _GTIN_FORMATS.get(len(digits))
        if expected_format is None:
            raise ValueError(f"unsupported GTIN length: {len(digits)}")
        if source_format is not GtinFormat[expected_format]:
            raise ValueError(
                f"source_format {source_format.value!r} does not match "
                f"{len(digits)} digits"
            )
        if _gtin_check_digit(digits[:-1]) != int(digits[-1]):
            raise ValueError("GTIN check digit is invalid")
        if canonical != digits.zfill(_GTIN_CANONICAL_LENGTH):
            raise ValueError("canonical must be the zero-padded GTIN-14 form")

        object.__setattr__(self, "source_format", source_format)

    @classmethod
    def parse(cls, original: str) -> Gtin:
        """Build a GTIN from a supported notation, raising ``ValueError``."""
        digits = _extract_gtin_digits(_require_str(original, "original"))
        format_name = _GTIN_FORMATS.get(len(digits))
        if format_name is None:
            raise ValueError(f"unsupported GTIN length: {len(digits)}")

        return cls(
            canonical=digits.zfill(_GTIN_CANONICAL_LENGTH),
            original=original,
            source_format=GtinFormat[format_name],
        )


def normalize_mpn(original: str) -> str:
    """Conservative MPN match form: uppercase, collapsed, unified dashes.

    Punctuation such as ``.``, ``/`` and ``+`` is kept because it can be
    significant. Case-insensitive matching is a decision of this form, while
    ``Mpn.original`` keeps the manufacturer's notation.
    """
    value = _require_non_empty_str(original, "original").strip().upper()
    value = re.sub(r"\s+", " ", value)

    for dash in _MPN_DASHES:
        value = value.replace(dash, "-")

    return value


@dataclass(frozen=True, slots=True)
class Mpn:
    """A manufacturer part number.

    Equality uses ``normalized`` and ``manufacturer_key`` only. An MPN without
    a manufacturer scope is a valid value but cannot participate in matching:
    MPNs are never assumed globally unique.
    """

    original: str = field(compare=False)
    manufacturer_key: str | None = None
    normalized: str = field(init=False)

    def __post_init__(self) -> None:
        original = _require_non_empty_str(self.original, "original")
        object.__setattr__(self, "normalized", normalize_mpn(original))

        if self.manufacturer_key is not None:
            key = _require_non_empty_str(self.manufacturer_key, "manufacturer_key")
            object.__setattr__(self, "manufacturer_key", key.strip().casefold())

    @property
    def is_match_eligible(self) -> bool:
        return self.manufacturer_key is not None and bool(self.normalized)

    @property
    def identity_key(self) -> tuple[str, str, str] | None:
        """Structured manufacturer-scoped key, or ``None`` when ineligible."""
        manufacturer = self.manufacturer_key
        if manufacturer is None or not self.normalized:
            return None
        return ("mpn", manufacturer, self.normalized)


@dataclass(frozen=True, slots=True)
class Asin:
    """An Amazon-standard identification number, scoped to a marketplace.

    Validation is format-only: it does not prove the ASIN exists or that the
    product is sold by Amazon. ``original`` is display metadata.
    """

    value: str
    original: str = field(compare=False)
    marketplace_domain: str | None = None

    def __post_init__(self) -> None:
        value = _require_non_empty_str(self.value, "value").strip().upper()
        if _ASIN_PATTERN.fullmatch(value) is None:
            raise ValueError("ASIN must be exactly 10 alphanumeric characters")
        object.__setattr__(self, "value", value)

        _require_str(self.original, "original")

        if self.marketplace_domain is not None:
            domain = _require_non_empty_str(
                self.marketplace_domain, "marketplace_domain"
            )
            domain = domain.strip().lower()
            if _MARKETPLACE_PATTERN.fullmatch(domain) is None:
                raise ValueError(
                    "marketplace_domain must be a lowercase host such as amazon.fr"
                )
            object.__setattr__(self, "marketplace_domain", domain)


@dataclass(frozen=True, slots=True)
class RetailerSku:
    """An opaque retailer identifier, scoped to one retailer.

    Only leading/trailing whitespace is removed. Internal whitespace, case and
    punctuation are preserved because they may be significant. Retailer-
    specific canonicalization belongs to an adapter outside the domain.
    """

    value: str
    retailer_id: UUID
    original: str = field(compare=False)

    def __post_init__(self) -> None:
        value = _require_non_empty_str(self.value, "value").strip()
        object.__setattr__(self, "value", value)

        if not isinstance(self.retailer_id, UUID):
            raise TypeError("retailer_id must be a UUID")

        _require_str(self.original, "original")


@dataclass(frozen=True, slots=True)
class InvalidIdentifier:
    """A rejected identifier attempt. It never establishes identity."""

    scheme: IdentifierScheme
    original: str
    reason: str

    def __post_init__(self) -> None:
        scheme = _coerce_enum(IdentifierScheme, self.scheme, "identifier scheme")
        object.__setattr__(self, "scheme", scheme)
        _require_non_empty_str(self.original, "original")
        _require_non_empty_str(self.reason, "reason")


@dataclass(frozen=True, slots=True)
class GtinClaim:
    """One GTIN at one packaging role, with every supporting evidence record."""

    gtin: Gtin
    role: GtinRole
    evidence: tuple[Evidence[Gtin], ...]

    def __post_init__(self) -> None:
        if not isinstance(self.gtin, Gtin):
            raise TypeError("gtin must be a Gtin")

        role = _coerce_enum(GtinRole, self.role, "GTIN role")
        object.__setattr__(self, "role", role)

        evidence = _freeze_evidence(self.evidence, "GtinClaim.evidence")
        for item in evidence:
            if item.value != self.gtin:
                raise ValueError(
                    "GtinClaim evidence must all identify the claim's GTIN"
                )
        object.__setattr__(self, "evidence", evidence)


@dataclass(frozen=True, slots=True)
class MpnClaim:
    """One MPN, with every supporting evidence record."""

    mpn: Mpn
    evidence: tuple[Evidence[Mpn], ...]

    def __post_init__(self) -> None:
        if not isinstance(self.mpn, Mpn):
            raise TypeError("mpn must be an Mpn")

        evidence = _freeze_evidence(self.evidence, "MpnClaim.evidence")
        for item in evidence:
            if item.value != self.mpn:
                raise ValueError("MpnClaim evidence must all identify the claim's MPN")
        object.__setattr__(self, "evidence", evidence)


@dataclass(frozen=True, slots=True)
class IdentifierCandidate:
    """An uncommitted reading of a text span, never a claim."""

    scheme: IdentifierScheme
    text: str
    reason: str

    def __post_init__(self) -> None:
        scheme = _coerce_enum(IdentifierScheme, self.scheme, "identifier scheme")
        object.__setattr__(self, "scheme", scheme)
        _require_non_empty_str(self.text, "text")
        _require_non_empty_str(self.reason, "reason")


@dataclass(frozen=True, slots=True)
class GtinConflict:
    """Different GTINs claimed for the same known packaging role.

    No GTIN is selected as a winner.
    """

    role: GtinRole
    claims: tuple[GtinClaim, ...]

    def __post_init__(self) -> None:
        role = _coerce_enum(GtinRole, self.role, "GTIN role")
        if role is GtinRole.UNKNOWN:
            raise ValueError("a GTIN conflict requires a known role")
        object.__setattr__(self, "role", role)

        claims = _freeze_tuple(self.claims, "GtinConflict.claims")
        if len(claims) < 2:
            raise ValueError("a GTIN conflict needs at least two claims")

        for claim in claims:
            if not isinstance(claim, GtinClaim):
                raise TypeError("GtinConflict.claims must contain GtinClaim records")
            if claim.role is not role:
                raise ValueError("all conflicting claims must share the role")

        if len({claim.gtin.canonical for claim in claims}) < 2:
            raise ValueError("a GTIN conflict needs at least two distinct GTINs")

        object.__setattr__(self, "claims", claims)


@dataclass(frozen=True, slots=True)
class VariantIdentifiers:
    """All identifier claims for one product variant.

    Multiple GTINs coexist. A conflict is declared only when different GTINs
    share the same known packaging role. Unknown-role claims never conflict,
    because there is no basis for saying they describe the same slot.
    """

    gtin_claims: tuple[GtinClaim, ...] = ()
    mpn_claims: tuple[MpnClaim, ...] = ()
    candidates: tuple[Evidence[IdentifierCandidate], ...] = ()
    rejected: tuple[Evidence[InvalidIdentifier], ...] = ()

    def __post_init__(self) -> None:
        gtin_claims = _freeze_tuple(self.gtin_claims, "gtin_claims")
        mpn_claims = _freeze_tuple(self.mpn_claims, "mpn_claims")
        candidates = _freeze_tuple(self.candidates, "candidates")
        rejected = _freeze_tuple(self.rejected, "rejected")

        for claim in gtin_claims:
            if not isinstance(claim, GtinClaim):
                raise TypeError("gtin_claims must contain GtinClaim records")
        for claim in mpn_claims:
            if not isinstance(claim, MpnClaim):
                raise TypeError("mpn_claims must contain MpnClaim records")
        for item in candidates:
            if not isinstance(item, Evidence) or item.state is not ValueState.AMBIGUOUS:
                raise ValueError("candidates must be AMBIGUOUS Evidence records")
        for item in rejected:
            if not isinstance(item, Evidence) or item.state is not ValueState.UNKNOWN:
                raise ValueError("rejected must be UNKNOWN Evidence records")

        gtin_keys = [(claim.gtin.canonical, claim.role) for claim in gtin_claims]
        if len(gtin_keys) != len(set(gtin_keys)):
            raise ValueError("duplicate GTIN claim for the same role")

        mpn_keys = [
            (claim.mpn.manufacturer_key, claim.mpn.normalized) for claim in mpn_claims
        ]
        if len(mpn_keys) != len(set(mpn_keys)):
            raise ValueError("duplicate MPN claim for the same scope")

        object.__setattr__(
            self,
            "gtin_claims",
            tuple(
                sorted(
                    gtin_claims,
                    key=lambda claim: (claim.gtin.canonical, claim.role.value),
                )
            ),
        )
        object.__setattr__(
            self,
            "mpn_claims",
            tuple(
                sorted(
                    mpn_claims,
                    key=lambda claim: (
                        claim.mpn.manufacturer_key or "",
                        claim.mpn.normalized,
                    ),
                )
            ),
        )
        object.__setattr__(self, "candidates", candidates)
        object.__setattr__(self, "rejected", rejected)

    @property
    def gtin_conflicts(self) -> tuple[GtinConflict, ...]:
        grouped: dict[GtinRole, list[GtinClaim]] = {}
        for claim in self.gtin_claims:
            if claim.role is GtinRole.UNKNOWN:
                continue
            grouped.setdefault(claim.role, []).append(claim)

        return tuple(
            GtinConflict(role=role, claims=tuple(claims))
            for role, claims in sorted(grouped.items(), key=lambda item: item[0].value)
            if len(claims) > 1
        )
