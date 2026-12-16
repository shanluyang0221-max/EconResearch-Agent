"""Use only the local deepecon server. Data exported under generic numeric names."""

import asyncio
import os
import uuid

os.environ["NO_PROXY"] = os.environ.get("NO_PROXY", "") + ",localhost,127.0.0.1"
from pathlib import Path


async def call(code, wd):
    from mcp import ClientSession
    from mcp.client.streamable_http import streamablehttp_client

    async with streamablehttp_client("http://127.0.0.1:4000/mcp-streamable") as (
        r,
        w,
        _,
    ):
        async with ClientSession(r, w) as client:
            await client.initialize()
            names = [x.name for x in (await client.list_tools()).tools]
            if "stata_run_selection" not in names:
                raise ValueError("MCP 未提供 stata_run_selection")
            res = await client.call_tool(
                "stata_run_selection",
                dict(
                    selection=code,
                    working_dir=str(wd),
                    timeout=90,
                    session_id="era_" + uuid.uuid4().hex[:10],
                ),
            )
            msg = "\n".join(getattr(x, "text", "") for x in res.content)
            if res.isError:
                raise RuntimeError(msg[:400])
            return msg


if __name__ == "__main__":
    print(asyncio.run(call("display 19+23", Path.cwd()))[:400])


def check(a, m, folder, r):
    import math

    import pandas as pd

    dt = pd.DataFrame()
    for k in ["id", "cluster"]:
        dt[k] = pd.factorize(a[m[k]])[0] + 1
    dt["yr"] = a[m["year"]].astype(int)
    dt["outcome"] = a[m["y"]].astype(float)
    dt["exposure"] = a[m["x"]].astype(float)
    if m["method"] == "did":
        dt["exposure"] *= dt.yr.ge(int(m["start"]))
    controls = []
    for i, k in enumerate(m["controls"]):
        dt["c" + str(i)] = a[k].astype(float)
        controls.append("c" + str(i))
    dt.to_stata(folder / "input.dta", write_index=False, version=118)
    fe = "i.id i.yr" if m["method"] == "did" else ""
    code = f"""use "input.dta", clear
quietly regress outcome exposure {" ".join(controls)} {fe}, vce(cluster cluster)
matrix z = (_b[exposure],_se[exposure],e(N))
clear
svmat double z
format z* %24.16g
export delimited using "check.csv", datafmt replace"""
    (folder / "check.do").write_text(code, encoding="utf8")
    msg = asyncio.run(call(code, folder.resolve()))
    (folder / "stata.log").write_text(msg, encoding="utf8")
    if not (folder / "check.csv").is_file():
        raise RuntimeError("Stata 未输出核验表，请检查 stata.log")
    b, se, n = pd.read_csv(folder / "check.csv").iloc[0]
    if int(n) != r["used"] or not all(
        math.isclose(z, r[k], abs_tol=1e-8, rel_tol=1e-7)
        for z, k in [(b, "beta"), (se, "se")]
    ):
        raise ValueError("Stata 和 Python 结果不一致，暂停解读")
    return dict(beta=float(b), se=float(se), n=int(n))
