"""One common adoption year, entity and time FE; or explicitly specified OLS."""

from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t as student
from statsmodels.regression.linear_model import OLS


def prepare(path, m):
    opts = dict(keep_default_na=False, na_values=[""])
    ext = Path(path).suffix.lower()
    if ext == ".csv":
        df = pd.read_csv(path, dtype=str, encoding="utf-8-sig", **opts)
    elif ext == ".xlsx":
        df = pd.read_excel(path, dtype=str, **opts)
    elif ext == ".dta":
        df = pd.read_stata(path, convert_categoricals=False)
    else:
        raise ValueError("请使用 CSV、XLSX 首表或 DTA")
    unit, yr, y, g, cl = [m[k] for k in ("id", "year", "y", "x", "cluster")]
    controls = m["controls"]
    if not isinstance(controls, list) or len(
        set([unit, yr, y, g] + controls)
    ) != 4 + len(controls):
        raise ValueError("字段角色冲突")
    names = list(dict.fromkeys([unit, yr, y, g, cl] + controls))
    d = df[names].copy().replace(r"^\s*$", np.nan, regex=True)
    for k in [yr, y, g] + controls:
        d[k] = pd.to_numeric(d[k], errors="raise")
        if not np.isfinite(d[k].dropna().astype(float)).all():
            raise ValueError("存在非有限数 " + k)
    if d[[unit, yr, cl]].isna().any().any() or d.duplicated([unit, yr]).any():
        raise ValueError("主键缺失、重复或聚类键为空，停止")
    if (d[yr] % 1 != 0).any():
        raise ValueError("年份应为整数")
    audit = dict(rows=len(d), missing=d.isna().sum().astype(int).to_dict())
    a = d.dropna().reset_index(drop=True)
    n = len(a)
    if not n:
        raise ValueError("完整样本为空")
    groups = pd.factorize(a[cl])[0]
    G = len(set(groups))
    if G < 3:
        raise ValueError("不足3个聚类，停止自动推断")
    x = a[controls].to_numpy(dtype=float)
    v = a[g].to_numpy(dtype=float)
    target = a[y].to_numpy(dtype=float)
    aux = {}
    if m["method"] == "did":
        start = int(m["start"])
        if start != float(m["start"]):
            raise ValueError("政策年须为整数")
        if (
            d[g].isna().any()
            or set(d[g]) != {0, 1}
            or d.groupby(unit)[g].nunique().max() != 1
        ):
            raise ValueError("处理组须为时间不变的0/1资格，不能传入交互项或分期处理")
        if a.groupby(unit)[cl].nunique().max() != 1:
            raise ValueError("面板单位跨聚类组")
        years = sorted(map(int, a[yr].unique()))
        if not min(years) < start <= max(years) or start not in years:
            raise ValueError("政策窗口不完整")
        if a.groupby(unit).size().min() != len(years):
            raise ValueError("完整观测后面板不平衡，需另行确认取样或更换估计器")
        a0 = a[unit].nunique()
        if a0 > 800 or n * (a0 + len(years) + len(controls) + 2) > 7000000:
            raise ValueError("超出显式固定效应内存预算，转交吸收式估计器")
        if min(a.groupby(g)[cl].nunique()) < 2:
            raise ValueError("任一组聚类数不足2")
        td = a[yr].to_numpy()
        base = np.column_stack(
            [
                np.ones(n),
                x,
                pd.get_dummies(a[unit], drop_first=True, dtype=float),
                pd.get_dummies(a[yr], drop_first=True, dtype=float),
            ]
        )
        X = np.column_stack([v * (td >= start), base])
        aux["cells"] = {
            str((int(k[0]), bool(k[1]))): int(len(z))
            for k, z in a.groupby([g, a[yr] >= start])
        }
        pre = [t for t in years if t < start]
        if len(pre) > 1:
            others = [t for t in years if t != pre[-1]]
            Xe = np.column_stack([v * (td == t) for t in others] + [base])
            aux["reference"] = pre[-1]
            if np.linalg.matrix_rank(Xe) == Xe.shape[1] and n > Xe.shape[1]:
                ev = fit(target, Xe, groups)
                q = len(pre) - 1
                R = np.eye(Xe.shape[1])[:q]
                if q < G and np.linalg.matrix_rank(R @ ev.cov_params() @ R.T) == q:
                    aux["pre_joint_p"] = float(ev.f_test(R).pvalue)
                aux["event"] = {
                    str(t): float(ev.params[i]) for i, t in enumerate(others)
                }
    elif m["method"] == "ols":
        X = np.column_stack([v, np.ones(n), x])
    else:
        raise ValueError("未支持的模型。分期实施、IV、RDD、非平衡面板须转专项脚本")
    if n <= X.shape[1] or np.linalg.matrix_rank(X) != X.shape[1]:
        raise ValueError("自由度不足或完全共线，停止")
    if np.linalg.cond(X) > 1e12:
        raise ValueError("设计矩阵病态，先检查尺度和共线性")
    model = fit(target, X, groups)
    beta, se, p = [float(z[0]) for z in [model.params, model.bse, model.pvalues]]
    if se < 1e-12 or not np.isfinite([beta, se, p]).all():
        raise ValueError("标准误退化")
    delta = float(student.ppf(0.975, G - 1)) * se
    return dict(
        audit,
        used=n,
        dropped=len(d) - n,
        clusters=G,
        beta=beta,
        se=se,
        p=p,
        lower=beta - delta,
        upper=beta + delta,
        **aux,
    ), a


def fit(y, x, groups):
    return OLS(y, x).fit(
        cov_type="cluster",
        cov_kwds={"groups": groups, "use_correction": True, "df_correction": True},
        use_t=True,
    )


def explain(r, m):
    effect = (
        "处理组相对对照组的前后变化差"
        if m["method"] == "did"
        else "解释变量每增加一个单位时因变量的条件平均差异"
    )
    out = [
        f"{effect}估计为 {r['beta']:.5g} {m['unit']}，95% 区间 [{r['lower']:.5g}, {r['upper']:.5g}]，双侧 p = {r['p']:.4g}。",
        f"原始 {r['rows']} 行，完整样本 {r['used']} 行，剔除 {r['dropped']} 行。按 {m['cluster']} 聚类，共 {r['clusters']} 组。",
    ]
    if r["lower"] <= 0 <= r["upper"]:
        out.append(
            "区间含零。先将区间端点与有经济意义的最小效应比较，区分估计不精确与可以排除大效应。不能判定没有作用。"
        )
    else:
        out.append("区间未含零。统计方向不能替代经济量级和识别假设检查。")
    if r["clusters"] < 30:
        out.append("聚类数量偏少，常规聚类推断可能不稳。需考虑适合设计的小样本推断。")
    if r["dropped"]:
        out.append("存在完整样本筛选。按组和年份检查退出及披露选择，不能直接补零。")
    if m["method"] == "did":
        p = r.get("pre_joint_p")
        out.append(
            "政策前联合检验无法可靠计算。"
            if p is None
            else f"相对 {r['reference']} 年的政策前联合检验 p = {p:.4g}。"
            + (
                "存在预趋势警讯，暂缓因果解释。"
                if p < 0.05
                else "没有拒绝不代表已证明平行趋势。"
            )
        )
        out.append("核实政策实际执行日、处理组暴露、提前反应、同期冲击及溢出。")
    else:
        out.append("此规格没有自动加入固定效应。先检查混杂、反向因果和函数形式。")
    return out
