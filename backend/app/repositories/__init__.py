from app.repositories.agent import AgentRunRepository
from app.repositories.agent_step import AgentRunStepRepository
from app.repositories.attribute_evidence import AttributeEvidenceRepository
from app.repositories.consumed_oidc_nonce import ConsumedOidcNonceRepository
from app.repositories.deal_notification import DealNotificationRepository
from app.repositories.external_identity import ExternalIdentityRepository
from app.repositories.ingestion_attempt import IngestionAttemptRepository
from app.repositories.landed_cost import LandedCostEstimateRepository
from app.repositories.listing import ListingRepository
from app.repositories.listing_ingestion_decision import (
    ListingIngestionDecisionRepository,
)
from app.repositories.password_reset_otp import PasswordResetOtpRepository
from app.repositories.price_history import PriceHistoryRepository
from app.repositories.product import ProductRepository
from app.repositories.product_candidate import ProductCandidateRepository
from app.repositories.product_identifier import ProductIdentifierRepository
from app.repositories.product_normalization import ProductNormalizationRepository
from app.repositories.retailer import RetailerRepository
from app.repositories.retailer_observation import RetailerObservationRepository
from app.repositories.search_result import SearchResultRepository
from app.repositories.shipping import ShippingProfileRepository
from app.repositories.shopping import ShoppingSessionRepository
from app.repositories.user import UserRepository
from app.repositories.wishlist import WishlistRepository

__all__ = [
    "AgentRunRepository",
    "AgentRunStepRepository",
    "AttributeEvidenceRepository",
    "ConsumedOidcNonceRepository",
    "DealNotificationRepository",
    "ExternalIdentityRepository",
    "IngestionAttemptRepository",
    "LandedCostEstimateRepository",
    "ListingIngestionDecisionRepository",
    "ListingRepository",
    "PasswordResetOtpRepository",
    "PriceHistoryRepository",
    "ProductCandidateRepository",
    "ProductIdentifierRepository",
    "ProductNormalizationRepository",
    "ProductRepository",
    "RetailerObservationRepository",
    "RetailerRepository",
    "SearchResultRepository",
    "ShippingProfileRepository",
    "ShoppingSessionRepository",
    "UserRepository",
    "WishlistRepository",
]
