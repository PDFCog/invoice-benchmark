"""Image-only "scans" of benchmark PDFs, to test reading invoices that have no text layer.

  python3 scanify.py data scans 5     # SRC DST SEED (needs pdftoppm, Pillow, numpy)

Each page is rendered at 150, 200 or 300 dpi, tilted up to 1.5 degrees, sometimes blurred, darkened,
given sensor noise and saved as a JPEG of quality 45 to 85: roughly a phone or office scanner.
Ground truth (*.truth.json) is copied next to each scan.
"""
import random, subprocess, sys, io, shutil
from pathlib import Path
from PIL import Image, ImageFilter
import numpy as np
src, dst, seed = Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]); dst.mkdir(exist_ok=True)
rng = random.Random(seed)
for pdf in sorted(src.glob("*.pdf")):
    tmp = dst / "_r"; tmp.mkdir(exist_ok=True)
    dpi = rng.choice([150, 200, 300])
    subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png", str(pdf), str(tmp / "p")], check=True)
    pages = []
    for png in sorted(tmp.glob("p-*.png")):
        im = Image.open(png).convert("L")
        im = im.rotate(rng.uniform(-1.5, 1.5), resample=Image.BICUBIC, expand=False, fillcolor=255)
        if rng.random() < 0.6: im = im.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 0.9)))
        a = np.asarray(im).astype(np.int16)
        a = a * rng.uniform(0.85, 1.0) + rng.uniform(0, 25)
        a = a + np.random.default_rng(rng.randrange(1 << 30)).normal(0, rng.uniform(2, 9), a.shape)
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        buf = io.BytesIO(); im.save(buf, "JPEG", quality=rng.randint(45, 85)); buf.seek(0)
        pages.append(Image.open(buf).convert("L"))
    pages[0].save(dst / pdf.name, "PDF", resolution=dpi, save_all=True, append_images=pages[1:])
    shutil.rmtree(tmp)
    truth = pdf.with_name(pdf.stem + ".truth.json")
    if truth.exists(): shutil.copy(truth, dst / truth.name)
