from uuid import UUID

from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Product, ProductListing, Retailer
from app.schemas.listing import ListingCreate, ListingUpdate


class ListingRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, listing_id: UUID) -> ProductListing | None:
        result = await self.session.execute(
            select(ProductListing).where(ProductListing.id == listing_id)
        )
        return result.scalar_one_or_none()

    async def get_by_external_id(
        self,
        retailer_id: UUID,
        external_id: str,
    ) -> ProductListing | None:
        result = await self.session.execute(
            select(ProductListing).where(
                ProductListing.retailer_id == retailer_id,
                ProductListing.external_id == external_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_product(
        self,
        product_id: UUID,
        skip: int = 0,
        limit: int = 20,
    ) -> list[ProductListing]:
        result = await self.session.execute(
            select(ProductListing)
            .where(ProductListing.product_id == product_id)
            .order_by(ProductListing.price.asc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_all(
        self,
        skip: int = 0,
        limit: int = 20,
    ) -> list[ProductListing]:
        result = await self.session.execute(
            select(ProductListing)
            .order_by(ProductListing.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    def _discovery_statement(
        self,
        *,
        q: str | None = None,
        category: str | None = None,
        brand: str | None = None,
        retailer_id: UUID | None = None,
        min_price: Decimal | None = None,
        max_price: Decimal | None = None,
        in_stock: bool | None = None,
        sort: str = "newest",
    ):
        statement = (
            select(ProductListing, Product, Retailer)
            .join(Retailer, Retailer.id == ProductListing.retailer_id)
            .outerjoin(Product, Product.id == ProductListing.product_id)
            .where(Retailer.is_active.is_(True))
        )
        if q:
            term = f"%{q.strip()}%"
            statement = statement.where(
                or_(
                    ProductListing.title.ilike(term),
                    ProductListing.brand.ilike(term),
                    ProductListing.category.ilike(term),
                    Product.name.ilike(term),
                    Product.brand.ilike(term),
                    Retailer.name.ilike(term),
                )
            )
        if category:
            statement = statement.where(
                func.lower(func.coalesce(ProductListing.category, Product.category))
                == category.strip().lower()
            )
        if brand:
            statement = statement.where(
                func.lower(func.coalesce(ProductListing.brand, Product.brand))
                == brand.strip().lower()
            )
        if retailer_id is not None:
            statement = statement.where(ProductListing.retailer_id == retailer_id)
        if min_price is not None:
            statement = statement.where(ProductListing.price >= min_price)
        if max_price is not None:
            statement = statement.where(ProductListing.price <= max_price)
        if in_stock is True:
            statement = statement.where(
                or_(
                    func.lower(ProductListing.availability) == "in_stock",
                    ProductListing.availability.ilike("%instock%"),
                )
            )
        elif in_stock is False:
            statement = statement.where(
                func.lower(ProductListing.availability) != "in_stock",
                ~ProductListing.availability.ilike("%instock%"),
            )

        if sort == "price_asc":
            statement = statement.order_by(
                ProductListing.price.asc(), ProductListing.id.asc()
            )
        elif sort == "price_desc":
            statement = statement.order_by(
                ProductListing.price.desc(), ProductListing.id.asc()
            )
        else:
            statement = statement.order_by(
                ProductListing.created_at.desc(), ProductListing.id.desc()
            )
        return statement

    async def get_discoveries(
        self,
        *,
        skip: int = 0,
        limit: int = 20,
        **filters,
    ) -> list[tuple[ProductListing, Product | None, Retailer]]:
        statement = self._discovery_statement(**filters).offset(skip).limit(limit)
        rows = (await self.session.execute(statement)).all()
        return [(row[0], row[1], row[2]) for row in rows]

    async def count_discoveries(self, **filters) -> int:
        statement = self._discovery_statement(**filters).order_by(None).subquery()
        return await self.session.scalar(select(func.count()).select_from(statement))

    async def search(
        self,
        query: str,
        skip: int = 0,
        limit: int = 20,
    ) -> list[ProductListing]:
        search_term = f"%{query.strip()}%"

        statement = select(ProductListing).where(
            or_(
                ProductListing.title.ilike(search_term),
                ProductListing.seller_name.ilike(search_term),
            )
        )

        result = await self.session.execute(
            statement.order_by(ProductListing.price.asc()).offset(skip).limit(limit)
        )
        return list(result.scalars().all())

    async def count(self, product_id: UUID | None = None) -> int:
        statement = select(func.count()).select_from(ProductListing)

        if product_id is not None:
            statement = statement.where(ProductListing.product_id == product_id)

        result = await self.session.execute(statement)
        return result.scalar_one()

    async def get_offers_by_product(
        self,
        product_id: UUID,
        skip: int = 0,
        limit: int = 20,
    ) -> list[tuple[ProductListing, Retailer]]:
        statement = (
            select(ProductListing, Retailer)
            .join(Retailer, Retailer.id == ProductListing.retailer_id)
            .where(ProductListing.product_id == product_id)
            .order_by(ProductListing.price.asc(), ProductListing.id.asc())
            .offset(skip)
            .limit(limit)
        )
        rows = (await self.session.execute(statement)).all()
        return [(row[0], row[1]) for row in rows]

    async def create(self, listing_data: ListingCreate) -> ProductListing:
        listing = ProductListing(**listing_data.model_dump())

        self.session.add(listing)
        await self.session.flush()

        return listing

    async def update(
        self,
        listing: ProductListing,
        listing_data: ListingUpdate,
    ) -> ProductListing:
        update_data = listing_data.model_dump(exclude_unset=True)

        for field, value in update_data.items():
            setattr(listing, field, value)

        await self.session.flush()

        return listing

    async def delete(self, listing: ProductListing) -> None:
        await self.session.delete(listing)
        await self.session.flush()
