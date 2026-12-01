"""Test-only: let the game's tests import live_plot.Receiver on a Python built without tkinter.

live_plot imports the team GUI (tkinter, matplotlib's Tk backend) at module level; the game uses only
its Receiver thread. Where tkinter exists this does nothing.
"""
import importlib.util
import sys
import types

if importlib.util.find_spec('tkinter') is None:
    for name in ('tkinter', 'tkinter.ttk', 'matplotlib.backends.backend_tkagg'):
        sys.modules.setdefault(name, types.ModuleType(name))
    sys.modules['tkinter'].ttk = sys.modules['tkinter.ttk']
    sys.modules['matplotlib.backends.backend_tkagg'].FigureCanvasTkAgg = None
