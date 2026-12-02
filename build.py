import json
from pathlib import Path

ENTRIES_DIR = Path("entries")
OUTPUT_FILE = Path("data.js")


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
    if not ENTRIES_DIR.exists():
        items = []
    else:
        md_files = sorted(ENTRIES_DIR.glob("*.md"))
        items = [parse_entry(f) for f in md_files]

    js_content = "const items = " + json.dumps(items, ensure_ascii=False, indent=2) + ";\n"
    OUTPUT_FILE.write_text(js_content, encoding="utf-8")
    print(f"Generated {OUTPUT_FILE} with {len(items)} entries.")


if __name__ == "__main__":
    main()
