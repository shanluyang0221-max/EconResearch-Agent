"""Local research ledger. All persistent writes are under --root."""

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def read(p):
    return json.loads(p.read_text("utf-8-sig"))


def rows(p):
    with Path(p).open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def dump(x):
    return json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False)


def save(p, t):
    p.parent.mkdir(parents=True, exist_ok=True)
    q = p.with_name(uuid.uuid4().hex + ".tmp")
    q.write_text(t, encoding="utf8")
    os.replace(q, p)


def mark(p):
    p = Path(p).resolve()
    if not p.is_file() or getattr(p.stat(), "st_file_attributes", 0) & 0x441000:
        raise ValueError("本地文件不可用或需云端取回 " + str(p))
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def record(d, kind, data):
    stamp = datetime.now().astimezone().isoformat(timespec="microseconds")
    obj = dict(time=stamp, kind=kind, data=data)
    path = (
        d
        / "events"
        / (
            datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            + "-"
            + uuid.uuid4().hex[:6]
            + ".json"
        )
    )
    save(path, dump(obj))
    return path


def state(d):
    events = [read(p) for p in sorted((d / "events").glob("*.json"))]
    notes = [x["data"] for x in events if x["kind"] == "note"]
    line = ["# " + d.name + " 研究恢复卡", ""]
    if notes:
        last = notes[-1]
        line += [
            "**当前任务**　" + last["stage"],
            "",
            "**下一步**　" + last["next"],
            "",
        ]
    links = {}
    for x in events:
        v = x["data"]
        line += ["## " + x["time"][:19] + " " + x["kind"], ""]
        if x["kind"] == "note":
            for k, n in [
                ("status", "性质"),
                ("claim", "内容"),
                ("why", "依据"),
                ("next", "下一步"),
            ]:
                line += ["- " + n + "　" + v[k]]
        else:
            line += [
                "~~~json",
                dump({k: a for k, a in v.items() if k != "sources"}),
                "~~~",
            ]
        for p, h in v.get("sources", {}).items():
            if p not in links:
                try:
                    links[p] = mark(p)
                except (OSError, ValueError):
                    links[p] = None
            line += [
                "- " + ("已核对" if links[p] == h else "**失效，须复核**") + "　" + p
            ]
        line += [""]
    if any("失效，须复核" in row for row in line):
        line.insert(2, "**警告：来源变动或不可读。引用前重新核对。**")
    if not events:
        raise ValueError("项目没有记录，请先用 note 创建档案")
    text = "\n".join(line)
    save(d / "恢复卡.md", text)
    return text


def data(p, cols):
    import pandas as pd

    ext = p.suffix.lower()
    if ext == ".dta":
        return pd.read_stata(p, columns=cols, convert_categoricals=False)
    if ext == ".xlsx":
        return pd.read_excel(
            p, usecols=cols, dtype=str, keep_default_na=False, na_values=[""]
        )
    if ext == ".csv":
        return pd.read_csv(
            p,
            usecols=cols,
            dtype=str,
            keep_default_na=False,
            na_values=[""],
            encoding="utf-8-sig",
        )
    raise ValueError("仅支持 CSV、DTA、XLSX 首表")


def audit(p, keys, year, fields, other=None):
    import pandas as pd

    df = data(p, list(dict.fromkeys(keys + [year] + fields))).replace(
        r"^\s*$", pd.NA, regex=True
    )
    valid = df.dropna(subset=keys)
    ky = valid[keys].drop_duplicates()
    y = pd.to_numeric(df[year], errors="coerce")
    y = y[y.between(1800, 2200) & (y % 1 == 0)]
    out = dict(
        rows=len(df),
        keys=keys,
        incomplete=len(df) - len(valid),
        duplicates=len(valid) - len(ky),
        years=sorted(set(map(int, y))),
        invalid_year=len(df) - len(y),
        missing={k: int(df[k].isna().sum()) for k in fields},
    )
    if other:
        b = data(other, keys).replace(r"^\s*$", pd.NA, regex=True)
        bv = b.dropna(subset=keys)
        bk = bv.drop_duplicates()
        counts = ky.merge(bk, how="outer", indicator=True, validate="one_to_one")[
            "_merge"
        ].value_counts()
        out.update(
            right_missing=len(b) - len(bv),
            right_duplicates=len(bv) - len(bk),
            unique_key_overlap={k: int(v) for k, v in counts.items()},
        )
    return out


