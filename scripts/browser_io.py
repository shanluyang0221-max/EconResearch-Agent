"""Playwright download verifier. For pages with export buttons. Never exports cookies."""

import uuid
from pathlib import Path
from urllib.parse import urlsplit

from era import dump, mark, save


def receive(page, selector, folder):
    root = Path(folder) / uuid.uuid4().hex[:10]
    root.mkdir(parents=True)
    url = urlsplit(page.url)
    with page.expect_download(timeout=30000) as info:
        page.locator(selector).click(timeout=12000)
    dl = info.value
    ext = Path(dl.suggested_filename).suffix.lower()
    if ext not in [".pdf", ".xlsx", ".csv", ".dta", ".zip"]:
        raise ValueError("文件类型不在清单内")
    target = root / ("source" + ext)
    dl.save_as(target)
    with target.open("rb") as f:
        head = f.read(512)
    if not head or b"<html" in head.lower() or b"<!doctype html" in head.lower():
        raise ValueError("下载内容为空或为网页，请检查登录状态")
    if ext == ".pdf" and b"%PDF" not in head:
        raise ValueError("非PDF")
    if ext in [".xlsx", ".zip"] and not head.startswith(b"PK"):
        raise ValueError("容器不符")
    log = dict(
        site=url.hostname,
        sha256=mark(target),
        bytes=target.stat().st_size,
        file=str(target.resolve()),
        check="已收件，仍需核对数据内容和许可",
    )
    save(root / "receipt.json", dump(log))
    return log


def local_test():
    import tempfile

    from playwright.sync_api import sync_playwright

    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        b = pw.chromium.launch(channel="chrome", headless=True)
        p = b.new_page()
        p.set_content(
            '<a download="panel.csv" href="data:text/csv,id%2Cyear%0A1%2C2023">导出</a>'
        )
        x = receive(p, "a", tmp)
        assert Path(x["file"]).read_text() == "id,year\n1,2023"
        b.close()
        print("模拟导出通过")


if __name__ == "__main__":
    local_test()
