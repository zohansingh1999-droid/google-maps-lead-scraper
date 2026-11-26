#!/usr/bin/env python3
"""Maps Leads Scraper - GUI (Tkinter) + live link to the extension.  Run with:  py gui.py"""
import argparse, asyncio, os, queue, re, shutil, subprocess, sys, threading, time, webbrowser
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import enrich
import link_server
import webbrowser

try:  # sharp text on Windows
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

COLS = enrich.OUT_COLS

_BRAND = re.compile(r"crawl4ai[\w\-\.]*", re.I)


def clean_text(s):
    """Hide the name of the engine library in anything shown to the user."""
    return _BRAND.sub("engine", str(s))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Maps Leads Scraper")
        self.geometry("1200x860")
        self.minsize(900, 600)
        try:
            self.state("zoomed")  # start maximised on Windows
        except Exception:
            pass
        self.q = queue.Queue()
        self.stop_ev = threading.Event()
        self.worker = None
        self.urls, self.seen_keys, self.enq_pos = [], set(), 0
        self.rows, self.total, self.completed, self.received = {}, 0, 0, 0
        self.live_q, self.live_done, self.next_idx = None, None, 0
        self.v_in, self.v_out = tk.StringVar(), tk.StringVar()
        self.live_var = tk.BooleanVar(value=True)
        self.auto_var = tk.BooleanVar(value=True)
        self.dedupe_var = tk.BooleanVar(value=True)
        self.need_website_var = tk.BooleanVar(value=True)
        self.social_var = tk.StringVar(value="any")   # off / any / both / instagram / linkedin
        self.need_owner_var = tk.BooleanVar(value=False)
        self.split_var = tk.BooleanVar(value=True)
        self.removed, self.skipped = set(), 0
        self.v = {k: tk.StringVar(value=d) for k, d in
                  dict(concurrency="2", delay_min="2", delay_max="5", wait="4", pages="3", timeout="45", limit="0").items()}
        self.build()
        self.server, self.port = link_server.make_server(self.on_urls_thread, self.status_dict)
        self.link_lbl.configure(text=(f"🔗 Extension link ON  →  port {self.port}  (use the same port in the extension)"
                                      if self.server else "🔗 Extension link OFF (port busy)"))
        self.after(120, self.poll)
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    @property
    def running(self):
        return bool(self.worker and self.worker.is_alive())

    # ---------------- UI ----------------
    def build(self):
        pad = dict(padx=8, pady=4)

        # ===== fixed top bar: buttons + progress (always visible) =====
        top = ttk.Frame(self)
        top.pack(fill="x", padx=8, pady=(8, 2))
        self.b_start = ttk.Button(top, text="▶ Start", command=self.start)
        self.b_start.pack(side="left", padx=3)
        self.b_stop = ttk.Button(top, text="⏹ Stop", command=self.stop, state="disabled")
        self.b_stop.pack(side="left", padx=3)
        ttk.Button(top, text="🗑 Remove selected", command=self.remove_selected).pack(side="left", padx=3)
        ttk.Button(top, text="💾 Save table as…", command=self.save_table).pack(side="left", padx=3)
        ttk.Button(top, text="📁 Open folder", command=self.open_folder).pack(side="left", padx=3)
        self.b_cfg = ttk.Button(top, text="⚙ Hide settings", command=self.toggle_settings)
        self.b_cfg.pack(side="left", padx=3)
        self.b_inst = ttk.Button(top, text="⬇ Install engine", command=self.install)
        self.b_inst.pack(side="right", padx=3)

        pf = ttk.Frame(self)
        pf.pack(fill="x", padx=8, pady=(0, 4))
        self.prog = ttk.Progressbar(pf, mode="determinate")
        self.prog.pack(side="left", fill="x", expand=True)
        self.status = ttk.Label(pf, text="Ready", width=44, anchor="e")
        self.status.pack(side="left", padx=8)

        # ===== resizable split: settings (scrollable) on top, results below =====
        self.pw = ttk.PanedWindow(self, orient="vertical")
        self.pw.pack(fill="both", expand=True, padx=4, pady=4)

        self.cfg_holder = ttk.Frame(self.pw)
        canvas = tk.Canvas(self.cfg_holder, highlightthickness=0, height=300)
        vsb = ttk.Scrollbar(self.cfg_holder, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        inner = ttk.Frame(canvas)
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))

        def wheel(e):
            canvas.yview_scroll(int(-e.delta / 120), "units")
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", wheel))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        f1 = ttk.LabelFrame(inner, text=" 1. Input (Maps URLs) ")
        f1.pack(fill="x", **pad)
        ttk.Label(f1, text="CSV / TXT file:").grid(row=0, column=0, sticky="w", padx=6, pady=4)
        ttk.Entry(f1, textvariable=self.v_in).grid(row=0, column=1, sticky="ew", padx=6)
        ttk.Button(f1, text="📂 Browse / Upload", command=self.browse_in).grid(row=0, column=2, padx=6)
        ttk.Label(f1, text="Or paste URLs\n(one per line):").grid(row=1, column=0, sticky="nw", padx=6, pady=4)
        self.paste = tk.Text(f1, height=3, wrap="none")
        self.paste.grid(row=1, column=1, sticky="ew", padx=6, pady=4)
        ttk.Button(f1, text="Load pasted URLs", command=self.load_pasted).grid(row=1, column=2, sticky="n", padx=6, pady=4)
        self.url_info = ttk.Label(f1, text="No URLs loaded yet.", foreground="#555")
        self.url_info.grid(row=2, column=1, sticky="w", padx=6, pady=(0, 4))
        ttk.Button(f1, text="🗑 New list", command=self.reset_list).grid(row=2, column=2, padx=6)
        f1.columnconfigure(1, weight=1)

        fl = ttk.LabelFrame(inner, text=" 🔗 Extension link (Live mode) ")
        fl.pack(fill="x", **pad)
        self.link_lbl = ttk.Label(fl, text="…", foreground="#1f6f54")
        self.link_lbl.pack(anchor="w", padx=8, pady=(4, 0))
        ttk.Checkbutton(fl, text="Live mode: scrape URLs from the extension as they arrive (runs until you press Stop or the extension says it is done)",
                        variable=self.live_var).pack(anchor="w", padx=8)
        ttk.Checkbutton(fl, text="Auto-start: begin scraping automatically when URLs arrive from the extension",
                        variable=self.auto_var).pack(anchor="w", padx=8)
        ttk.Checkbutton(fl, text="Remove duplicate leads that share the same website",
                        variable=self.dedupe_var).pack(anchor="w", padx=8, pady=(0, 4))

        ff = ttk.LabelFrame(inner, text=" Filters (which leads are kept) and separate files ")
        ff.pack(fill="x", **pad)
        ttk.Checkbutton(ff, text="Skip leads that have no website", variable=self.need_website_var).grid(row=0, column=0, sticky="w", padx=8, pady=2)
        ttk.Checkbutton(ff, text="Skip leads where no owner / decision maker is found", variable=self.need_owner_var).grid(row=0, column=1, sticky="w", padx=8)
        fs = ttk.LabelFrame(ff, text=" Instagram / LinkedIn filter ")
        fs.grid(row=1, column=0, columnspan=3, sticky="ew", padx=8, pady=4)
        for n, (val, label) in enumerate([
                ("any", "Either one is enough: keep the lead if Instagram OR LinkedIn is found"),
                ("both", "Both required: Instagram AND LinkedIn"),
                ("instagram", "Instagram required"),
                ("linkedin", "LinkedIn required"),
                ("off", "No filter: keep leads even without Instagram / LinkedIn")]):
            ttk.Radiobutton(fs, text=label, value=val, variable=self.social_var).grid(row=n // 2, column=n % 2, sticky="w", padx=8, pady=1)
        ttk.Checkbutton(ff, text="Also create separate CSVs: LinkedIn leads and Instagram leads (Website + chatbot included in each)",
                        variable=self.split_var).grid(row=2, column=0, columnspan=3, sticky="w", padx=8, pady=(2, 4))

        f2 = ttk.LabelFrame(inner, text=" 2. Settings ")
        f2.pack(fill="x", **pad)
        fields = [("concurrency", "Parallel pages (1-5)", 1, 5, 1), ("delay_min", "Wait before each URL, min (sec)", 0, 60, 1),
                  ("delay_max", "Wait before each URL, max (sec)", 0, 120, 1), ("wait", "Extra wait on websites (sec)", 0, 30, 1),
                  ("pages", "Extra pages (About/Team/Contact)", 0, 6, 1), ("timeout", "Page timeout (sec)", 10, 180, 5),
                  ("limit", "Test: first N only (0 = all)", 0, 100000, 1)]
        for n, (k, label, lo, hi, step) in enumerate(fields):
            r, c = divmod(n, 4)
            ttk.Label(f2, text=label).grid(row=r * 2, column=c, sticky="w", padx=8, pady=(6, 0))
            ttk.Spinbox(f2, from_=lo, to=hi, increment=step, textvariable=self.v[k], width=10).grid(row=r * 2 + 1, column=c, sticky="w", padx=8, pady=(0, 6))

        f3 = ttk.LabelFrame(inner, text=" 3. Result file (saved continuously) ")
        f3.pack(fill="x", **pad)
        ttk.Entry(f3, textvariable=self.v_out).grid(row=0, column=0, sticky="ew", padx=6, pady=6)
        ttk.Button(f3, text="💾 Choose name / location…", command=self.choose_out).grid(row=0, column=1, padx=6)
        f3.columnconfigure(0, weight=1)

        # ===== results: big table (both scrollbars) + log =====
        res = ttk.Frame(self.pw)
        tf = ttk.LabelFrame(res, text=" Results ")
        tf.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.tree = ttk.Treeview(tf, columns=COLS, show="headings", height=12)
        for c, w in zip(COLS, (190, 200, 260, 140, 200, 230)):
            self.tree.heading(c, text=c)
            self.tree.column(c, width=w, minwidth=90, anchor="w")
        tvs = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        ths = ttk.Scrollbar(tf, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=tvs.set, xscrollcommand=ths.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        tvs.grid(row=0, column=1, sticky="ns")
        ths.grid(row=1, column=0, sticky="ew")
        tf.rowconfigure(0, weight=1)
        tf.columnconfigure(0, weight=1)
        self.tree.bind("<Double-1>", self.open_cell)
        self.tree.bind("<Delete>", lambda e: self.remove_selected())

        f7 = ttk.LabelFrame(res, text=" Log ")
        f7.pack(fill="x", padx=4, pady=(0, 4))
        self.log = tk.Text(f7, height=5, state="disabled", wrap="word", bg="#101418", fg="#d8e0ea")
        self.log.pack(fill="both", expand=True, padx=4, pady=4)

        self.pw.add(self.cfg_holder, weight=1)
        self.pw.add(res, weight=3)
        self.cfg_visible = True

    def toggle_settings(self):
        if self.cfg_visible:
            self.pw.forget(self.cfg_holder)
            self.b_cfg.configure(text="⚙ Show settings")
        else:
            self.pw.insert(0, self.cfg_holder, weight=1)
            self.b_cfg.configure(text="⚙ Hide settings")
        self.cfg_visible = not self.cfg_visible

    # ---------------- helpers ----------------
    def write_log(self, msg):
        msg = clean_text(msg)
        self.log.configure(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def status_dict(self):  # used for the extension ping (any thread)
        return {"received": self.received, "running": self.running, "app": "maps-leads-gui"}

    def update_info(self, src=""):
        n = len(self.urls)
        self.url_info.configure(text=f"✅ {n} Maps URLs in the list {('(' + src + ')') if src else ''}" if n else "❌ No Google Maps URLs found.")

    def set_urls(self, urls, src):
        self.urls = list(urls)
        self.seen_keys = {enrich.place_key(u) for u in self.urls}
        self.enq_pos = 0
        self.update_info(src)
        self.write_log(f"{len(urls)} URLs loaded ({src})")

    def reset_list(self):
        if self.running:
            messagebox.showinfo("Running", "Press Stop first.")
            return
        self.urls, self.seen_keys, self.enq_pos, self.received = [], set(), 0, 0
        self.update_info()
        self.write_log("🗑 List cleared.")

    def browse_in(self):
        p = filedialog.askopenfilename(title="Choose the CSV/TXT file with Maps URLs",
                                       filetypes=[("CSV / TXT", "*.csv *.txt"), ("All files", "*.*")])
        if not p:
            return
        self.v_in.set(p)
        try:
            self.set_urls(enrich.read_urls(p), os.path.basename(p))
        except Exception as e:
            messagebox.showerror("Could not read the file", str(e))
        if not self.v_out.get():
            self.v_out.set(os.path.splitext(p)[0] + "_result.csv")

    def load_pasted(self):
        self.set_urls(enrich.extract_urls(self.paste.get("1.0", "end")), "paste")

    def choose_out(self):
        p = filedialog.asksaveasfilename(title="Result CSV file name", defaultextension=".csv",
                                         initialfile=os.path.basename(self.v_out.get() or "result.csv"),
                                         filetypes=[("CSV", "*.csv")])
        if p:
            self.v_out.set(p)

    def get_args(self):
        try:
            a = argparse.Namespace(
                concurrency=max(1, int(float(self.v["concurrency"].get()))),
                delay_min=float(self.v["delay_min"].get()), delay_max=float(self.v["delay_max"].get()),
                wait=float(self.v["wait"].get()), pages=int(float(self.v["pages"].get())),
                timeout=int(float(self.v["timeout"].get())), limit=int(float(self.v["limit"].get())),
                need_website=self.need_website_var.get(), social_mode=self.social_var.get(),
                need_owner=self.need_owner_var.get())
        except ValueError:
            messagebox.showerror("Settings", "Please enter numbers only in Settings.")
            return None
        if a.delay_max < a.delay_min:
            a.delay_min, a.delay_max = a.delay_max, a.delay_min
        return a

    # ---------------- URLs from the extension ----------------
    def on_urls_thread(self, urls, done):  # server thread
        self.q.put(("incoming", urls, done))

    def on_incoming(self, urls, done):
        new = 0
        for u in urls:
            k = enrich.place_key(u)
            if k in self.seen_keys:
                continue
            self.seen_keys.add(k)
            self.urls.append(u)
            new += 1
            if self.running and self.live_q is not None:
                self.live_q.put((self.next_idx, u))
                self.next_idx += 1
                self.enq_pos = len(self.urls)
                self.total += 1
        self.received += new
        if new:
            self.prog.configure(maximum=max(1, self.total))
            self.update_info("live from extension")
        if new and not self.running and self.auto_var.get():
            self.start(auto=True)
        if done and self.running and self.live_done is not None:
            self.live_done.set()
            self.write_log("🔗 The extension reported 'done' — the scraper will stop when the queue is empty.")

    # ---------------- run ----------------
    def start(self, auto=False):
        if self.running:
            return
        if not self.urls:
            self.load_pasted()
        pending = self.urls[self.enq_pos:]
        if not pending and not self.live_var.get():
            if not auto:
                messagebox.showwarning("No URLs", "Upload a CSV, paste URLs, or keep Live mode ON.")
            return
        try:
            import crawl4ai  # noqa
        except ImportError:
            if not auto and messagebox.askyesno("Engine not found", "The scraping engine is not installed. Install it now? (takes a few minutes)"):
                self.install()
            elif auto:
                self.write_log("⚠️ The scraping engine is not installed — click '⬇ Install engine'.")
            return
        args = self.get_args()
        if not args:
            return
        out = self.v_out.get().strip()
        if auto or not out:
            if auto:  # avoid overwriting the previous result file
                base = os.path.dirname(out) if out else os.getcwd()
                out = os.path.join(base, "live_result_" + time.strftime("%Y%m%d_%H%M%S") + ".csv")
                self.v_out.set(out)
            else:
                self.choose_out()
                out = self.v_out.get().strip()
                if not out:
                    return
        if not auto and os.path.exists(out) and not messagebox.askyesno("File already exists", f"{os.path.basename(out)} already exists.\nOverwrite it?"):
            return
        if args.limit > 0:
            pending = pending[: args.limit]
        self.live_q = queue.Queue()
        for i, u in enumerate(pending):
            self.live_q.put((i, u))
        self.next_idx = len(pending)
        self.enq_pos += len(pending)
        self.live_done = threading.Event()
        if not self.live_var.get():
            self.live_done.set()
        self.tree.delete(*self.tree.get_children())
        self.rows.clear()
        self.total, self.completed, self.skipped = len(pending), 0, 0
        self.removed = set()
        self.prog.configure(maximum=max(1, self.total), value=0)
        self.status.configure(text=f"0 / {self.total}")
        self.stop_ev.clear()
        self.b_start.configure(state="disabled")
        self.b_stop.configure(state="normal")
        self.write_log(f"▶ Start{' (auto)' if auto else ''}: {self.total} URLs → {out}" + ("  | Live mode: waiting for more URLs" if self.live_var.get() else ""))
        if self.split_var.get():
            li, ig = enrich.split_paths(out)
            self.write_log(f"📄 Separate files: {os.path.basename(li)} , {os.path.basename(ig)}")
        self.worker = threading.Thread(target=self._work, args=(args, out, self.live_q, self.live_done, self.dedupe_var.get(),
                                                                self.split_var.get(), self.removed), daemon=True)
        self.worker.start()

    def _work(self, args, out, lq, done_ev, dedupe, split, removed):
        try:
            asyncio.run(enrich.run_live(lq, args, on_row=lambda i, r: self.q.put(("row", i, r)),
                                        log=lambda m: self.q.put(("log", m)), stop=self.stop_ev, out_path=out,
                                        done_ev=done_ev, dedupe_site=dedupe, total_fn=lambda: self.total,
                                        split=split, removed=removed))
            self.q.put(("done", out))
        except Exception as e:
            self.q.put(("error", repr(e)))

    def stop(self):
        self.stop_ev.set()
        self.status.configure(text="Stopping… (finishing pages in progress)")
        self.write_log("⏹ Stop pressed. Letting the pages in progress finish.")

    def poll(self):
        try:
            while True:
                kind, *data = self.q.get_nowait()
                if kind == "log":
                    self.write_log(data[0])
                elif kind == "incoming":
                    self.on_incoming(*data)
                elif kind == "row":
                    i, r = data
                    self.completed += 1
                    if r:
                        self.rows[i] = r
                        self.tree.insert("", "end", iid=str(i), values=[r.get(c, "") for c in COLS])
                        self.tree.see(str(i))
                    else:
                        self.skipped += 1
                    self.prog.configure(value=self.completed)
                    self.status.configure(text=f"{self.completed}/{self.total}  ✔{len(self.rows)}  ✖{self.skipped}" + ("  (live)" if self.live_var.get() and not self.live_done.is_set() else ""))
                elif kind == "done":
                    self.finish()
                    self.write_log(f"✅ Finished. File: {data[0]}")
                    messagebox.showinfo("Finished", f"{len(self.rows)} leads collected.\nFile saved:\n{data[0]}")
                elif kind == "error":
                    self.finish()
                    self.write_log("⚠️ Error: " + data[0])
                    messagebox.showerror("Error", clean_text(data[0]))
                elif kind == "install_done":
                    self.b_inst.configure(state="normal")
                    self.write_log("✅ Install finished. Now press Start." if data[0] else "⚠️ The install had a problem — check the log.")
        except queue.Empty:
            pass
        self.after(120, self.poll)

    def finish(self):
        self.b_start.configure(state="normal")
        self.b_stop.configure(state="disabled")
        self.status.configure(text=f"{self.completed} / {self.total}")

    # ---------------- extras ----------------
    def remove_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Select leads", "First select the lead(s) to remove in the table\n(use Ctrl / Shift to select several).")
            return
        for iid in sel:
            i = int(iid)
            self.removed.add(i)
            self.rows.pop(i, None)
            self.tree.delete(iid)
        out = self.v_out.get().strip()
        if out:
            try:
                enrich.write_outputs(out, [self.rows[k] for k in sorted(self.rows)], self.split_var.get())
            except Exception as e:
                self.write_log(f"⚠️ Could not update the file: {e}")
        self.write_log(f"🗑 Removed {len(sel)} lead(s) (result files updated).")

    def save_table(self):
        if not self.rows:
            messagebox.showinfo("Empty", "The table is empty.")
            return
        p = filedialog.asksaveasfilename(title="Save table as CSV", defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if p:
            enrich.write_out(p, [self.rows[k] for k in sorted(self.rows)])
            self.write_log(f"💾 Saved: {p}")

    def open_folder(self):
        p = self.v_out.get() or self.v_in.get()
        d = os.path.dirname(p) if p else os.getcwd()
        try:
            os.startfile(d)  # Windows
        except AttributeError:
            webbrowser.open("file://" + d)

    def open_cell(self, ev):
        iid = self.tree.identify_row(ev.y)
        col = self.tree.identify_column(ev.x)
        if not iid:
            return
        name = COLS[int(col.replace("#", "")) - 1]
        url = self.tree.set(iid, name)
        if name in ("Website", "Instagram", "LinkedIn") and url.startswith("http"):
            webbrowser.open(url)

    def install(self):
        self.b_inst.configure(state="disabled")
        self.write_log("⬇ Installing the scraping engine… (internet required, takes a few minutes)")
        threading.Thread(target=self._install, daemon=True).start()

    def _run(self, cmd):
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="ignore", creationflags=flags)
        for line in p.stdout:
            self.q.put(("log", line.rstrip()))
        return p.wait() == 0

    def _install_frozen(self):
        """EXE mode: libraries are already bundled, only the Chromium browser must be downloaded."""
        try:
            from playwright._impl._driver import compute_driver_executable, get_driver_env
            drv = compute_driver_executable()
            cmd = list(drv) if isinstance(drv, (tuple, list)) else [str(drv)]
            env = dict(os.environ, **get_driver_env())
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            p = subprocess.Popen(cmd + ["install", "chromium"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, errors="ignore", env=env, creationflags=flags)
            for line in p.stdout:
                self.q.put(("log", line.rstrip()))
            return p.wait() == 0
        except Exception as e:
            self.q.put(("log", f"Browser download failed: {e}"))
            return False

    def _install(self):
        if getattr(sys, "frozen", False):
            self.q.put(("install_done", self._install_frozen()))
            return
        ok = self._run([sys.executable, "-m", "pip", "install", "-U", "crawl4ai"])
        if ok:
            setup = shutil.which("crawl4ai-setup")
            ok = self._run([setup]) if setup else False
            if not ok:
                ok = self._run([sys.executable, "-m", "playwright", "install", "chromium"])
        self.q.put(("install_done", ok))

    def on_close(self):
        if self.running:
            if not messagebox.askyesno("Close?", "The scraper is still running. Close anyway?"):
                return
            self.stop_ev.set()
        try:
            if self.server:
                self.server.shutdown()
        except Exception:
            pass
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
