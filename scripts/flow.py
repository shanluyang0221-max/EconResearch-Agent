"""ERA 0.2.1. The host proposes evidence. This module checks dependencies and runs estimators."""

import os
import platform
import re
import sys
import uuid
from pathlib import Path

from era import dump, mark, read, record, save, state
from sources import scout, verify

ORDER = [
    "start",
    "review",
    "direction",
    "plan",
    "authorize",
    "attach",
    "model",
    "approve",
    "run",
    "interpret",
]


def require(x, names):
    for k in names.split():
        if not isinstance(x.get(k), str) or not x[k].strip():
            raise ValueError("缺字段 " + k)


def report(s):
    a = s["start"]
    m = s["model"]
    r = s["run"]
    v = s["review"]
    t = [
        "# " + a["idea"],
        "模拟演示，不能作为研究结论。" if a.get("demo") else "研究工作底稿 · 仅供复核",
        "## 文献与可行性",
        v["question"],
        v["gap"],
        v["alternative"],
        v["stop"],
    ]
    for p in v["papers"]:
        t.append(
            "- "
            + p["citation"]
            + "（"
            + p["level"]
            + "，"
            + str(p.get("page", "无页码"))
            + "） "
            + p["finding"]
        )
    t += [
        "## 数据和模型",
        s["plan"]["source"],
        s["attach"]["provenance"],
        dump(m),
        "## 回归结果",
        *r["explanation"],
    ]
    if r.get("stata"):
        t += ["Stata MCP 交叉核验（首项系数、标准误）", dump(r["stata"])]
    if "interpret" in s:
        t += ["## 研究者复核", *s["interpret"].values()]
    return "\n\n".join(map(str, t))


