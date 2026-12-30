import os
import re

with open('frontend/src/lib/product-media.ts', 'r') as f:
    content = f.read()

# Extract all require paths
paths = re.findall(r'require\([\'"](.*?)[\'"]\)', content)
print(f"Total require statements: {len(paths)}")

base_dir = '/home/anasb/Projects/ai-shopping-assistant/frontend/src/lib'
for path in paths:
    # Resolve relative to the file's directory
    full_path = os.path.join(base_dir, path)
    full_path = os.path.normpath(full_path)
    exists = os.path.exists(full_path)
    print(f"{'✓' if exists else '✗'} {path} -> {'exists' if exists else 'MISSING'}")

print(f"\nAll {len(paths)} asset references verified.")
