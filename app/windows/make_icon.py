"""MeshStation.ico from the page's own icon (static/icons/icon-512.png). Needs Pillow."""
import os
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(HERE, "..", "..", "static", "icons", "icon-512.png")
Image.open(src).convert("RGBA").save(os.path.join(HERE, "MeshStation.ico"),
                                     sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("MeshStation.ico written")
