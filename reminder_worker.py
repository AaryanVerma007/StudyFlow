"""Independent Windows desktop alerts for StudyFlow. No browser or Flask required."""
import io
import logging
from logging.handlers import RotatingFileHandler
import math
import os
from pathlib import Path
from array import array
import wave

from dotenv import dotenv_values
from pymongo import MongoClient
from studyflow.desktop import poll

ROOT = Path(__file__).resolve().parent


def tone():
    """A short, softly faded sine tone. Use the current system audio settings."""
    output = io.BytesIO()
    rate = 22050
    samples = array("h", (int(5200 * math.sin(2*math.pi*790*i/rate)
                            * min(1, i/330) * math.exp(-10*i/rate)) for i in range(rate//3)))
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(samples.tobytes())
    return output.getvalue()


class DesktopAlerts:
    def __init__(self):
        import tkinter as tk
        self.tk = tk
        self.root = tk.Tk()
        self.root.withdraw()
        self.alerts = []
        self.sound = tone()

    def show(self, entries, theme):
        import ctypes
        from ctypes.wintypes import RECT
        import winsound
        tk = self.tk
        dark = theme == "dark"
        bg, fg, muted, accent = (("#22243b","#f5f3ff","#c1c5dc","#b9a5ff") if dark
                                 else ("#ffffff","#25243e","#585d74","#6044d3"))
        box = tk.Toplevel(self.root)
        box.withdraw()
        box.title("StudyFlow deadline reminder")
        box.overrideredirect(True)
        box.attributes("-topmost", True)
        box.configure(bg=accent, padx=1, pady=1)
        body = tk.Frame(box, bg=bg, padx=18, pady=12)
        body.pack(fill="both",expand=True)

        def dismiss():
            if box in self.alerts:
                self.alerts.remove(box)
                box.destroy()
        tk.Button(body,text="Dismiss",command=dismiss,fg=accent,bg=bg,bd=0,
                  cursor="hand2",font=("Segoe UI",10)).pack(side="right",anchor="n",padx=(12,0))
        col = tk.Frame(body,bg=bg)
        col.pack(side="left",fill="both",expand=True)
        tk.Label(col,text="StudyFlow",font=("Segoe UI",11,"bold"),bg=bg,fg=accent).pack(anchor="w")
        for notice in entries[:4]:
            tk.Label(col,text=notice["title"],font=("Segoe UI",12,"bold"),wraplength=300,
                     justify="left",bg=bg,fg=fg).pack(anchor="w",pady=(7,0))
            description = ("Less than 10 minutes left  ·  " if notice["urgent"] else "") + notice["when"]
            tk.Label(col,text=description,wraplength=305,justify="left",font=("Segoe UI",10),
                     bg=bg,fg=muted).pack(anchor="w")
        if len(entries)>4:
            tk.Label(col,text=f"+ {len(entries)-4} more in StudyFlow",bg=bg,fg=accent).pack(anchor="w")
        box.update_idletasks()
        area = RECT()
        if not ctypes.windll.user32.SystemParametersInfoW(48,0,ctypes.byref(area),0):
            area.right,area.bottom = self.root.winfo_screenwidth(),self.root.winfo_screenheight()
        x = max(0,area.right-box.winfo_reqwidth()-18)
        offset = sum(p.winfo_reqheight()+8 for p in self.alerts)
        y = max(0,area.bottom-box.winfo_reqheight()-18-offset)
        box.geometry(f"+{x}+{y}")
        self.alerts.append(box)
        box.deiconify()
        box.after(25000,dismiss)
        box.update_idletasks()
        try:
            winsound.PlaySound(self.sound,winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        except RuntimeError:
            logging.warning("The Windows audio device was unavailable.")
            try:
                winsound.MessageBeep()
            except RuntimeError:
                pass


def main():
    logging.basicConfig(level=logging.INFO, handlers=[RotatingFileHandler(
        ROOT/"reminder-worker.log",maxBytes=64000,backupCount=1,encoding="utf8")],
        format="%(asctime)s %(message)s")
    config = {**dotenv_values(ROOT/".env"), **os.environ}
    client = MongoClient(config.get("MONGO_URI","mongodb://127.0.0.1:27017/"),
                         serverSelectionTimeoutMS=3500,connectTimeoutMS=3500,socketTimeoutMS=4000)
    db = client[config.get("MONGO_DB","studyflow")]
    ui = DesktopAlerts()
    logging.info("StudyFlow desktop reminders started.")

    def check():
        try:
            count = poll(db, ui.show)
            if count:
                logging.info("Displayed %d reminder(s).",count)
        except Exception as error:
            logging.warning("Check failed (%s). Retrying.",type(error).__name__)
        ui.root.after(5000,check)
    ui.root.after(10,check)
    ui.root.mainloop()


if __name__ == "__main__":
    main()
