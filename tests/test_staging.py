import unittest
from unittest import mock

import app


class StagingTest(unittest.IsolatedAsyncioTestCase):
    async def test_production_robots_allows_crawling_and_lists_the_sitemap(self):
        with mock.patch.object(app, "IS_STAGING", False):
            text = await app.robots()
        self.assertIn("Allow: /", text)
        self.assertIn("Sitemap:", text)

    async def test_staging_robots_blocks_everything(self):
        with mock.patch.object(app, "IS_STAGING", True):
            text = await app.robots()
        self.assertEqual(text, "User-agent: *\nDisallow: /\n")


if __name__ == "__main__":
    unittest.main()
