import csv
import html
import json
import re
import shutil
from collections import Counter, defaultdict
from pathlib import Path

TABLES_SRC_DIR = Path("tables")
SITE_DIR = Path("_site")
TABLES_OUT_DIR = SITE_DIR / "tables"

# ファイル名(拡張子なし) → 日本語タイトルの対応表（必要に応じて追加）
TITLE_MAP = {
    "kitayamato_2017": "北大和営業所",
}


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

    # 種別・基点地（駅 / 駅以外の3系統以上）の抽出
    type_counts = Counter()
    has_blank_type = False
    station_counts = Counter()
    non_station_ep_counts = Counter()

    for r in grid[2:]:
        t = r[0].strip() if cols > 0 else ""
        if t:
            type_counts[t] += 1
        else:
            has_blank_type = True

        # 1行（1系統）内での重複を除いてカウント
        ep_set = set()
        for idx in (2, 6):
            if idx < cols:
                v = r[idx].strip()
                if v:
                    ep_set.add(v)
        for v in ep_set:
            if "駅" in v:
                station_counts[v] += 1
            else:
                non_station_ep_counts[v] += 1

        # 経由地のみに現れる駅も基点地候補に追加
        for idx in (3, 4, 5):
            if idx < cols:
                v = r[idx].strip()
                if "駅" in v and v not in ep_set:
                    station_counts[v] += 1

    # 種別プルダウン生成
    type_options_list = ['            <option value="">すべての種別</option>']
    if has_blank_type:
        type_options_list.append('            <option value="__NONE__">普通（種別なし）</option>')
    for t, _ in type_counts.most_common():
        type_options_list.append(f'            <option value="{html.escape(t)}">{html.escape(t)}</option>')
    type_options = "\n".join(type_options_list)

    # 基点地プルダウン生成（駅 + 駅以外の3系統以上）
    stations = [s for s, _ in station_counts.most_common()]
    major_places = [p for p, cnt in non_station_ep_counts.most_common() if cnt >= 3]

    base_options_list = ['            <option value="">すべての基点地</option>']
    if stations:
        base_options_list.append('            <optgroup label="駅">')
        for s in stations:
            base_options_list.append(f'              <option value="{html.escape(s)}">{html.escape(s)}</option>')
        base_options_list.append('            </optgroup>')
    if major_places:
        base_options_list.append('            <optgroup label="駅以外の主要基点（3系統以上）">')
        for p in major_places:
            base_options_list.append(f'              <option value="{html.escape(p)}">{html.escape(p)}</option>')
        base_options_list.append('            </optgroup>')
    base_options = "\n".join(base_options_list)

    # ヘッダー行生成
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

    def has_code(row, indices):
        for idx in indices:
            if idx < cols:
                v = row[idx].strip()
                if v and v not in ("-", "<", "^"):
                    return "1"
        return "0"

    # データ行生成
    tbody_lines = []
    for r in range(2, rows):
        row = grid[r]
        route_type = row[0].strip() if cols > 0 else ""
        route_num = row[1].strip() if cols > 1 else ""
        start_pt = row[2].strip() if cols > 2 else ""
        via_list = [
            row[c].strip()
            for c in (3, 4, 5)
            if c < cols and row[c].strip() not in ("", "<", "^")
        ]
        via_pts = " ".join(via_list)
        end_pt = row[6].strip() if cols > 6 else ""

        all_places = [p for p in [start_pt, *via_list, end_pt] if p]
        places_joined = "|".join(all_places)

        has_normal = has_code(row, (7, 8))
        has_free = has_code(row, (9, 10))
        has_late = has_code(row, (11,))
        has_special = has_code(row, (12,))

        tr_attrs = (
            f' data-type="{html.escape(route_type)}"'
            f' data-route="{html.escape(route_num)}"'
            f' data-places="{html.escape(places_joined)}"'
            f' data-via="{html.escape(via_pts)}"'
            f' data-normal="{has_normal}"'
            f' data-free="{has_free}"'
            f' data-late="{has_late}"'
            f' data-special="{has_special}"'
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
                val_str = row[c].strip()
                attrs.append('class="cell-dash"' if val_str in ("-", "") else 'class="cell-code"')
            attr_str = (" " + " ".join(attrs)) if attrs else ""
            tbody_lines.append(f"            <td{attr_str}>{html.escape(row[c].strip())}</td>")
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
    .container {{ max-width: 1280px; margin: 0 auto; padding: 32px 24px 64px; }}
    header {{
      display: flex; justify-content: space-between; align-items: flex-end;
      border-bottom: 1px solid var(--border-strong); padding-bottom: 14px; margin-bottom: 18px;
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

    /* 検索パネル */
    .filter-panel {{
      background-color: var(--bg-surface); border: 1px solid var(--border-color);
      padding: 14px 16px; margin-bottom: 16px; display: flex; flex-direction: column; gap: 12px;
    }}
    .filter-row {{
      display: flex; flex-wrap: wrap; align-items: flex-end; gap: 14px;
    }}
    .filter-row-bottom {{
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
      gap: 12px; padding-top: 10px; border-top: 1px solid #eeeeee;
    }}
    .filter-field {{ display: flex; flex-direction: column; gap: 4px; flex: 1 1 180px; }}
    .filter-field.field-sm {{ flex: 0 1 140px; }}
    .filter-field label {{ font-size: 11px; color: var(--text-sub); letter-spacing: 0.06em; }}
    .filter-field input, .filter-field select {{
      height: 32px; padding: 0 10px; border: 1px solid var(--border-color);
      background-color: var(--bg-surface); color: var(--text-main); font-size: 13px; font-family: inherit; outline: none;
    }}
    .filter-field input:focus, .filter-field select:focus {{ border-color: var(--text-main); }}

    /* チェックボックス＆AND/OR */
    .code-filters {{
      display: flex; flex-wrap: wrap; align-items: center; gap: 14px;
    }}
    .code-filter-label {{
      font-size: 11px; color: var(--text-sub); letter-spacing: 0.06em;
    }}
    .check-group {{
      display: flex; flex-wrap: wrap; align-items: center; gap: 12px;
    }}
    .check-item {{
      display: inline-flex; align-items: center; gap: 5px; font-size: 12.5px; cursor: pointer; user-select: none;
    }}
    .check-item input {{ cursor: pointer; accent-color: var(--text-main); }}
    .mode-group {{
      display: inline-flex; border: 1px solid var(--border-color); overflow: hidden;
    }}
    .mode-group label {{
      display: inline-flex; align-items: center; padding: 3px 10px; font-size: 11.5px;
      cursor: pointer; color: var(--text-sub); background: var(--bg-surface); user-select: none;
      border-right: 1px solid var(--border-color);
    }}
    .mode-group label:last-child {{ border-right: none; }}
    .mode-group input {{ display: none; }}
    .mode-group label:has(input:checked) {{
      background: var(--text-main); color: var(--bg-surface);
    }}

    .filter-actions {{ display: flex; align-items: center; gap: 12px; margin-left: auto; }}
    .result-count {{ font-size: 12px; color: var(--text-sub); white-space: nowrap; font-variant-numeric: tabular-nums; }}
    .btn-reset {{
      height: 30px; padding: 0 14px; border: 1px solid var(--border-color); background-color: var(--bg-page);
      color: var(--text-sub); font-size: 12px; font-family: inherit; cursor: pointer;
    }}
    .btn-reset:hover {{ background-color: var(--text-main); color: var(--bg-surface); border-color: var(--text-main); }}

    /* テーブル（始発地・経由地3列・終着地の5列を等幅固定） */
    .table-wrapper {{
      background-color: var(--bg-surface); border: 1px solid var(--border-color);
      overflow-x: auto; max-height: calc(100vh - 300px); min-height: 240px; overflow-y: auto;
    }}
    table {{
      width: 100%;
      min-width: 1220px;
      table-layout: fixed;
      border-collapse: separate;
      border-spacing: 0;
      font-variant-numeric: tabular-nums;
    }}
    col.col-type {{ width: 56px; }}
    col.col-route {{ width: 68px; }}
    col.col-place {{ width: 138px; }}
    col.col-code {{ width: 68px; }}

    th, td {{
      text-align: center;
      vertical-align: middle;
      padding: 7px 6px;
      border-right: 1px solid var(--border-color);
      border-bottom: 1px solid var(--border-color);
      overflow-wrap: anywhere;
      word-break: break-word;
    }}
    th:last-child, td:last-child {{ border-right: none; }}
    tbody tr:last-child td {{ border-bottom: none; }}
    thead th {{
      background-color: var(--bg-header); font-weight: 600; font-size: 12px; position: sticky; z-index: 2;
      white-space: nowrap;
    }}
    thead tr:first-child th {{ top: 0; }}
    thead tr:nth-child(2) th {{ top: 33px; border-bottom: 1px solid var(--border-strong); }}
    thead tr:first-child th[rowspan="2"] {{ border-bottom: 1px solid var(--border-strong); z-index: 3; }}
    tbody tr:hover td {{ background-color: var(--bg-hover); }}
    tbody tr.hidden-row {{ display: none; }}
    .empty-row td {{ padding: 32px 16px; color: var(--text-sub); }}
    .cell-code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; font-size: 12.5px; white-space: nowrap; }}
    .cell-dash {{ color: var(--text-muted); }}
    footer {{ margin-top: 24px; text-align: right; font-size: 11px; color: var(--text-sub); }}
    @media (max-width: 768px) {{
      .container {{ padding: 20px 12px 40px; }}
      .filter-field, .filter-field.field-sm {{ flex: 1 1 100%; }}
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

    <section class="filter-panel" aria-label="系統検索">
      <div class="filter-row">
        <div class="filter-field field-sm">
          <label for="filter-type">種別</label>
          <select id="filter-type">
{type_options}
          </select>
        </div>
        <div class="filter-field field-sm">
          <label for="filter-route">系統番号</label>
          <input type="text" id="filter-route" placeholder="例: 125, 31, 文" autocomplete="off">
        </div>
        <div class="filter-field">
          <label for="filter-base">基点地（始発・経由・終着）</label>
          <select id="filter-base">
{base_options}
          </select>
        </div>
        <div class="filter-field">
          <label for="filter-via">経由地</label>
          <input type="text" id="filter-via" placeholder="例: 大渕橋, 真弓（スペース区切り可）" autocomplete="off">
        </div>
      </div>

      <div class="filter-row-bottom">
        <div class="code-filters">
          <span class="code-filter-label">設定区分：</span>
          <div class="check-group">
            <label class="check-item"><input type="checkbox" name="code-cat" value="normal"> 通常</label>
            <label class="check-item"><input type="checkbox" name="code-cat" value="free"> 自由乗降</label>
            <label class="check-item"><input type="checkbox" name="code-cat" value="late"> 深夜</label>
            <label class="check-item"><input type="checkbox" name="code-cat" value="special"> 特殊</label>
          </div>
          <div class="mode-group" role="radiogroup" aria-label="検索条件の結合">
            <label><input type="radio" name="code-mode" value="and" checked> AND</label>
            <label><input type="radio" name="code-mode" value="or"> OR</label>
          </div>
        </div>
        <div class="filter-actions">
          <span id="result-count" class="result-count">{total_rows} / {total_rows} 件</span>
          <button type="button" id="btn-reset" class="btn-reset">リセット</button>
        </div>
      </div>
    </section>

    <main>
      <div class="table-wrapper">
        <table>
          <colgroup>
            <col class="col-type">
            <col class="col-route">
            <col class="col-place">
            <col class="col-place">
            <col class="col-place">
            <col class="col-place">
            <col class="col-place">
            <col class="col-code">
            <col class="col-code">
            <col class="col-code">
            <col class="col-code">
            <col class="col-code">
            <col class="col-code">
          </colgroup>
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
      const typeSelect = document.getElementById('filter-type');
      const routeInput = document.getElementById('filter-route');
      const baseSelect = document.getElementById('filter-base');
      const viaInput = document.getElementById('filter-via');
      const codeCheckboxes = Array.from(document.querySelectorAll('input[name="code-cat"]'));
      const codeModeRadios = Array.from(document.querySelectorAll('input[name="code-mode"]'));
      const resetBtn = document.getElementById('btn-reset');
      const countEl = document.getElementById('result-count');
      const emptyRow = document.getElementById('empty-row');
      const rows = Array.from(document.querySelectorAll('#route-tbody tr[data-route]'));
      const total = rows.length;
      const normalize = (s) => (s || '').normalize('NFKC').toLowerCase().trim();

      const matchBasePlace = (places, qBase) => {{
        if (!qBase) return true;
        if (places.includes(qBase)) return true;
        // 表記ゆれ対応
        if (qBase === '富雄駅' && places.includes('富雄')) return true;
        if (qBase === '白庭台駅' && places.includes('白庭台')) return true;
        if (qBase === '学研奈良登美ヶ丘駅' && places.some((p) => p.includes('学研奈良登美'))) return true;
        return false;
      }};

      const applyFilter = () => {{
        const qType = typeSelect.value;
        const qRoute = normalize(routeInput.value);
        const qBase = baseSelect.value;
        const qViaTerms = normalize(viaInput.value).split(/\\s+/).filter(Boolean);
        const selectedCats = codeCheckboxes.filter((cb) => cb.checked).map((cb) => cb.value);
        const mode = (codeModeRadios.find((r) => r.checked) || {{ value: 'and' }}).value;

        let visible = 0;

        for (const tr of rows) {{
          const rType = tr.dataset.type || '';
          let matchType = true;
          if (qType === '__NONE__') {{
            matchType = rType === '';
          }} else if (qType) {{
            matchType = rType === qType;
          }}

          const matchRoute = !qRoute || normalize(tr.dataset.route).includes(qRoute);

          const places = (tr.dataset.places || '').split('|').filter(Boolean);
          const matchBase = matchBasePlace(places, qBase);

          const rVia = normalize(tr.dataset.via);
          const matchVia = qViaTerms.length === 0 || qViaTerms.every((t) => rVia.includes(t));

          let matchCats = true;
          if (selectedCats.length > 0) {{
            if (mode === 'and') {{
              matchCats = selectedCats.every((cat) => tr.dataset[cat] === '1');
            }} else {{
              matchCats = selectedCats.some((cat) => tr.dataset[cat] === '1');
            }}
          }}

          const show = matchType && matchRoute && matchBase && matchVia && matchCats;
          tr.classList.toggle('hidden-row', !show);
          if (show) visible++;
        }}

        countEl.textContent = `${{visible}} / ${{total}} 件`;
        emptyRow.classList.toggle('hidden-row', visible > 0);
      }};

      typeSelect.addEventListener('change', applyFilter);
      routeInput.addEventListener('input', applyFilter);
      baseSelect.addEventListener('change', applyFilter);
      viaInput.addEventListener('input', applyFilter);
      codeCheckboxes.forEach((cb) => cb.addEventListener('change', applyFilter));
      codeModeRadios.forEach((r) => r.addEventListener('change', applyFilter));

      resetBtn.addEventListener('click', () => {{
        typeSelect.value = '';
        routeInput.value = '';
        baseSelect.value = '';
        viaInput.value = '';
        codeCheckboxes.forEach((cb) => {{ cb.checked = false; }});
        codeModeRadios.forEach((r) => {{ r.checked = (r.value === 'and'); }});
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
                title = TITLE_MAP.get(path.stem, path.stem)
                out_name = f"{path.stem}.html"
                out_path = TABLES_OUT_DIR / out_name
                out_path.write_text(csv_to_html(path, title), encoding="utf-8")
                items.append({"title": title, "url": f"tables/{out_name}"})
            elif path.suffix.lower() == ".html":
                title = TITLE_MAP.get(path.stem, extract_html_title(path))
                out_path = TABLES_OUT_DIR / path.name
                shutil.copy2(path, out_path)
                items.append({"title": title, "url": f"tables/{path.name}"})

    data_js = "window.ARCHIVE_TABLES = " + json.dumps(items, ensure_ascii=False, indent=2) + ";\n"
    (SITE_DIR / "tables_data.js").write_text(data_js, encoding="utf-8")
    print(f"Built {len(items)} table(s) into {TABLES_OUT_DIR}")


if __name__ == "__main__":
    main()
