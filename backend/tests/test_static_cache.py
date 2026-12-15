# -*- coding: utf-8 -*-
"""새 버전을 넣었는데 브라우저가 캐시된 옛 화면을 띄우지 않는가."""
from fastapi.testclient import TestClient


def test_screen_files_are_revalidated(tmp_path):
    from app.main import FreshStaticFiles
    (tmp_path / "index.html").write_text("v1", encoding="utf-8")
    c = TestClient(FreshStaticFiles(directory=str(tmp_path), html=True), base_url="http://127.0.0.1:8000")
    r = c.get("/")
    assert r.headers["cache-control"] == "no-cache"
    same = c.get("/", headers={"If-None-Match": r.headers["etag"]})
    assert same.status_code == 304 and same.headers["cache-control"] == "no-cache"
