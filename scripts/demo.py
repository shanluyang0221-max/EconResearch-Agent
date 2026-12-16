"""Synthetic end-to-end run. No real papers, data, or user approvals."""

import csv
import random
import sys
import uuid
from pathlib import Path

from era import dump, save
from flow import advance


def demo(folder, engine):
    d = folder.resolve()
    d.mkdir(parents=True, exist_ok=False)
    f = d / "panel.csv"
    p = d / "模拟材料.txt"
    save(
        p,
        "课堂模拟材料，无真实文献。某政策可能释放现金流，企业可能调整设备购置计划，也可能选择偿债。",
    )
    rng = random.Random(42)
    with f.open("w", newline="", encoding="utf8") as file:
        w = csv.writer(file)
        w.writerow(["firm", "year", "exposed", "invest"])
        for i in range(60):
            base = rng.uniform(3, 7)
            for year in range(2016, 2022):
                w.writerow(
                    [
                        i,
                        year,
                        i % 2,
                        round(
                            base
                            + 0.1 * (year - 2016)
                            + 0.12 * (i % 2) * (year >= 2019)
                            + rng.gauss(0, 1),
                            6,
                        ),
                    ]
                )
    yes = {"actor": "demo", "confirmed": True, "reply": "模拟确认，仅用于验收。"}
    actions = {
        "start": dict(
            idea="政策释放现金流后，企业会多买设备吗？", mode="idea", demo=True
        ),
        "review": dict(
            question="假设政策在2019年统一实施，受影响企业的设备投资强度是否相对提高？",
            gap="模拟缺口：区分现金流释放与实际投资。",
            alternative="偿债也会占用释放的资金。",
            stop="若没有政策前观测或无法划分处理组则停止。",
            mechanism="流动性约束缓解，设备投资可能提前。",
            search="仅模拟文本，未开展文献检索",
            identification="检查政策前差异与同期冲击。",
            papers=[
                dict(
                    citation="虚构教学材料",
                    level="正文节选",
                    finding="投资与偿债是两种可能用途。",
                    source="合成",
                    page=1,
                    file=str(p),
                    anchor="企业可能调整设备购置计划",
                )
            ],
        ),
        "direction": yes,
        "plan": dict(
            source="固定随机种子 42 生成模拟面板",
            fields="firm/year/exposed/invest",
            key="firm year",
            years="2016—2021",
            unit="企业年度",
            rights="模拟自建",
            fallback="生成失败则停止",
        ),
        "authorize": yes,
        "attach": dict(
            file=str(f),
            authorized=True,
            provenance="60家虚构企业，真实设定效应 +0.12，噪声标准差1。",
            license="合成样本",
        ),
        "model": dict(
            method="did",
            id="firm",
            year="year",
            y="invest",
            x="exposed",
            cluster="firm",
            controls=[],
            start=2019,
            common_start=True,
            unit="个百分点",
            engine=engine,
            rationale="共同政策时点，企业及年份固定效应",
            exclusion="完整样本，不自动补零",
            threats="处理组同期冲击",
        ),
        "approve": yes,
        "run": {},
    }
    for cmd, x in actions.items():
        save(d / (cmd + ".json"), dump(x))
        z = advance(d, cmd, x)
    r = z["result"]
    last = dict(
        meaning="估计量指向两组政策前后变化的差值，不能解释为每家企业都发生同样变化。",
        precision="模拟设定值已知，单次估计有抽样波动。",
        diagnostics="检查政策前动态与样本覆盖后再讨论设计。",
        limitations="模拟数据无法验证真实政策机制。",
        next="按预设设计重复模拟并检查区间覆盖率。",
    )
    save(d / "interpret.json", dump(last))
    advance(d, "interpret", last)
    return r


if __name__ == "__main__":
    result = demo(
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else Path("ERA_demo_" + uuid.uuid4().hex[:6]),
        sys.argv[2] if len(sys.argv) > 2 else "python",
    )
    print(dump(result))
