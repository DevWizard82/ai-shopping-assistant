from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

resp = client.get('/api/v1/products/')
print(f'Status: {resp.status_code}')
if resp.status_code == 200:
    data = resp.json()
    print(f'Total: {len(data)}')
    from collections import Counter
    cats = Counter(p['category'] for p in data)
    for c, n in sorted(cats.items()):
        print(f'  {c}: {n}')

resp2 = client.get('/api/v1/products/', params={'category': 'electronics.cpu'})
print(f'\nGET /api/v1/products/?category=electronics.cpu status: {resp2.status_code}')
if resp2.status_code == 200:
    data2 = resp2.json()
    print(f'Products with cpu category: {len(data2)}')
    for p in data2:
        print(f'  - {p.get("name")}: {p.get("category")}')

resp3 = client.get('/api/v1/products/', params={'category': 'electronics.laptop'})
print(f'\nGET /api/v1/products/?category=electronics.laptop status: {resp3.status_code}')
if resp3.status_code == 200:
    data3 = resp3.json()
    print(f'Products with laptop category: {len(data3)}')
    for p in data3:
        print(f'  - {p.get("name")}: {p.get("category")}')

resp4 = client.get('/api/v1/products/', params={'category': 'electronics.ssd'})
print(f'\nGET /api/v1/products/?category=electronics.ssd status: {resp4.status_code}')
if resp4.status_code == 200:
    data4 = resp4.json()
    print(f'Products with ssd category: {len(data4)}')
    for p in data4:
        print(f'  - {p.get("name")}: {p.get("category")}')

resp5 = client.get('/api/v1/products/', params={'category': 'electronics.gpu'})
print(f'\nGET /api/v1/products/?category=electronics.gpu status: {resp5.status_code}')
if resp5.status_code == 200:
    data5 = resp5.json()
    print(f'Products with gpu category: {len(data5)}')
    for p in data5:
        print(f'  - {p.get("name")}: {p.get("category")}')

resp6 = client.get('/api/v1/products/', params={'category': 'electronics.ram'})
print(f'\nGET /api/v1/products/?category=electronics.ram status: {resp6.status_code}')
if resp6.status_code == 200:
    data6 = resp6.json()
    print(f'Products with ram category: {len(data6)}')
    for p in data6:
        print(f'  - {p.get("name")}: {p.get("category")}')
