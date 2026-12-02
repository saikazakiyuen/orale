import json
from pathlib import Path
from PIL import Image, ImageOps

ENTRIES_DIR = Path("entries")
IMAGES_DIR = Path("images")
OUTPUT_DIR = Path("_site")
OUTPUT_IMAGES_DIR = OUTPUT_DIR / "images"
MAX_SIZE = 1200  # 長辺を1200pxに揃える（拡大・縮小どちらも対応）


def resize_images() -> None:
    if not IMAGES_DIR.exists():
        return
    OUTPUT_IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    for img_path in IMAGES_DIR.iterdir():
        if img_path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            continue

        with Image.open(img_path) as img:
            # EXIFの向き情報を反映して正位置にする
            img = ImageOps.exif_transpose(img)
            # アスペクト比を維持したまま、長辺が1200pxになる倍率を計算
            w, h = img.size
            scale = MAX_SIZE / max(w, h)
            new_size = (round(w * scale), round(h * scale))

            resized = img.resize(new_size, Image.Resampling.LANCZOS)
            out_path = OUTPUT_IMAGES_DIR / img_path.name

            if img_path.suffix.lower() in (".jpg", ".jpeg"):
                resized = resized.convert("RGB")
                resized.save(out_path, quality=88, optimize=True)
            else:
                resized.save(out_path, optimize=True)


def parse_entry(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8").strip()
    if "---" in raw:
        header_part, body_part = raw.split("---", 1)
    else:
        header_part, body_part = raw, ""

    entry = {"image": "", "title": "", "meta": "", "text": body_part.strip()}
    for line in header_part.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        if key in ("image", "title", "meta"):
            entry[key] = value.strip()
    return entry


def main() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    resize_images()

    md_files = sorted(ENTRIES_DIR.glob("*.md")) if ENTRIES_DIR.exists() else []
    items = [parse_entry(f) for f in md_files]

    js_content = "const items = " + json.dumps(items, ensure_ascii=False, indent=2) + ";\n"
    (OUTPUT_DIR / "data.js").write_text(js_content, encoding="utf-8")
    print(f"Built {len(items)} entries.")


if __name__ == "__main__":
    main()
