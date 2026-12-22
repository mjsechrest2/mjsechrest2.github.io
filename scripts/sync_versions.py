#!/usr/bin/env python3
"""Sync live sub-portal version tags in index.html and regenerate og-preview.jpg when changed."""
import os
import re
import sys
import time
import urllib.request
from PIL import Image, ImageDraw, ImageFont, ImageOps

UA = "Mozilla/5.0 (compatible; PelagosResearchBot/1.0; +https://mjsechrest2.github.io/)"
PORTALS = [
    ("ouranos", "OURANOS", "https://mjsechrest2.github.io/ouranos-celestial-forensics/", True),
    ("iris", "IRIS", "https://mjsechrest2.github.io/iris-jwst-gallery/", False),
    ("terra", "Terra Incognita", "https://mjsechrest2.github.io/terra-incognita/", False),
    ("chthonos", "CHTHONOS", "https://mjsechrest2.github.io/chthonos-archaeological-forensics/", True),
    ("pelagos", "Pelagos", "https://mjsechrest2.github.io/pelagos-shipwreck-forensics/", True),
    ("benthos", "Benthos", "https://mjsechrest2.github.io/benthos-seafloor-forensics/", True),
    ("selene", "SELENE", "https://mjsechrest2.github.io/selene-lunar-forensics/", False),
]


def fetch_title_version(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as resp:
        head = resp.read(16000).decode("utf-8", errors="ignore")
    m = re.search(r"<title[^>]*>(.*?)</title>", head, re.S | re.I)
    if not m:
        return None
    title = re.sub(r"\s+", " ", m.group(1)).strip()
    v = re.search(r"\b(v\d+(?:\.\d+)+)\b", title, re.I)
    return v.group(1) if v else None


def load_font(paths, size):
    for p in paths:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def render_og_preview(versions, out_path="og-preview.jpg"):
    w, h = 1200, 630
    bg, surface, frame_bg = (12, 12, 13), (19, 19, 21), (8, 8, 9)
    line, ink, ink_muted = (38, 38, 42), (236, 234, 228), (120, 117, 110)

    canvas = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(canvas)

    f_brand = load_font(["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"], 20)
    f_meta = load_font(["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"], 15)
    f_title = load_font(["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"], 18)
    f_ver = load_font(["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"], 13)

    pad_x, header_y, header_line_y = 34, 22, 58
    draw.text((pad_x, header_y), "PELAGOS RESEARCH", fill=ink, font=f_brand)
    meta_txt = "7 PORTALS"
    bbox = draw.textbbox((0, 0), meta_txt, font=f_meta)
    draw.text((w - pad_x - (bbox[2] - bbox[0]), header_y + 4), meta_txt, fill=ink_muted, font=f_meta)
    draw.line([(pad_x, header_line_y), (w - pad_x, header_line_y)], fill=line, width=1)

    grid_top, grid_bot, gap, cols, rows, cap_h = 74, h - 26, 14, 4, 2, 40
    card_w = (w - 2 * pad_x - (cols - 1) * gap) // cols
    card_h = (grid_bot - grid_top - (rows - 1) * gap) // rows

    for idx, (slug, title, _url, is_contain) in enumerate(PORTALS):
        r, c = divmod(idx, cols)
        span = 2 if idx == len(PORTALS) - 1 else 1
        x0, y0 = pad_x + c * (card_w + gap), grid_top + r * (card_h + gap)
        x1, y1 = x0 + card_w * span + gap * (span - 1), y0 + card_h
        draw.rectangle([x0, y0, x1, y1], fill=surface, outline=line, width=1)
        fx0, fy0, fx1, fy1 = x0 + 1, y0 + 1, x1 - 1, y1 - cap_h
        fw, fh = fx1 - fx0, fy1 - fy0
        draw.rectangle([fx0, fy0, fx1, fy1], fill=frame_bg)

        im = Image.open(f"assets/{slug}.jpg").convert("RGB")
        if is_contain:
            scale = min((fw - 8) / im.width, (fh - 8) / im.height)
            nw, nh = max(1, int(im.width * scale)), max(1, int(im.height * scale))
            canvas.paste(im.resize((nw, nh), Image.LANCZOS), (fx0 + (fw - nw) // 2, fy0 + (fh - nh) // 2))
        else:
            canvas.paste(ImageOps.fit(im, (fw, fh), method=Image.LANCZOS, centering=(0.5, 0.5)), (fx0, fy0))

        draw.line([(x0, fy1), (x1, fy1)], fill=line, width=1)
        ty = fy1 + 10
        draw.text((x0 + 12, ty), title, fill=ink, font=f_title)
        ver = versions[slug]
        vb = draw.textbbox((0, 0), ver, font=f_ver)
        draw.text((x1 - 12 - (vb[2] - vb[0]), ty + 4), ver, fill=ink_muted, font=f_ver)

    canvas.save(out_path, format="JPEG", quality=88, optimize=True)


def main():
    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()

    changed = []
    versions = {}

    for slug, _title, url, _is_contain in PORTALS:
        pat = re.compile(rf'(href="{re.escape(url)}".*?<span class="ver">)([^<]+)(</span>)', re.S)
        m = pat.search(html)
        if not m:
            print(f"WARN: could not locate card for {slug}", file=sys.stderr)
            continue
        cur_ver = m.group(2)
        versions[slug] = cur_ver
        try:
            live_ver = fetch_title_version(url)
        except Exception as exc:
            print(f"WARN: fetch failed for {slug}: {exc}", file=sys.stderr)
            continue
        if live_ver and live_ver != cur_ver:
            html = pat.sub(rf"\g<1>{live_ver}\g<3>", html, count=1)
            versions[slug] = live_ver
            changed.append(f"{slug}: {cur_ver} -> {live_ver}")

    if not changed:
        print("All versions already up to date.")
        return

    stamp = f"{len(PORTALS)}p-{int(time.time())}"
    html = re.sub(
        r'content="https://mjsechrest2\.github\.io/og-preview\.jpg(?:\?v=[^"]*)?"',
        f'content="https://mjsechrest2.github.io/og-preview.jpg?v={stamp}"',
        html,
    )
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html)
    render_og_preview(versions, "og-preview.jpg")
    print("Updated:", ", ".join(changed))


if __name__ == "__main__":
    main()
