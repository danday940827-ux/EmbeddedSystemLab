import tkinter as tk
import unittest
from live_plot import App

class GuiTests(unittest.TestCase):
    def test_count_dedup_and_motion_isolation(self):
        root = tk.Tk()
        root.withdraw()
        app = App(root)
        try:
            app.events.put(('swing', (1, 1000)))
            app.events.put(('swing', (1, 1000)))
            app.events.put(('motion', (99, 1010)))
            app.events.put(('sample', (1, 1020, 100, 200, 1000)))
            app.tick()
            self.assertEqual(app.motion_count, 1)
            self.assertIn('SWING', app.motion_text.get())
            self.assertEqual(app.samples.count, 1)
            app.clear()
            self.assertEqual(app.motion_count, 1)
        finally:
            app.close()
