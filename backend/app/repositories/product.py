from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Product, ProductListing
from app.schemas.product import ProductCreate, ProductUpdate


class ProductRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, product_id: UUID) -> Product | None:
        result = await self.session.execute(
            select(Product).where(Product.id == product_id)
        )
        return result.scalar_one_or_none()

    async def get_by_name(self, name: str) -> Product | None:
        result = await self.session.execute(
            select(Product).where(func.lower(Product.name) == name.strip().lower())
        )
        return result.scalar_one_or_none()

    async def get_all(
        self,
        skip: int = 0,
        limit: int = 20,
    ) -> list[Product]:
        result = await self.session.execute(
            select(Product)
            .order_by(Product.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all())

    async def count(self) -> int:
        result = await self.session.execute(select(func.count()).select_from(Product))
        return result.scalar_one()

    async def search(
        self,
        query: str,
        skip: int = 0,
        limit: int = 20,
    ) -> list[Product]:
        search_term = f"%{query.strip()}%"

        statement = select(Product).where(
            or_(
                Product.name.ilike(search_term),
                Product.brand.ilike(search_term),
                Product.category.ilike(search_term),
            )
        )

        result = await self.session.execute(
            statement.order_by(Product.created_at.desc()).offset(skip).limit(limit)
        )
        return list(result.scalars().all())

    def _filtered_statement(
        self,
        *,
        category: str | None = None,
        brand: str | None = None,
        status: str | None = None,
        retailer_id: UUID | None = None,
        q: str | None = None,
    ):
        statement = select(Product)

        if category is not None:
            statement = statement.where(
                func.lower(Product.category) == category.strip().lower()
            )
        if brand is not None:
            normalized = brand.strip().casefold()
            statement = statement.where(
                or_(
                    Product.normalized_brand == normalized,
                    func.lower(Product.brand) == brand.strip().lower(),
                )
            )
        if status is not None:
            statement = statement.where(Product.status == status)
        if retailer_id is not None:
            statement = statement.where(
                Product.id.in_(
                    select(ProductListing.product_id).where(
                        ProductListing.retailer_id == retailer_id
                    )
                )
            )
        if q is not None and q.strip():
            term = f"%{q.strip()}%"
            statement = statement.where(
                or_(
                    Product.name.ilike(term),
                    Product.brand.ilike(term),
                    Product.category.ilike(term),
                )
            )
        return statement

    async def get_filtered(
        self,
        skip: int = 0,
        limit: int = 20,
        **filters,
    ) -> list[Product]:
        statement = (
            self._filtered_statement(**filters)
            .order_by(Product.created_at.desc(), Product.id.desc())
            .offset(skip)
            .limit(limit)
        )
        return list((await self.session.execute(statement)).scalars().all())

    async def count_filtered(self, **filters) -> int:
        statement = select(func.count()).select_from(
            self._filtered_statement(**filters).subquery()
        )
        return (await self.session.execute(statement)).scalar_one()

    async def create(self, product_data: ProductCreate) -> Product:
        product = Product(**product_data.model_dump())

        self.session.add(product)
        await self.session.flush()

        return product

    async def update(
        self,
        product: Product,
        product_data: ProductUpdate,
    ) -> Product:
        update_data = product_data.model_dump(exclude_unset=True)

        for field, value in update_data.items():
            setattr(product, field, value)

        await self.session.flush()

        return product

    async def delete(self, product: Product) -> None:
        await self.session.delete(product)
        await self.session.flush()
