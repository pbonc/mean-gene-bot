import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from bot import weather_utils


class WeatherCacheTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        weather_utils._weather_cache.clear()

    async def test_fetches_run_concurrently_and_successes_are_cached(self):
        calls = []

        async def fake_fetch(location):
            calls.append(location)
            await asyncio.sleep(0.05)
            return f"{location}: ok"

        with patch.object(weather_utils, "load_weather_messages", return_value=["A", "B", "C"]), \
                patch.object(weather_utils, "fetch_weather", side_effect=fake_fetch):
            loop = asyncio.get_running_loop()
            start = loop.time()
            first = await weather_utils.get_random_weather_messages(3)
            elapsed = loop.time() - start
            await weather_utils.get_random_weather_messages(3)

        self.assertEqual(sorted(first), ["A: ok", "B: ok", "C: ok"])
        self.assertLess(elapsed, 0.13)
        self.assertEqual(len(calls), 3)

    async def test_errors_are_not_cached(self):
        fetch = AsyncMock(return_value="A : [weather error]")
        with patch.object(weather_utils, "fetch_weather", fetch):
            await weather_utils._cached_weather("A")
            await weather_utils._cached_weather("A")
        self.assertEqual(fetch.await_count, 2)


if __name__ == "__main__":
    unittest.main()