def advance(d, cmd, payload=None):
    f = d / "flow.json"
    s = read(f) if f.exists() else {}

    def step():
        return next((k for k in ORDER if k not in s), "done")

    invalid = []
    for k, z in s.items():
        for path, digest in z.get("_files", {}).items():
            try:
                if mark(path) != digest:
                    invalid.append(k)
            except (OSError, ValueError):
                invalid.append(k)
    if cmd == "status":
        return dict(
            next=step(),
            changed=invalid,
            history=list(s),
            pending=s.get(
                {"direction": "review", "authorize": "plan", "approve": "model"}.get(
                    step(), ""
                ),
                {},
            ),
        )
    if cmd == "rewind":
        at = payload["stage"]
        if at not in s:
            raise ValueError("阶段不存在")
        require(payload, "reason")
        s = {k: s[k] for k in ORDER[: ORDER.index(at)]}
        save(f, dump(s))
        record(
            d,
            "note",
            dict(
                stage="重开 " + at,
                status="重开",
                claim=payload["reason"],
                why="后续设定均失效，保留历史",
                next=step(),
            ),
        )
        state(d)
        return dict(next=step())
    if invalid:
        raise ValueError("文件变化，回到首个受影响阶段 " + invalid[0])
    if cmd != step():
        raise ValueError("当前仅可执行 " + step())
    x = {} if cmd == "run" else dict(payload or {})
    x.pop("_files", None)
    linked = []
    if cmd == "start":
        require(x, "idea")
        if d.name.lower() == "demo" and x.get("demo") is not True:
            raise ValueError("Demo 仅供演示")
        if x.get("mode") not in ["idea", "policy", "data"]:
            raise ValueError("入口应为 idea/policy/data")
    if cmd == "review":
        require(x, "question gap alternative stop mechanism search identification")
        if not x.get("papers"):
            raise ValueError("没有证据，不允许给出研究缺口结论")
        for p in x["papers"]:
            require(p, "citation level finding source")
            loc = verify(p)
            if loc:
                linked.append(loc)
        if not linked:
            raise ValueError("只有摘要或题录，需补正文证据")
    if cmd in ("direction", "authorize", "approve"):
        require(x, "reply")
        if x.get("confirmed") is not True:
            raise ValueError("需研究者明确确认")
        if s["start"].get("demo") is not True and x.get("actor") != "user":
            raise ValueError("非演示必须记录真实用户答复")
    if cmd == "plan":
        require(x, "source fields key years unit rights fallback")
    if cmd == "attach":
        require(x, "file provenance license")
        loc = Path(x["file"]).resolve()
        linked = [loc]
        x["file"] = str(loc)
        if x.get("authorized") is not True:
            raise ValueError("仅可使用已获授权的数据")
    if cmd == "model":
        require(x, "method id year y x cluster unit rationale exclusion threats")
        if x["method"] not in ["ols", "did"] or not isinstance(x.get("controls"), list):
            raise ValueError("检查方法与控制变量")
        if x["method"] == "did" and (
            "start" not in x or x.get("common_start") is not True
        ):
            raise ValueError("只接受统一实施年")
        if x.get("engine") not in ["python", "both"]:
            raise ValueError("engine=python 或 both")
    if cmd == "run":
        import numpy
        import pandas as pd
        import scipy
        import statsmodels
        from estimate import explain, prepare

        m = s["model"]
        path = s["attach"]["file"]
        folder = d / "runs" / uuid.uuid4().hex[:12]
        folder.mkdir(parents=True)
        save(folder / "spec.json", dump(m))
        try:
            r, a = prepare(path, m)
            if mark(path) != s["attach"]["_files"][path]:
                raise ValueError("估计中输入已改变")
            a.to_csv(folder / "sample.csv", index=False, encoding="utf-8-sig")
            x = {
                "output": str(folder),
                "result": r,
                "explanation": explain(r, m),
                "versions": [
                    platform.python_version(),
                    pd.__version__,
                    statsmodels.__version__,
                    numpy.__version__,
                    scipy.__version__,
                ],
            }
            if m["engine"] == "both":
                from stata_bridge import check

                x["stata"] = check(a, m, folder, r)
            save(folder / "estimate.json", dump(x))
            linked = [
                folder / "estimate.json",
                folder / "sample.csv",
                folder / "spec.json",
            ]
        except Exception as e:
            save(folder / "failure.txt", str(e))
            raise
    if cmd == "interpret":
        require(x, "meaning precision diagnostics limitations next")
    x["_files"] = {str(z): mark(z) for z in linked}
    s[cmd] = x
    save(f, dump(s))
    record(d, "flow-" + cmd, dict(detail=x, sources=x["_files"]))
    record(
        d,
        "note",
        dict(
            stage=s["start"]["idea"] + " · " + cmd,
            status="模拟" if s["start"].get("demo") else "执行记录",
            claim=x.get("reply", x.get("meaning", x.get("question", cmd))),
            why="详见 flow.json 与历史事件",
            next=x.get("next", step()),
        ),
    )
    state(d)
    if "run" in s:
        save(Path(s["run"]["output"]) / "报告.md", report(s))
    return dict(next=step(), result=x if cmd == "run" else "已归档")


def main():
    root = Path(os.environ.get("ERA_HOME", Path.home() / "Documents/ERA")).resolve()
    project, cmd, *a = sys.argv[1:]
    if not re.fullmatch(r"[\w-]{1,70}", project):
        raise ValueError("项目号不合法")
    d = root / project
    if d.resolve().parent != root:
        raise ValueError("项目路径异常")
    if cmd == "scout":
        folder, index, *terms = a
        x = scout(folder, terms, None if index == "-" else index)
        save(d / "线索.json", dump(x))
        record(
            d,
            "scout",
            dict(papers=len(x["papers"]), tables=len(x["tables"]), terms=terms),
        )
        print(
            dump(
                dict(
                    papers=len(x["papers"]),
                    tables=len(x["tables"]),
                    path=str(d / "线索.json"),
                )
            )
        )
        return
    try:
        print(dump(advance(d, cmd, read(Path(a[0])) if a else {})))
    except Exception as e:
        record(d, "failed", dict(stage=cmd, error=str(e)))
        print("已停止：" + str(e), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
