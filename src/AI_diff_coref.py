import json
import html
from pathlib import Path
from difflib import SequenceMatcher

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASE_DIR = PROJECT_ROOT / "data-1"
DOCS_ROOT = BASE_DIR / "data-docs"
OUTPUT_DIR = BASE_DIR / "coref_diff_output"
OUTPUT_DIR.mkdir(exist_ok=True)


# ===========================================
# Diff 颜色函数
# ===========================================
def color_diff(a: str, b: str) -> str:
    sm = SequenceMatcher(None, a, b)
    out = []

    for op, a1, a2, b1, b2 in sm.get_opcodes():
        if op == "equal":
            out.append(html.escape(a[a1:a2]))
        elif op == "delete":
            out.append(f"<span style='background:#ffcccc;'>{html.escape(a[a1:a2])}</span>")
        elif op == "insert":
            out.append(f"<span style='background:#ccffcc;'>{html.escape(b[b1:b2])}</span>")
        elif op == "replace":
            out.append(f"<span style='background:#ffcccc;'>{html.escape(a[a1:a2])}</span>")
            out.append(f"<span style='background:#ccffcc;'>{html.escape(b[b1:b2])}</span>")

    return "".join(out)


def process_folder(folder: Path) -> str:

    chunks_file = folder / "chunks.json"
    coref_file = folder / "coref_result.jsonl"

    if not chunks_file.exists() or not coref_file.exists():
        print(f"跳过 {folder.name} 因为缺少文件")
        return ""

    chunks_data = json.loads(chunks_file.read_text(encoding="utf-8"))
    chunks_map = {c["id"]: c["text"] for c in chunks_data}

    coref_map = {}
    with coref_file.open("r", encoding="utf-8") as f:
        for line in f:
            obj = json.loads(line)
            coref_map[obj["chunk_id"]] = obj.get("output", "")


    print(f"处理 {folder.name}")

    # 解析实体名，例如 Q123_John_456
    parts = folder.name.split("_")
    entity_name = parts[1] if len(parts) >= 2 else ""

    html_sections = []

    for cid in sorted(chunks_map.keys()):
        original = chunks_map[cid]
        output = coref_map.get(cid, "(no result)")

        # 左侧内容 原文逐行
        orig_html = "".join(f"<div>{html.escape(line)}</div>" for line in original.split(". "))

        # 右侧内容 给实体名上色
        reso_lines = output.split("\n")
        reso_html = ""
        for line in reso_lines:
            safe = html.escape(line)
            if entity_name:
                safe = safe.replace(
                    entity_name,
                    f"<span style='background:#ccffcc;'>{entity_name}</span>"
                )
            reso_html += f"<div>{safe}</div>"

        section_id = f"{folder.name}_chunk_{cid}"

        html_sections.append(
f"""
<div class="chunk-box">
    <div class="header" onclick="toggle('{section_id}')">
        {folder.name} Chunk {cid} ▼
    </div>

    <div id="{section_id}" class="content">

        <div class="row">

            <div class="col">
                <h3>Original</h3>
                <div class="codebox" contenteditable="true">
                    {orig_html}
                </div>
            </div>

            <div class="col">
                <h3>Resolved</h3>
                <div class="codebox">
                    {reso_html}
                </div>
            </div>

        </div>

    </div>
</div>
"""
        )

    return "\n".join(html_sections)




# ===========================================
# 为每个子文件夹生成单独的 HTML
# ===========================================
def make_single_html(folder: Path, sections: str):

    output_file = OUTPUT_DIR / f"coref_diff_{folder.name}.html"

    html_text = f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8"/>
<title>Coref Diff {folder.name}</title>

<style>
body {{ font-family: sans-serif; margin: 20px; }}

.chunk-box {{
  margin-bottom: 30px;
  border: 1px solid #ccc;
  border-radius: 6px;
  padding: 10px;
}}

.header {{
  background: #f0f0f0;
  padding: 6px;
  cursor: pointer;
  font-weight: bold;
}}

.content {{
  display: none;
  margin-top: 10px;
}}

.codebox {{
  white-space: pre-wrap;
  background: #fafafa;
  padding: 10px;
  border: 1px solid #ddd;
  border-radius: 4px;
}}

.row {{
    display: flex;
    flex-direction: row;
    gap: 20px;
}}

.col {{
    flex: 1;
}}

</style>

<script>
function toggle(id) {{
    var e = document.getElementById(id);
    e.style.display = (e.style.display === "none") ? "block" : "none";
}}
</script>

</head>
<body>

<h1>Coreference Diff Viewer: {folder.name}</h1>

{sections}

</body>
</html>
"""

    output_file.write_text(html_text, encoding="utf-8")
    print(f"生成 {output_file}")


# ===========================================
# 主函数
# ===========================================
def make_html():

    print(f"搜索目录 {DOCS_ROOT}")

    for folder in DOCS_ROOT.iterdir():
        if folder.is_dir():
            sections = process_folder(folder)
            if sections:
                make_single_html(folder, sections)


if __name__ == "__main__":
    make_html()
