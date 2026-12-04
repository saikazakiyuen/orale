import csv
import html
import json
import os
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path

TABLES_SRC_DIR = Path("tables")
SITE_DIR = Path("_site")
TABLES_OUT_DIR = SITE_DIR / "tables"


def csv_to_html(csv_path: Path, title: str) -> str:
    grid = None
    for enc in ("utf-8-sig", "cp932", "utf-8"):
        try:
            with csv_path.open("r", encoding=enc, newline="") as f:
                grid = list(csv.reader(f))
            break
        except UnicodeDecodeError:
            continue
    if not grid or len(grid) < 3:
        raise ValueError(f"CSVデータが不足しています: {csv_path}")

    rows = len(grid)
    cols = max(len(r) for r in grid)
    for r in grid:
        while len(r) < cols:
            r.append("")

    # 「^」は上セルと結合、「<」は左セルと結合
    root = {}
    for r in range(rows):
        for c in range(cols):
            val = grid[r][c].strip()
            if val == "^" and r > 0:
                root[(r, c)] = root[(r - 1, c)]
            elif val == "<" and c > 0:
                root[(r, c)] = root[(r, c - 1)]
            else:
                root[(r, c)] = (r, c)

    groups = defaultdict(list)
    for cell, rt in root.items():
        groups[rt].append(cell)

    spans = {}
    for rt, cells in groups.items():
        rs = [x[0] for x in cells]
        cs = [x[1] for x in cells]
        spans[rt] = (max(rs) - min(rs) + 1, max(cs) - min(cs) + 1)

    # 基点駅リスト（始発地・終着地から「駅」を含むものを抽出）
    endpoint_counts = Counter()
    for r in grid[2:]:
        for idx in (2, 6):
            if idx < len(r):
                v = r[idx].strip()
                if "駅" in v:
                    endpoint_counts[v] += 1
    stations = [s for s, _ in endpoint_counts.most_common()]
    station_options = "\n".join(
        f'            <option value="{html.escape(s)}">{html.escape(s)}</option>'
        for s in stations
    )

    thead_lines = []
    for r in range(2):
        thead_lines.append("          <tr>")
        for c in range(cols):
            if root[(r, c)] != (r, c):
                continue
            rspan, cspan = spans[(r, c)]
            attrs = []
            if rspan > 1:
                attrs.append(f'rowspan="{rspan}"')
            if cspan > 1:
                attrs.append(f'colspan="{cspan}"')
            attr_str = (" " + " ".join(attrs)) if attrs else ""
            thead_lines.append(f"            <th{attr_str}>{html.escape(grid[r][c].strip())}</th>")
        thead_lines.append("          </tr>")

    tbody_lines = []
    for r in range(2, rows):
        route_num = grid[r][1].strip() if cols > 1 else ""
        start_pt = grid[r][2].strip() if cols > 2 else ""
        via_pts = " ".join(
            grid[r][c].strip()
            for c in (3, 4, 5)
            if c < cols and grid[r][c].strip() not in ("", "<", "^")
        )
        end_pt = grid[r][6].strip() if cols > 6 else ""

        tr_attrs = (
            f' data-route="{html.escape(route_num)}"'
            f' data-start="{html.escape(start_pt)}"'
            f' data-end="{html.escape(end_pt)}"'
            f' data-via="{html.escape(via_pts)}"'
        )
        tbody_lines.append(f"          <tr{tr_attrs}>")
        for c in range(cols):
            if root[(r, c)] != (r, c):
                continue
            rspan, cspan = spans[(r, c)]
            attrs = []
            if rspan > 1:
                attrs.append(f'rowspan="{rspan}"')
            if cspan > 1:
                attrs.append(f'colspan="{cspan}"')
            if c >= 7:
                val_str = grid[r][c].strip()
                attrs.append('class="cell-dash"' if val_str in ("-", "") else 'class="cell-code"')
            attr_str = (" " + " ".join(attrs)) if attrs else ""
            tbody_lines.append(f"            <td{attr_str}>{html.escape(grid[r][c].strip())}</td>")
        tbody_lines.append("          </tr>")

    total_rows = rows - 2
    esc_title = html.escape(title)
    thead_html = "\n".join(thead_lines)
    tbody_html = "\n".join(tbody_lines)

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc_title} | Archive Note</title>
  <style>
    :root {{
      --bg-page: #f5f5f5;
      --bg-surface: #ffffff;
      --bg-header: #efefef;
      --bg-hover: #f7f8fa;
      --text-main: #222222;
      --text-sub: #666666;
      --text-muted: #aaaaaa;
      --border-color: #d4d4d4;
      --border-strong: #b8b8b8;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      background-color: var(--bg-page);
      color: var(--text-main);
      font-family: -apple-system, BlinkMacSystemFont, "Hiragino Kaku Gothic ProN", "Hiragino Sans", "Yu Gothic", Meiryo, sans-serif;
      font-size: 13px;
      line-height: 1.5;
    }}
    .container {{ max-width: 1280px; margin: 0 auto; padding: 36px 24px 64px; }}
    header {{
      display: flex; justify-content: space-between; align-items: flex-end;
      border-bottom: 1px solid var(--border-strong); padding-bottom: 14px; margin-bottom: 20px;
      flex-wrap: wrap; gap: 12px;
    }}
    .title-group {{ display: flex; flex-direction: column; gap: 4px; }}
    .site-label {{ font-size: 11px; letter-spacing: 0.14em; color: var(--text-sub); }}
    h1 {{ font-size: 22px; font-weight: 500; letter-spacing: 0.06em; }}
    .nav-links a {{
      color: var(--text-sub); text-decoration: none; font-size: 12px; letter-spacing: 0.08em;
      border: 1px solid var(--border-color); background-color: var(--bg-surface); padding: 5px 14px;
      transition: background-color 0.15s ease, color 0.15s ease;
    }}
    .nav-links a:hover {{ background-color: var(--text-main); color: var(--bg-surface); border-color: var(--text-main); }}
    .filter-bar {{
      background-color: var(--bg-surface); border: 1px solid var(--border-color);
      padding: 14px 16px; margin-bottom: 16px; display: flex; flex-wrap: wrap; align-items: flex-end; gap: 14px;
    }}
    .filter-field {{ display: flex; flex-direction: column; gap: 4px; flex: 1 1 180px; }}
    .filter-field.field-route {{ flex: 0 1 150px; }}
    .filter-field label {{ font-size: 11px; color: var(--text-sub); letter-spacing: 0.06em; }}
    .filter-field input, .filter-field select {{
      height: 32px; padding: 0 10px; border: 1px solid var(--border-color);
      background-color: var(--bg-surface); color: var(--text-main); font-size: 13px; font-family: inherit; outline: none;
    }}
    .filter-field input:focus, .filter-field select:focus {{ border-color: var(--text-main); }}
    .filter-actions {{ display: flex; align-items: center; gap: 12px; margin-left: auto; }}
    .result-count {{ font-size: 12px; color: var(--text-sub); white-space: nowrap; font-variant-numeric: tabular-nums; }}
    .btn-reset {{
      height: 32px; padding: 0 14px; border: 1px solid var(--border-color); background-color: var(--bg-page);
      color: var(--text-sub); font-size: 12px; font-family: inherit; cursor: pointer;
    }}
    .btn-reset:hover {{ background-color: var(--text-main); color: var(--bg-surface); border-color: var(--text-main); }}
    .table-wrapper {{
      background-color: var(--bg-surface); border: 1px solid var(--border-color);
      overflow-x: auto; max-height: calc(100vh - 260px); min-height: 240px; overflow-y: auto;
    }}
    table {{ width: 100%; border-collapse: separate; border-spacing: 0; font-variant-numeric: tabular-nums; white-space: nowrap; }}
    th, td {{
      text-align: center; vertical-align: middle; padding: 7px 10px;
      border-right: 1px solid var(--border-color); border-bottom: 1px solid var(--border-color);
    }}
    th:last-child, td:last-child {{ border-right: none; }}
    tbody tr:last-child td {{ border-bottom: none; }}
    thead th {{
      background-color: var(--bg-header); font-weight: 600; font-size: 12px; position: sticky; z-index: 2;
    }}
    thead tr:first-child th {{ top: 0; }}
    thead tr:nth-child(2) th {{ top: 33px; border-bottom: 1px solid var(--border-strong); }}
    thead tr:first-child th[rowspan="2"] {{ border-bottom: 1px solid var(--border-strong); z-index: 3; }}
    tbody tr:hover td {{ background-color: var(--bg-hover); }}
    tbody tr.hidden-row {{ display: none; }}
    .empty-row td {{ padding: 32px 16px; color: var(--text-sub); }}
    .cell-code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 12.5px; }}
    .cell-dash {{ color: var(--text-muted); }}
    footer {{ margin-top: 24px; text-align: right; font-size: 11px; color: var(--text-sub); }}
    @media (max-width: 768px) {{
      .container {{ padding: 20px 12px 40px; }}
      .filter-field, .filter-field.field-route {{ flex: 1 1 100%; }}
      .filter-actions {{ width: 100%; justify-content: space-between; margin-left: 0; }}
    }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="title-group">
        <span class="site-label">Archive Note / 音声合成対照表</span>
        <h1>{esc_title}</h1>
      </div>
      <nav class="nav-links">
        <a href="../index.html">INDEX</a>
      </nav>
    </header>

    <section class="filter-bar" aria-label="系統検索">
      <div class="filter-field field-route">
        <label for="filter-route">系統番号</label>
        <input type="text" id="filter-route" placeholder="例: 125, 31, 文" autocomplete="off">
      </div>
      <div class="filter-field">
        <label for="filter-station">基点駅（始発・終着）</label>
        <select id="filter-station">
          <option value="">すべての駅</option>
{station_options}
        </select>
      </div>
      <div class="filter-field">
        <label for="filter-via">経由地</label>
        <input type="text" id="filter-via" placeholder="例: 大渕橋, 真弓（スペース区切り可）" autocomplete="off">
      </div>
      <div class="filter-actions">
        <span id="result-count" class="result-count">{total_rows} / {total_rows} 件</span>
        <button type="button" id="btn-reset" class="btn-reset">リセット</button>
      </div>
    </section>

    <main>
      <div class="table-wrapper">
        <table>
          <thead>
{thead_html}
          </thead>
          <tbody id="route-tbody">
{tbody_html}
          <tr id="empty-row" class="empty-row hidden-row">
            <td colspan="{cols}">条件に一致する系統がありません</td>
          </tr>
          </tbody>
        </table>
      </div>
    </main>

    <footer>Archive Note &mdash; {esc_title}</footer>
  </div>

  <script>
    (() => {{
      const routeInput = document.getElementById('filter-route');
      const stationSelect = document.getElementById('filter-station');
      const viaInput = document.getElementById('filter-via');
      const resetBtn = document.getElementById('btn-reset');
      const countEl = document.getElementById('result-count');
      const emptyRow = document.getElementById('empty-row');
      const rows = Array.from(document.querySelectorAll('#route-tbody tr[data-route]'));
      const total = rows.length;
      const normalize = (s) => (s || '').normalize('NFKC').toLowerCase().trim();

      const applyFilter = () => {{
        const qRoute = normalize(routeInput.value);
        const qStation = stationSelect.value;
        const qViaTerms = normalize(viaInput.value).split(/\\s+/).filter(Boolean);
        let visible = 0;

        for (const tr of rows) {{
          const matchRoute = !qRoute || normalize(tr.dataset.route).includes(qRoute);
          let matchStation = true;
          if (qStation) {{
            const s = tr.dataset.start || '';
            const e = tr.dataset.end || '';
            matchStation = s === qStation || e === qStation || (qStation === '富雄駅' && (s === '富雄' || e === '富雄'));
          }}
          const rVia = normalize(tr.dataset.via);
          const matchVia = qViaTerms.length === 0 || qViaTerms.every((t) => rVia.includes(t));
          const show = matchRoute && matchStation && matchVia;
          tr.classList.toggle('hidden-row', !show);
          if (show) visible++;
        }}
        countEl.textContent = `${{visible}} / ${{total}} 件`;
        emptyRow.classList.toggle('hidden-row', visible > 0);
      }};

      routeInput.addEventListener('input', applyFilter);
      stationSelect.addEventListener('change', applyFilter);
      viaInput.addEventListener('input', applyFilter);
      resetBtn.addEventListener('click', () => {{
        routeInput.value = '';
        stationSelect.value = '';
        viaInput.value = '';
        applyFilter();
      }});
    }})();
  </script>
</body>
</html>
"""


def extract_html_title(html_path: Path) -> str:
    text = html_path.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"<h1[^>]*>(.*?)</h1>", text, re.IGNORECASE | re.DOTALL)
    if m:
        return re.sub(r"<[^>]+>", "", m.group(1)).strip()
    return html_path.stem


def main():
    TABLES_OUT_DIR.mkdir(parents=True, exist_ok=True)
    items = []

    if TABLES_SRC_DIR.exists():
        for path in sorted(TABLES_SRC_DIR.iterdir()):
            if path.suffix.lower() == ".csv":
                title = path.stem
                out_name = f"{path.stem}.html"
                out_path = TABLES_OUT_DIR / out_name
                out_path.write_text(csv_to_html(path, title), encoding="utf-8")
                items.append({"title": title, "url": f"tables/{out_name}"})
            elif path.suffix.lower() == ".html":
                title = extract_html_title(path)
                out_path = TABLES_OUT_DIR / path.name
                shutil.copy2(path, out_path)
                items.append({"title": title, "url": f"tables/{path.name}"})

    data_js = "window.ARCHIVE_TABLES = " + json.dumps(items, ensure_ascii=False, indent=2) + ";\n"
    (SITE_DIR / "tables_data.js").write_text(data_js, encoding="utf-8")
    print(f"Built {len(items)} table(s) into {TABLES_OUT_DIR}")


if __name__ == "__main__":
    main()
