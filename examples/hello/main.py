import tkinter as tk

import shipmyapp

version = "1.0.0"

shipmyapp.crash_popup("Hello")
if not shipmyapp.only_one("Hello"):
    raise SystemExit

root = tk.Tk()
root.title("Hello")
tk.Label(root, text=f"hello! this is version {version}", padx=40, pady=30).pack()
root.after(500, lambda: shipmyapp.update(version, "HanaHamamato/hello"))
root.mainloop()
