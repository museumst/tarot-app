import unittest

from fastapi.testclient import TestClient

import app


class HtmlCacheHeaderTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app.app)

    def test_html_pages_must_be_revalidated(self):
        for path in ("/", "/saved-readings", "/legal.html", "/cards"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertTrue(response.headers["content-type"].startswith("text/html"), path)
            self.assertEqual(response.headers.get("cache-control"), "no-cache", path)

    def test_static_html_file_can_still_answer_not_modified(self):
        first = self.client.get("/")
        etag = first.headers.get("etag")
        self.assertTrue(etag)
        again = self.client.get("/", headers={"If-None-Match": etag})
        self.assertEqual(again.status_code, 304)
        self.assertEqual(again.content, b"")                                       # 본문 없이 확인만 끝난다
        since = self.client.get("/", headers={"If-Modified-Since": first.headers["last-modified"]})
        self.assertEqual(since.status_code, 304)
        self.assertEqual(self.client.get("/", headers={"If-None-Match": '"changed"'}).status_code, 200)
        for path in ("/saved-readings", "/legal.html"):
            tag = self.client.get(path).headers["etag"]
            self.assertEqual(self.client.get(path, headers={"If-None-Match": tag}).status_code, 304, path)

    def test_other_responses_keep_their_own_caching(self):
        card = self.client.get("/api/cards").json()[0]
        image = self.client.get(f"/images/{card['image_file']}")
        self.assertEqual(image.status_code, 200)
        self.assertEqual(image.headers["cache-control"], "public, max-age=604800")   # 이미지는 그대로 길게 캐시
        script = self.client.get("/static/share.js")
        self.assertNotEqual(script.headers.get("cache-control"), "no-cache")        # JS 는 ?v= 버전으로 관리
        self.assertNotEqual(self.client.get("/api/cards").headers.get("cache-control"), "no-cache")

    def test_existing_cache_control_on_html_is_not_overwritten(self):
        from fastapi.responses import HTMLResponse

        @app.app.get("/__cache_probe")
        async def probe():
            return HTMLResponse("<p>x</p>", headers={"Cache-Control": "public, max-age=60"})

        try:
            self.assertEqual(self.client.get("/__cache_probe").headers["cache-control"], "public, max-age=60")
        finally:
            app.app.router.routes[:] = [r for r in app.app.router.routes if getattr(r, "path", "") != "/__cache_probe"]


if __name__ == "__main__":
    unittest.main()
