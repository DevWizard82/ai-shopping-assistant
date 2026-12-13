from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError
from app.repositories import ProductRepository
from app.schemas.product import ProductCreate, ProductUpdate


class ProductService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = ProductRepository(session)

    async def get_product(self, product_id: UUID):
        product = await self.repository.get_by_id(product_id)

        if product is None:
            raise NotFoundError("Product not found")

        return product

    async def get_products(
        self,
        skip: int = 0,
        limit: int = 20,
    ):
        products = await self.repository.get_all(
            skip=skip,
            limit=limit,
        )
        total = await self.repository.count()

        return {
            "items": products,
            "total": total,
            "skip": skip,
            "limit": limit,
        }

    async def create_product(self, product_data: ProductCreate):
        try:
            product = await self.repository.create(product_data)
            await self.session.commit()
            await self.session.refresh(product)

            return product

        except Exception:
            await self.session.rollback()
            raise

    async def update_product(
        self,
        product_id: UUID,
        product_data: ProductUpdate,
    ):
        product = await self.get_product(product_id)

        try:
            updated_product = await self.repository.update(
                product,
                product_data,
            )

            await self.session.commit()
            await self.session.refresh(updated_product)

            return updated_product

        except Exception:
            await self.session.rollback()
            raise

    async def delete_product(self, product_id: UUID):
        product = await self.get_product(product_id)

        try:
            await self.repository.delete(product)
            await self.session.commit()

        except Exception:
            await self.session.rollback()
            raise
