"""Search local materials, record page matches and produce a source plan."""

import re
from pathlib import Path

from era import mark, rows


def scout(folder, terms, index=None):
    from pypdf import PdfReader

    if not terms or not all(str(x).strip() for x in terms):
        raise ValueError("需要非空关键词")
    out = {
        "queries": terms,
        "papers": [],
        "tables": [],
        "scope": "仅供线索筛选，全文提取不等于阅读，未命中不代表没有研究。",
    }
    for p in sorted(Path(folder).glob("*.pdf")):
        try:
            if getattr(p.stat(), "st_file_attributes", 0) & 0x441000:
                continue
            with p.open("rb") as stream:
                doc = PdfReader(stream).pages
                matches = []
                for i, page in enumerate(doc):
                    txt = re.sub(r"\s+", "", (page.extract_text() or ""))
                    hits = [t for t in terms if t.lower() in txt.lower()]
                    if hits:
                        matches.append(dict(page=i + 1, terms=hits))
                if matches or any(t in p.name for t in terms):
                    out["papers"].append(
                        dict(path=str(p.resolve()), matches=matches, sha256=mark(p))
                    )
        except Exception as ex:
            out.setdefault("unreadable", []).append([p.name, str(ex)])
    if index:
        for row in rows(Path(index) / "主要数据地图.csv"):
            hay = " ".join(str(x) for x in row.values())
            hits = [t for t in terms if t in hay]
            if hits:
                out["tables"].append(
                    dict(
                        name=row["数据主题"],
                        id=row["代表文件ID"],
                        years=row["表内年份"],
                        keys=row["匹配字段或建议维度"],
                        terms=hits,
                    )
                )
    pairs = []
    for table in out["tables"]:
        for doc in out["papers"]:
            overlap = sorted(
                set(table["terms"]) & {w for m in doc["matches"] for w in m["terms"]}
            )
            if overlap:
                pairs.append(
                    dict(
                        table=table["id"],
                        paper=Path(doc["path"]).name,
                        shared_terms=overlap,
                    )
                )
    out["links"] = sorted(pairs, key=lambda r: -len(r["shared_terms"]))
    return out


def verify(p):
    from era import mark

    if p["level"] not in ["全文", "正文节选", "摘要", "题录"]:
        raise ValueError("阅读层级不正确")
    if p["level"] in ["全文", "正文节选"]:
        f = Path(p["file"])
        if not p.get("anchor", "").strip():
            raise ValueError("缺正文定位短语")
        mark(f)
        i = int(p["page"])
        if i < 1:
            raise ValueError("页码从1开始")
        if f.suffix.lower() == ".pdf":
            from pypdf import PdfReader

            txt = PdfReader(f).pages[i - 1].extract_text() or ""
        elif f.suffix.lower() in (".md", ".txt") and i == 1:
            txt = f.read_text("utf-8-sig")
        else:
            raise ValueError("正文须 PDF 或单页本地文本")
        if re.sub(r"\s+", "", p["anchor"]) not in re.sub(r"\s+", "", txt):
            raise ValueError("证据短语与标记页不匹配")
        return f.resolve()
    return None
