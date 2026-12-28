"""PLAY_THAI_DUB launcher: pick a game, check it is ready, play, watch the dub log."""
import json, os, subprocess, sys, tkinter as tk
from tkinter import filedialog, messagebox
from pathlib import Path

ROOT = (Path(sys.executable).parent if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parent.parent)
LOG = ROOT / "logs" / "dub_engine_live.log"
GAMES = ROOT / "games.json"
GOW = {"name": "God of War (2018)", "dub": True, "start": "steam://rungameid/1593500",
       "exe": r"D:\SteamLibrary\steamapps\common\GodOfWar\GoW.exe"}
BG, PANEL, LINE, TEXT, DIM, RUNE, OK, BAD = (
    "#1b2430", "#243041", "#3a4a60", "#e6edf3", "#93a4b8", "#b8452f", "#7fc8a9", "#e59a6f")
FONT = "Leelawadee UI"

def load_games():
    try:
        return json.loads(GAMES.read_text(encoding="utf-8")) or [dict(GOW)]
    except (OSError, ValueError):
        return [dict(GOW)]

def running(exe):
    name = Path(exe).name
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + name], capture_output=True,
                         text=True, errors="replace", creationflags=0x08000000).stdout
    return name.lower() in out.lower()

def checks(game):
    exe = Path(game["exe"])
    rows = [("ไฟล์เกม", exe.is_file())]
    if game["dub"]:
        snd = exe.parent / "exec" / "sound" / "pc_le"
        rows += [("DLL พากย์ไทย", (exe.parent / "DubHookDll.dll").is_file()),
                 ("สำเนาเสียงเงียบ", (snd / "english(us).silent").is_dir()),
                 ("ตัวพากย์และคำแปล", (ROOT / "runtime/venv/Scripts/python.exe").is_file()
                  and (ROOT / "data/translation_master.csv").is_file())]
    return rows

