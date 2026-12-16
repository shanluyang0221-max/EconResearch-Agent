"""Compare two definitions on the same panel. Descriptive only."""

import argparse
from pathlib import Path

import pandas as pd
from era import data, dump, mark


def compare(file, old, new, groups):
    fingerprint = mark(file)
    d = data(file, list(dict.fromkeys([old, new] + groups)))
    for k in [old, new]:
        d[k] = pd.to_numeric(d[k], errors="raise")

    def stats(z):
        a, b = z[old], z[new]
        return dict(
            n=len(z),
            missing=int(a.isna().sum()),
            missing_to_zero=int((a.isna() & b.eq(0)).sum()),
            negative_to_zero=int((a.lt(0) & b.eq(0)).sum()),
            nonmissing_changed=int((a.notna() & b.notna() & a.ne(b)).sum()),
            lost=int((a.notna() & b.isna()).sum()),
        )

    return dict(
        old=old,
        new=new,
        sha256=fingerprint,
        groups=groups,
        total=stats(d),
        breakdown=[
            dict(group=str(k), **stats(z)) for k, z in d.groupby(groups, dropna=False)
        ],
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("file", type=Path)
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("groups", nargs="+")
    print(dump(compare(**vars(p.parse_args()))))
