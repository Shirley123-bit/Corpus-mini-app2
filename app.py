import io
import re

import pandas as pd
import streamlit as st


def load_lines(uploaded_file, encoding: str = "utf-8") -> list[str]:
    """Read a text file and return a list of lines (right-stripped)."""
    if uploaded_file is None:
        return []
    raw = uploaded_file.read()
    for enc in (encoding, "utf-8-sig", "gb18030", "gbk", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", errors="ignore")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return [line.rstrip() for line in text.split("\n")]


def highlight(text: str, pattern: re.Pattern, color: str = "#ffe066") -> str:
    """Highlight all matches of ``pattern`` inside ``text`` as safe HTML."""
    if not text or not pattern:
        return text

    def esc(s: str) -> str:
        return (
            s.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )

    parts = []
    last = 0
    for m in pattern.finditer(text):
        start, end = m.span()
        parts.append(esc(text[last:start]))
        parts.append(
            f'<mark style="background-color:{color};border-radius:3px;padding:0 2px;">'
            f"{esc(text[start:end])}</mark>"
        )
        last = end
    parts.append(esc(text[last:]))
    return "".join(parts)


def try_compile(pattern: str, flags: int = 0):
    """Try to compile ``pattern``; return (compiled or None, error or None)."""
    if not pattern:
        return None, None
    try:
        return re.compile(pattern, flags), None
    except re.error as exc:
        return None, f"正则表达式无效: {exc}"


def to_excel_bytes(df: pd.DataFrame) -> bytes:
    """Convert a DataFrame to an xlsx file in memory."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="search_results")
    return buf.getvalue()


# --------------------------- Streamlit UI --------------------------- #

st.set_page_config(page_title="双语法律语料库检索", layout="wide")
st.title("📘 双语法律语料库检索")
st.caption("上传按行对齐的中/英文法典 (.txt)，输入关键词或正则进行检索，并可导出为 Excel。")

with st.sidebar:
    st.header("① 上传语料文件")
    zh_file = st.file_uploader("中文法典 (.txt)", type=["txt"])
    en_file = st.file_uploader("English corpus (.txt)", type=["txt"])

    st.divider()
    st.subheader("② 检索选项")
    use_regex = st.checkbox("启用正则表达式", value=True)
    case_sensitive = st.checkbox("区分大小写 (英文)", value=False)
    match_zh = st.checkbox("在中文中搜索", value=True)
    match_en = st.checkbox("在英文中搜索", value=True)

zh_lines = load_lines(zh_file)
en_lines = load_lines(en_file)

if zh_file and en_file:
    if len(zh_lines) != len(en_lines):
        st.error(
            f"两个文件的行数不一致：中文 {len(zh_lines)} 行，英文 {len(en_lines)} 行。"
            "请确保它们按行对齐。"
        )
        n_rows = min(len(zh_lines), len(en_lines))
    else:
        n_rows = len(zh_lines)

    st.success(f"已加载 {n_rows} 行对齐语料。")
else:
    st.info("请先在左侧上传中文与英文两个 .txt 文件。")
    n_rows = 0

st.subheader("🔎 关键词 / 正则搜索")
query = st.text_input(
    "输入关键词或正则 (例如: 但是、provided that、除.*外)",
    value="",
)

flags = 0
if not case_sensitive:
    flags |= re.IGNORECASE

compiled, err = (None, None)
if query:
    if use_regex:
        compiled, err = try_compile(query, flags)
    else:
        compiled, err = try_compile(re.escape(query), flags)

if err:
    st.error(err)

results: list[dict] = []
if compiled and n_rows and not err:
    for i in range(n_rows):
        zh = zh_lines[i] if i < len(zh_lines) else ""
        en = en_lines[i] if i < len(en_lines) else ""
        hit_zh = match_zh and bool(compiled.search(zh))
        hit_en = match_en and bool(compiled.search(en))
        if hit_zh or hit_en:
            results.append(
                {
                    "行号": i + 1,
                    "中文": zh,
                    "英文": en,
                    "中文高亮": highlight(zh, compiled, "#ffe066"),
                    "英文高亮": highlight(en, compiled, "#a2e8ff"),
                }
            )

st.subheader(f"📊 搜索结果（共 {len(results)} 条）")

if results:
    df = pd.DataFrame(results)

    # Plain table for export / copy-paste (HTML-free columns)
    display_df = df[["行号", "中文", "英文"]].copy()

    # Highlighted HTML view
    html_df = pd.DataFrame(
        {
            "行号": df["行号"].astype(str),
            "中文 (高亮)": df["中文高亮"],
            "英文 (Highlighted)": df["英文高亮"],
        }
    )
    st.write(html_df.to_html(escape=False, index=False), unsafe_allow_html=True)

    st.markdown("---")
    st.download_button(
        label="📥 导出为 Excel",
        data=to_excel_bytes(display_df),
        file_name="bilingual_search_results.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

    with st.expander("查看 / 复制原始表格 (无高亮)"):
        st.dataframe(display_df, use_container_width=True, height=min(600, 40 + 35 * len(display_df)))
else:
    if query and not err and n_rows:
        st.info("没有匹配到任何结果，试试别的关键词或调整检索选项。")