def restore_voice(exe):
    """Undo the folder swap left by the old launcher, if any. Deletes nothing."""
    voice = Path(exe).parent / "exec" / "sound" / "pc_le" / "english(us)"
    original = Path(str(voice) + ".original")
    if original.is_dir():
        if voice.is_dir():
            voice.rename(str(voice) + ".silent")
        original.rename(voice)

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Thai Dub")
        self.geometry("860x540")
        self.minsize(720, 460)
        self.configure(bg=BG)
        self.games = load_games()

        side = tk.Frame(self, bg=PANEL, width=240)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Label(side, text="เกมของคุณ", bg=PANEL, fg=TEXT, font=(FONT, 14, "bold")).pack(anchor="w", padx=18, pady=(18, 8))
        self.button(side, "เพิ่มเกม", self.add_game, LINE).pack(side="bottom", fill="x", padx=14, pady=14)
        self.list = tk.Listbox(side, bg=PANEL, fg=TEXT, font=(FONT, 11), bd=0, highlightthickness=0,
                               selectbackground=RUNE, selectforeground="white", activestyle="none",
                               exportselection=False)
        self.list.pack(fill="both", expand=True, padx=10)
        self.list.bind("<<ListboxSelect>>", lambda e: self.show())

        main = tk.Frame(self, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=26, pady=20)
        self.name = tk.Label(main, bg=BG, fg=TEXT, font=(FONT, 24, "bold"), anchor="w")
        self.name.pack(fill="x")
        tk.Frame(main, bg=RUNE, height=3, width=90).pack(anchor="w", pady=(4, 14))
        self.status = tk.Frame(main, bg=BG)
        self.status.pack(fill="x")
        self.play_btn = self.button(main, "เล่นพร้อมพากย์ไทย", self.play, RUNE, 15)
        self.play_btn.pack(anchor="w", pady=16)
        tk.Label(main, text="สถานะตัวพากย์", bg=BG, fg=DIM, font=(FONT, 10)).pack(anchor="w")
        self.log = tk.Text(main, bg=PANEL, fg=DIM, font=("Consolas", 9), bd=0, padx=10, pady=8,
                           height=8, state="disabled", wrap="none")
        self.log.pack(fill="both", expand=True)

        self.fill(0)
        self.tail()

    def button(self, parent, text, command, color, size=11):
        return tk.Button(parent, text=text, command=command, bg=color, fg="white", bd=0,
                         activebackground=LINE, activeforeground="white", cursor="hand2",
                         font=(FONT, size, "bold"), padx=20, pady=7)

    def fill(self, index):
        self.list.delete(0, "end")
        for g in self.games:
            self.list.insert("end", "  " + g["name"])
        self.list.selection_set(index)
        self.show()

    def game(self):
        sel = self.list.curselection()
        return self.games[sel[0] if sel else 0]

    def show(self):
        g = self.game()
        self.name.config(text=g["name"])
        for w in self.status.winfo_children():
            w.destroy()
        for label, ok in checks(g):
            tk.Label(self.status, text=("พร้อม   " if ok else "ไม่พบ   ") + label, bg=BG,
                     fg=OK if ok else BAD, font=(FONT, 11), anchor="w").pack(fill="x")
        if not g["dub"]:
            tk.Label(self.status, text="เกมนี้ยังไม่มีระบบพากย์ เปิดเกมได้อย่างเดียว", bg=BG,
                     fg=BAD, font=(FONT, 11), anchor="w").pack(fill="x")
        self.play_btn.config(text="เล่นพร้อมพากย์ไทย" if g["dub"] else "เปิดเกม")

    def add_game(self):
        path = filedialog.askopenfilename(title="เลือกไฟล์ .exe ของเกม", filetypes=[("เกม", "*.exe")])
        if not path:
            return
        path = os.path.normpath(path)
        self.games.append({"name": Path(path).parent.name, "exe": path, "start": path, "dub": False})
        GAMES.write_text(json.dumps(self.games, ensure_ascii=False, indent=2), encoding="utf-8")
        self.fill(len(self.games) - 1)

    def play(self):
        g = self.game()
        try:
            if running(g["exe"]):
                return messagebox.showinfo("Thai Dub", "เกมเปิดอยู่แล้ว")
            if g["dub"]:
                missing = [n for n, ok in checks(g) if not ok and n != "สำเนาเสียงเงียบ"]
                if missing:
                    return messagebox.showerror("Thai Dub", "ยังเปิดไม่ได้ ไม่พบ: " + ", ".join(missing))
                restore_voice(g["exe"])
                LOG.unlink(missing_ok=True)
            if g["start"].startswith("steam://"):
                os.startfile(g["start"])
            else:
                subprocess.Popen([g["start"]], cwd=str(Path(g["start"]).parent))
            self.play_btn.config(text="กำลังเปิดเกม...", state="disabled")
            self.wait_then_close(g, 90)
        except OSError as e:
            messagebox.showerror("Thai Dub", "เปิดเกมไม่สำเร็จ: %s" % e)

    def wait_then_close(self, g, tries):
        """Close once the dub engine (started by the game DLL) or the game itself is up."""
        if (LOG.exists() and LOG.stat().st_size > 0) if g["dub"] else running(g["exe"]):
            self.after(3000, self.destroy)
        elif tries > 0:
            self.after(2000, self.wait_then_close, g, tries - 1)
        else:
            self.play_btn.config(state="normal")
            self.show()
            messagebox.showwarning("Thai Dub", "ยังไม่เห็นเกมหรือตัวพากย์เริ่มทำงาน")

    def tail(self):
        try:
            rows = LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-14:]
        except OSError:
            rows = ["ยังไม่มีข้อมูล กดปุ่มเล่นเพื่อเริ่ม"]
        self.log.config(state="normal")
        self.log.delete("1.0", "end")
        self.log.insert("end", "\n".join(rows))
        self.log.config(state="disabled")
        self.after(2000, self.tail)

if __name__ == "__main__":
    app = App()
    if "--smoke" in sys.argv:
        app.after(1500, app.destroy)
    app.mainloop()
