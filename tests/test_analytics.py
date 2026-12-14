"""Analytics must be derived from attempts, including incomplete races."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from racer.analytics import draw, series
from racer.canvas import Canvas
from racer.session import Session
from racer.tracks import make_track


class AnalyticsTests(unittest.TestCase):
    def test_rolling_windows_respect_failed_races(self):
        # Isolate aggregation from physics; missing times stay missing.
        attempts = [{"time": t} for t in (None, 30, 20, None)]
        self.assertEqual(series(attempts, 0), [None, 30, 20, None])
        self.assertEqual(series(attempts, 4), [None, 30, 25, 25])
        self.assertEqual(series(attempts, 2)[-1], 50)
        attempts.extend([{"time": None}] * 10)
        self.assertIsNone(series(attempts, 4)[-1])
        self.assertEqual(series(attempts, 2)[-1], 0)

    def test_select_and_hover_on_real_history(self):
        track = make_track([{"type": "straight", "checkpoint": True}, {"type": "straight"}])
        with tempfile.TemporaryDirectory() as root:
            session = Session(track, Path(root))
            session.restart("Learning")
            canvas = Canvas()
            app = SimpleNamespace(session=session, c=canvas, chart=0, sps=0)
            draw(app)
            session.advance(2400)
            stats = session.ai.stats
            self.assertGreaterEqual(stats.completed, 2)
            self.assertEqual(series(stats.history, 3)[-1], stats.best)
            for chart in range(5):
                app.chart = chart
                canvas.begin()
                canvas.pointer((923, 362))
                draw(app)
                canvas.pointer((785 + 95 * chart, 260))
                self.assertEqual(canvas.choice(), f"chart:{chart}")
