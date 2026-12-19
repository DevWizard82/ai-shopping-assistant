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
    "VariantMatchResult",
    "build_family_key",
    "build_family_signals",
    "build_variant_signals",
    "compare_family_keys",
    "match_family",
    "same_resolved_components",
]
