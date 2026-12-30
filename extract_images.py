import sys
import asyncio
from bs4 import BeautifulSoup
import httpx

async def extract_images(url: str) -> list[str]:
    async with httpx.AsyncClient(follow_redirects=True, headers={'User-Agent': 'Mozilla/5.0'}) as client:
        response = await client.get(url)
        soup = BeautifulSoup(response.text, 'html.parser')
        img_urls = set()
        for img in soup.select('img'):
            src = img.get('src')
            if src and src.startswith('http'):
                img_urls.add(src)
            elif img.get('data-src'):
                img_urls.add(img.get('data-src'))
        return list(img_urls)

async def main():
    url = 'https://www.ultrapc.ma/collections/processeurs/products/amd-ryzen-9-7950x'
    urls = await extract_images(url)
    print(f'Found {len(urls)} images')
    for u in urls[:5]:
        print(f'  - {u}')

if __name__ == '__main__':
    asyncio.run(main())