def result(p, spec, outcome, term):
    import math

    found = [
        r
        for r in rows(p)
        if (r["spec"], r["outcome"], r["term"]) == (spec, outcome, term)
    ]
    if len(found) != 1:
        raise ValueError("规格必须精确匹配唯一一行")
    r = found[0]
    lo, b, hi, pv = [float(r[k]) for k in ["lower_pp", "beta_pp", "upper_pp", "p"]]
    if not all(map(math.isfinite, [lo, b, hi, pv])) or not (
        lo <= b <= hi and 0 <= pv <= 1
    ):
        raise ValueError("区间或p值异常")
    return {
        "row": r,
        "interval_contains_zero": lo <= 0 <= hi,
        "scope": "已有结果表审计，未重新估计。区间不能单独证明因果或零效应。",
    }


def search(folder, terms):
    path = folder / "主要数据地图.csv"
    return [
        r
        for r in rows(path)
        if any(t.casefold() in " ".join(r.values()).casefold() for t in terms)
    ]


def shortlist(p, terms):
    out = []
    for line in Path(p).read_text("utf-8-sig").splitlines():
        if not line.strip():
            continue
        x = json.loads(line)
        x = x.get("商品信息", x.get("item", x))
        title = x.get("商品标题") or x.get("标题") or x.get("title")
        if not title:
            raise ValueError("未知商品结构，请先映射 title,price,url")
        if any(t in title for t in terms):
            out.append(
                dict(
                    title=title,
                    price=x.get("当前售价", x.get("商品价格", x.get("price"))),
                    url=x.get("商品链接", x.get("url")),
                    status="仅标题命中，来源、许可、样例、键、覆盖、报价均待核实",
                )
            )
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument(
        "--root",
        type=Path,
        default=Path(os.environ.get("ERA_HOME", Path.home() / "Documents" / "ERA")),
    )
    a.add_argument("project")
    s = a.add_subparsers(dest="cmd", required=True)
    n = s.add_parser("note")
    for k in ["stage", "status", "claim", "why", "next"]:
        n.add_argument(k)
    n.add_argument("--source", nargs="+", type=Path, default=[])
    s.add_parser("resume")
    s.add_parser("list")
    q = s.add_parser("reuse")
    q.add_argument("term")
    q = s.add_parser("index")
    q.add_argument("files", nargs="+", type=Path)
    q = s.add_parser("find")
    q.add_argument("index", type=Path)
    q.add_argument("terms", nargs="+")
    q = s.add_parser("audit")
    q.add_argument("file", type=Path)
    q.add_argument("year")
    q.add_argument("--keys", nargs="+", required=True)
    q.add_argument("--fields", nargs="*", default=[])
    q.add_argument("--other", type=Path)
    q = s.add_parser("result")
    q.add_argument("file", type=Path)
    for k in ["spec", "outcome", "term"]:
        q.add_argument(k)
    q = s.add_parser("market")
    q.add_argument("keyword")
    q.add_argument("need")
    q = s.add_parser("compare")
    q.add_argument("file", type=Path)
    q.add_argument("terms", nargs="+")
    b = a.parse_args()
    if not re.fullmatch(r"[\w-]{1,70}", b.project):
        raise ValueError("项目名只允许中英文、数字、下划线和短横线")
    d = b.root.resolve() / b.project
    if d.resolve().parent != b.root.resolve():
        raise ValueError("项目路径不合法")
    c = b.cmd
    if c == "resume":
        print(state(d))
        return
    if c == "list":
        for folder in sorted(b.root.glob("*/events")):
            notes = [
                read(p)["data"]
                for p in sorted(folder.glob("*.json"))
                if read(p)["kind"] == "note"
            ]
            if notes:
                print(folder.parent.name, notes[-1]["stage"], notes[-1]["next"])
        return
    if c == "reuse":
        for p in sorted(b.root.glob("*/events/*.json")):
            event = read(p)
            if b.term.casefold() in dump(event["data"]).casefold():
                print(
                    p.parent.parent.name,
                    event["kind"],
                    p.name,
                    dump(event["data"])[:290],
                )
        return
    if c == "index":
        import io

        import pandas as pd

        datafile = d / "index" / "主要数据地图.csv"
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(
            [
                "代表文件ID",
                "数据主题",
                "表内年份",
                "匹配字段或建议维度",
                "实际字段示例",
                "路径",
            ]
        )
        for file in b.files:
            ext = file.suffix.lower()
            token = mark(file)
            if ext == ".csv":
                cols = pd.read_csv(file, nrows=0, encoding="utf-8-sig").columns
            elif ext == ".xlsx":
                cols = pd.read_excel(file, nrows=0).columns
            elif ext == ".dta":
                with pd.read_stata(
                    file, iterator=True, convert_categoricals=False
                ) as it:
                    cols = it.read(1).columns
            else:
                raise ValueError("未知格式")
            w.writerow(
                [
                    token[:12],
                    file.stem,
                    "待审计",
                    "待审计",
                    "、".join(map(str, cols)),
                    str(file.resolve()),
                ]
            )
        save(datafile, buf.getvalue())
        record(
            d,
            "index",
            dict(
                index=str(datafile),
                sources={str(f.resolve()): mark(f) for f in b.files},
            ),
        )
        print(datafile)
        state(d)
        return
    files = []
    if c in ("audit", "result", "compare"):
        mark(b.file)
    if c == "audit" and b.other:
        mark(b.other)
    if c == "find":
        mark(b.index / "主要数据地图.csv")
    if c == "note":
        o = {k: getattr(b, k) for k in ["stage", "status", "claim", "why", "next"]}
        files = b.source
    elif c == "find":
        hits = search(b.index, b.terms)
        o = dict(
            terms=b.terms,
            matched=len(hits),
            tables=[
                {
                    k: r[k]
                    for k in [
                        "代表文件ID",
                        "数据主题",
                        "表内年份",
                        "匹配字段或建议维度",
                    ]
                }
                for r in hits
            ],
            scope="索引快照。未命中不能证明原始数据缺失。",
        )
        files = [b.index / "主要数据地图.csv"]
    elif c == "audit":
        o = audit(b.file, b.keys, b.year, b.fields, b.other)
        files = [b.file] + ([b.other] if b.other else [])
    elif c == "result":
        o = result(b.file, b.spec, b.outcome, b.term)
        files = [b.file]
    elif c == "market":
        item = dict(
            task_name="研究数据候选-" + b.keyword,
            enabled=False,
            is_running=False,
            keyword=b.keyword,
            description=b.need,
            max_pages=1,
            personal_only=False,
            min_price="",
            max_price="",
            cron=None,
            ai_prompt_base_file="prompts/base_prompt.txt",
            ai_prompt_criteria_file="prompts/era_criteria.txt",
            account_state_file="",
            free_shipping=False,
            new_publish_option="",
            region="",
        )
        pack = d / "drafts" / uuid.uuid4().hex[:10]
        save(pack / "config.fragment.json", dump([item]))
        save(
            pack / "prompts/era_criteria.txt",
            "仅评估公开标题与描述。"
            + b.need
            + "。缺少合法来源、使用许可、脱敏样例、字段字典、时间和粒度时列为待核。排除泄露数据、账号和无权转售的数据。不联系卖家。",
        )
        o = dict(draft=str(pack), keyword=b.keyword, need=b.need, enabled=False)
    else:
        o = dict(candidates=shortlist(b.file, b.terms))
        files = [b.file]
    o["sources"] = {str(p.resolve()): mark(p) for p in files}
    record(d, c, o)
    state(d)
    print(dump(o))


if __name__ == "__main__":
    main()
