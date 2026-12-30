"""Manual migration to fix product categories.

This script updates existing products to have proper categories based on their names,
and ensures the catalogue search works correctly for CPU, GPU, RAM, SSD requests.
"""

import sys
import os
sys.path.insert(0, '/app')

import asyncio
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import async_session_factory
from app.models import Product

# Mapping of keywords to categories
CATEGORY_PATTERNS = [
    ("cpu", "electronics.cpu"),
    ("processor", "electronics.cpu"),
    ("ryzen", "electronics.cpu"),
    ("intel", "electronics.cpu"),
    ("i9", "electronics.cpu"),
    ("i7", "electronics.cpu"),
    ("i5", "electronics.cpu"),
    ("i3", "electronics.cpu"),
    ("ssd", "electronics.ssd"),
    ("nvme", "electronics.ssd"),
    ("ram", "electronics.ram"),
    ("memory", "electronics.ram"),
    ("ddr5", "electronics.ram"),
    ("ddr4", "electronics.ram"),
    ("gpu", "electronics.gpu"),
    ("rtx", "electronics.gpu"),
    ("radeon", "electronics.gpu"),
    ("motherboard", "electronics.motherboard"),
    ("laptop", "electronics.laptop"),
    ("notebook", "electronics.laptop"),
    ("desktop", "electronics.desktop"),
    ("tower", "electronics.desktop"),
    ("computer", "electronics.desktop"),
    ("monitor", "electronics.monitor"),
    ("display", "electronics.monitor"),
    ("ultrafine", "electronics.monitor"),
    ("lg", "electronics.monitor"),
    ("keyboard", "electronics.peripherals"),
    ("mouse", "electronics.peripherals"),
    ("headset", "electronics.peripherals"),
    ("headphone", "electronics.peripherals"),
    ("speaker", "electronics.peripherals"),
]

async def run_migration():
    async with async_session_factory() as session:
        # Get all products
        result = await session.execute(select(Product))
        products = result.scalars().all()
        print(f"Found {len(products)} products to categorize")
        
        for product in products:
            # Determine category from name/brand
            name_lower = product.name.lower()
            brand_lower = product.brand.lower() if product.brand else ""
            
            # Try to match patterns
            new_category = None
            for keyword, cat in CATEGORY_PATTERNS:
                if keyword in name_lower or keyword in brand_lower:
                    new_category = cat
                    break
            
            if not new_category:
                # Fallback based on current category
                if product.category == "electronics.hardware":
                    # Try to guess from name
                    if "ssd" in name_lower:
                        new_category = "electronics.ssd"
                    elif "ram" in name_lower:
                        new_category = "electronics.ram"
                    elif "gpu" in name_lower or "rtx" in name_lower:
                        new_category = "electronics.gpu"
                    elif "cpu" in name_lower:
                        new_category = "electronics.cpu"
                    else:
                        new_category = "electronics.hardware"
                elif product.category == "electronics.laptop":
                    new_category = "electronics.laptop"
                else:
                    new_category = product.category
            
            if new_category and new_category != product.category:
                print(f"Updating '{product.name}' from {product.category} to {new_category}")
                await session.execute(
                    update(Product)
                    .where(Product.id == product.id)
                    .values(category=new_category)
                )
        await session.commit()
        print("Migration complete!")

if __name__ == "__main__":
    asyncio.run(run_migration())
