import sys
sys.path.insert(0, '/app/backend')
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

# Test category filtering
print("Testing /api/v1/products/ category filtering:")
print("=" * 60)

# All products
resp = client.get('/api/v1/products/')
if resp.status_code == 200:
    data = resp.json()
    print(f"Total products: {len(data)}")
    from collections import Counter
    cats = Counter(p['category'] for p in data)
    for c, n in sorted(cats.items()):
        print(f"  {c}: {n}")

# Electronics CPU
resp = client.get('/api/v1/products/', params={'category': 'electronics.cpu'})
if resp.status_code == 200:
    data = resp.json()
    print(f"\nWith category=electronics.cpu: {len(data)} products")
    for p in data:
        print(f"  - {p.get('name')}: {p.get('category')}")

# Electronics laptop
resp = client.get('/api/v1/products/', params={'category': 'electronics.laptop'})
if resp.status_code == 200:
    data = resp.json()
    print(f"\nWith category=electronics.laptop: {len(data)} products")
    for p in data:
        print(f"  - {p.get('name')}: {p.get('category')}")

# Electronics SSD
resp = client.get('/api/v1/products/', params={'category': 'electronics.ssd'})
if resp.status_code == 200:
    data = resp.json()
    print(f"\nWith category=electronics.ssd: {len(data)} products")
    for p in data:
        print(f"  - {p.get('name')}: {p.get('category')}")

# Electronics GPU
resp = client.get('/api/v1/products/', params={'category': 'electronics.gpu'})
if resp.status_code == 200:
    data = resp.json()
    print(f"\nWith category=electronics.gpu: {len(data)} products")
    for p in data:
        print(f"  - {p.get('name')}: {p.get('category')}")

# Electronics RAM
resp = client.get('/api/v1/products/', params={'category': 'electronics.ram'})
if resp.status_code == 200:
    data = resp.json()
    print(f"\nWith category=electronics.ram: {len(data)} products")
    for p in data:
        print(f"  - {p.get('name')}: {p.get('category')}")

