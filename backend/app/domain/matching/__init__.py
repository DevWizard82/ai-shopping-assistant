"""Pure, framework-independent matching contracts and signal construction."""

from app.domain.matching.family import match_family
from app.domain.matching.family_key import (
    FamilyKey,
    FamilyKeyComparison,
    FamilyKeyRelation,
    build_family_key,
    compare_family_keys,
    same_resolved_components,
)
from app.domain.matching.policy import (
    BoundDiscriminatorPolicy,
    MatchPolicy,
    MpnLevel,
    RegistryCompatibility,
    VariantDiscriminatorPolicy,
)
from app.domain.matching.product import match_product
from app.domain.matching.results import (
    FamilyMatchResult,
    MatchOutcome,
    MatchSignal,
    OverallRelation,
    ProductMatchResult,
    SignalDirection,
    SignalKind,
    SignalStrength,
    VariantMatchResult,
)
from app.domain.matching.signals import (
    MatchCandidate,
    build_family_signals,
    build_variant_signals,
)
from app.domain.matching.variant import match_variant
from app.domain.matching.variant_key import VariantKey, build_variant_key

__all__ = [
    "BoundDiscriminatorPolicy",
    "FamilyKey",
    "FamilyKeyComparison",
    "FamilyKeyRelation",
    "FamilyMatchResult",
    "MatchCandidate",
    "MatchOutcome",
    "MatchPolicy",
    "MatchSignal",
    "MpnLevel",
    "OverallRelation",
    "ProductMatchResult",
    "RegistryCompatibility",
    "SignalDirection",
    "SignalKind",
    "SignalStrength",
    "VariantDiscriminatorPolicy",
    "VariantKey",
    "VariantMatchResult",
    "build_family_key",
    "build_family_signals",
    "build_variant_key",
    "build_variant_signals",
    "compare_family_keys",
    "match_family",
    "match_product",
    "match_variant",
    "same_resolved_components",
]
