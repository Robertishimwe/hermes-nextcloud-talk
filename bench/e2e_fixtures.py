"""Make the files bench/e2e_live.py sends. Each holds a fact the agent can only know by reading it.

    python bench/e2e_fixtures.py [out_dir]
"""
import asyncio
import os
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("E2E_FIXTURES", "/opt/data/cache/scratch/e2e-fixtures"))
VOICE = "Talk recording from 2026-12-21 10-00-00 (Hermes E2E tests).ogg"


def font(size):
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default(size)


def image():
    img = Image.new("RGB", (900, 400), "white")
    draw = ImageDraw.Draw(img)
    draw.text((60, 120), "GIRAFFE 4817", fill="black", font=font(110))
    img.save(OUT / "e2e-image.png")


def shapes():
    img = Image.new("RGB", (600, 300), "white")
    draw = ImageDraw.Draw(img)
    draw.ellipse((60, 60, 240, 240), fill=(20, 60, 230))
    draw.rectangle((360, 60, 540, 240), fill=(230, 30, 30))
    img.save(OUT / "e2e-shapes.png")


def pdf():
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(OUT / "e2e-vault.pdf"), pagesize=A4)
    c.setFont("Helvetica", 16)
    c.drawString(72, 760, "Facilities memo")
    c.drawString(72, 730, "The vault code is TANGERINE 9032.")
    c.save()


def text():
    (OUT / "e2e-inventory.txt").write_text("Inventory note\nThe backup tape is labelled KESTREL-55.\n")


def voice():
    import edge_tts
    mp3 = OUT / "voice.mp3"
    asyncio.run(edge_tts.Communicate(
        "Hi Hermes. The team meeting moved to Thursday at four. The code word is lighthouse. "
        "Please confirm the day and the code word.", "en-GB-RyanNeural").save(str(mp3)))
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-c:a", "libopus", "-b:a", "32k",
                    str(OUT / VOICE)], check=True)
    shutil.copy(OUT / VOICE, OUT / "e2e-voice.ogg")
    mp3.unlink()


def video():
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=duration=4:size=640x360:rate=24",
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast", str(OUT / "e2e-clip.mp4")], check=True)


def big():
    for mb in (24, 26):
        path = OUT / f"e2e-big-{mb}mb.bin"
        if not path.exists() or path.stat().st_size != mb * 1024 * 1024:
            with open(path, "wb") as fh:
                for _ in range(mb):
                    fh.write(os.urandom(1024 * 1024))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for make in (image, shapes, pdf, text, voice, video, big):
        make()
    for path in sorted(OUT.iterdir()):
        print(f"{path.stat().st_size:>10}  {path.name}")
