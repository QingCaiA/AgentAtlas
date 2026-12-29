"""Double-click launcher. Only opens a private loopback session."""
import sys
sys.dont_write_bytecode=True
from pathlib import Path
from tkinter import messagebox
try:
    from agentatlas.store import Store,HOME
    from agentatlas.server import serve
    st=Store(create=True)
    serve(st,open=True,readonly=True)
except Exception as e:
    messagebox.showerror('AgentAtlas',str(e))
