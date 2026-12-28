#!/usr/bin/env python3
"""
Browser History Collection Tool - GUI
--------------------------------------
Analyst-friendly GUI wrapper for collecting Chrome/Edge browsing history
from a remote workstation via the C$ admin share.

Usage:
  - Run: python browser_history_collector.py   (shows a console for troubleshooting)
  - Or rename to .pyw for a no-console launch.

Requirements:
  - Python 3.x (Tkinter ships with standard Windows Python installs)
  - Admin/C$ share access to the target workstation
  - Authorization to collect the user's browsing data (IR / approved request)

NOTE: For authorized security investigations only.
"""

import os
import csv
import re
import shutil
import sqlite3
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

import tkinter as tk
from tkinter import ttk, filedialog, messagebox


# ----------------------------------------------------------------------
# Core collection / parsing logic
# ----------------------------------------------------------------------
CHROME_EPOCH = datetime(1601, 1, 1)  # naive UTC reference


def build_remote_path(remote_pc, username, browser):
    """Build the UNC path to the browser History DB on the remote host."""
    remote_pc = remote_pc.strip().strip("\\")
    username = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", remote_pc):
        raise ValueError("Enter only a computer name or IPv4 address.")
    if not username or username in (".", "..") or re.search(r'[\\/:*?"<>|]', username):
        raise ValueError("Enter only the profile folder name, not a path.")
    browser = browser.strip().lower()

    if browser == "chrome":
        sub = r"AppData\Local\Google\Chrome\User Data\Default\History"
    elif browser == "edge":
        sub = r"AppData\Local\Microsoft\Edge\User Data\Default\History"
    else:
        raise ValueError("Browser must be Chrome or Edge.")

    return fr"\\{remote_pc}\C$\Users\{username}\{sub}"


def get_domain(url):
    try:
        return (urlparse(url).netloc or "").lower()
    except Exception:
        return ""


def local_to_chrome_us(dt_local):
    """
    Convert a naive LOCAL datetime (as typed by the analyst) into the
    Chrome/Edge microseconds-since-1601 value, going through UTC.
    """
    # Attach the machine's local timezone, then convert to UTC.
    dt_utc = dt_local.astimezone().astimezone(timezone.utc).replace(tzinfo=None)
    return int((dt_utc - CHROME_EPOCH).total_seconds() * 1_000_000)


def chrome_us_to_local(visit_us):
    """Convert Chrome/Edge microseconds-since-1601 (UTC) to a local datetime."""
    dt_utc = (CHROME_EPOCH + timedelta(microseconds=int(visit_us))).replace(tzinfo=timezone.utc)
    return dt_utc.astimezone()  # local tz


def collect_history(remote_pc, username, browser, start_dt, end_dt, log):
    """
    Copy the remote History DB (+ WAL/SHM) locally, query it for the timeframe,
    and return (rows, total_before_filter).
    """
    remote_path = build_remote_path(remote_pc, username, browser)
    log(f"Remote path: {remote_path}")

    if not os.path.exists(remote_path):
        raise FileNotFoundError(
            "History file not found or access denied.\n"
            "Check the PC name, username, admin share (C$) access, "
            "and that the browser profile exists."
        )

    # Copy DB (+ WAL/SHM if present) to a temp folder before querying.
    tmp_dir = tempfile.mkdtemp(prefix="bhist_")
    local_copy = os.path.join(tmp_dir, "History")  # keep base name so WAL matches

    # Convert local input -> UTC microseconds.
    start_us = local_to_chrome_us(start_dt)
    end_us = local_to_chrome_us(end_dt)

    query = """
        SELECT
            v.visit_time,
            u.url,
            u.title,
            u.visit_count
        FROM urls u
        JOIN visits v ON u.id = v.url
        WHERE v.visit_time >= ? AND v.visit_time <= ?
        ORDER BY v.visit_time DESC
    """
    count_query = "SELECT COUNT(*) FROM visits WHERE visit_time > 0"

    rows = []
    total_before_filter = 0
    conn = None
    try:
        shutil.copy2(remote_path, local_copy)
        for ext in ("-wal", "-shm"):
            side = remote_path + ext
            if os.path.exists(side):
                try:
                    shutil.copy2(side, local_copy + ext)
                    log(f"Copied sidecar: {os.path.basename(side)}")
                except OSError as error:
                    log(f"WARNING: could not copy {os.path.basename(side)}; "
                        f"the most recent visits may be missing: {error}")
        log(f"Copied history DB locally: {local_copy}")

        # Open READ-WRITE so SQLite merges the -wal file.
        # Safe here because we operate on a throwaway local copy, never the live DB.
        conn = sqlite3.connect(local_copy)
        cur = conn.cursor()

        try:
            total_before_filter = cur.execute(count_query).fetchone()[0]
        except Exception:
            total_before_filter = -1

        for visit_time, url, title, visit_count in cur.execute(query, (start_us, end_us)):
            visit_local = chrome_us_to_local(visit_time)
            rows.append({
                "VisitTime": visit_local.strftime("%Y-%m-%d %H:%M:%S"),
                "Domain": get_domain(url),
                "URL": url,
                "Title": title or "",
                "VisitCount": visit_count,
            })
    finally:
        if conn:
            conn.close()
        try:
            shutil.rmtree(tmp_dir, ignore_errors=True)
        except Exception:
            pass

    return rows, total_before_filter


# ----------------------------------------------------------------------
# GUI
# ----------------------------------------------------------------------
class BrowserHistoryApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Remote Browser History Collector")
        self.geometry("980x640")
        self.minsize(880, 560)

        self.results = []
        self._build_widgets()

    def _build_widgets(self):
        pad = {"padx": 6, "pady": 4}

        frm = ttk.LabelFrame(self, text="Collection Parameters")
        frm.pack(fill="x", padx=10, pady=(10, 6))

        ttk.Label(frm, text="Remote PC name:").grid(row=0, column=0, sticky="e", **pad)
        self.pc_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.pc_var, width=28).grid(row=0, column=1, sticky="w", **pad)

        ttk.Label(frm, text="Username / profile folder:").grid(row=0, column=2, sticky="e", **pad)
        self.user_var = tk.StringVar()
        ttk.Entry(frm, textvariable=self.user_var, width=28).grid(row=0, column=3, sticky="w", **pad)

        ttk.Label(frm, text="Browser:").grid(row=1, column=0, sticky="e", **pad)
        self.browser_var = tk.StringVar(value="Chrome")
        ttk.Combobox(
            frm, textvariable=self.browser_var, values=["Chrome", "Edge"],
            width=12, state="readonly"
        ).grid(row=1, column=1, sticky="w", **pad)

        today = datetime.now().strftime("%Y-%m-%d")
        ttk.Label(frm, text="Start (YYYY-MM-DD HH:MM):").grid(row=1, column=2, sticky="e", **pad)
        self.start_var = tk.StringVar(value=f"{today} 00:00")
        ttk.Entry(frm, textvariable=self.start_var, width=28).grid(row=1, column=3, sticky="w", **pad)

        ttk.Label(frm, text="End (YYYY-MM-DD HH:MM):").grid(row=2, column=2, sticky="e", **pad)
        self.end_var = tk.StringVar(value=f"{today} 23:59")
        ttk.Entry(frm, textvariable=self.end_var, width=28).grid(row=2, column=3, sticky="w", **pad)

        btns = ttk.Frame(self)
        btns.pack(fill="x", padx=10)
        self.run_btn = ttk.Button(btns, text="Run Collection", command=self.on_run)
        self.run_btn.pack(side="left", padx=4, pady=4)
        self.export_btn = ttk.Button(btns, text="Export to CSV", command=self.on_export, state="disabled")
        self.export_btn.pack(side="left", padx=4, pady=4)
        ttk.Button(btns, text="Clear", command=self.on_clear).pack(side="left", padx=4, pady=4)
        self.count_lbl = ttk.Label(btns, text="Records: 0")
        self.count_lbl.pack(side="right", padx=8)

        table_frm = ttk.LabelFrame(self, text="Results")
        table_frm.pack(fill="both", expand=True, padx=10, pady=6)

        cols = ("VisitTime", "Domain", "URL", "Title", "VisitCount")
        widths = (150, 170, 360, 220, 80)
        self.tree = ttk.Treeview(table_frm, columns=cols, show="headings")
        for c, w in zip(cols, widths):
            self.tree.heading(c, text=c)
            self.tree.column(c, width=w, anchor="w")

        vsb = ttk.Scrollbar(table_frm, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(table_frm, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        table_frm.rowconfigure(0, weight=1)
        table_frm.columnconfigure(0, weight=1)

        log_frm = ttk.LabelFrame(self, text="Status")
        log_frm.pack(fill="x", padx=10, pady=(0, 10))
        self.log_txt = tk.Text(log_frm, height=6, wrap="word")
        self.log_txt.pack(fill="x", padx=4, pady=4)
        self.log_txt.configure(state="disabled")

    def log_from_worker(self, msg):
        """Tkinter is not thread-safe, so hand the message to the UI thread."""
        self.after(0, self.log, msg)

    def log(self, msg):
        self.log_txt.configure(state="normal")
        self.log_txt.insert("end", msg + "\n")
        self.log_txt.see("end")
        self.log_txt.configure(state="disabled")

    def on_clear(self):
        self.tree.delete(*self.tree.get_children())
        self.results = []
        self.count_lbl.config(text="Records: 0")
        self.export_btn.config(state="disabled")
        self.log_txt.configure(state="normal")
        self.log_txt.delete("1.0", "end")
        self.log_txt.configure(state="disabled")

    def _parse_times(self):
        fmt = "%Y-%m-%d %H:%M"
        start_dt = datetime.strptime(self.start_var.get().strip(), fmt)
        end_dt = datetime.strptime(self.end_var.get().strip(), fmt)
        if end_dt < start_dt:
            raise ValueError("End time must be after start time.")
        return start_dt, end_dt

    def on_run(self):
        pc = self.pc_var.get().strip()
        user = self.user_var.get().strip()
        browser = self.browser_var.get().strip()

        if not pc or not user:
            messagebox.showwarning("Missing input", "Please enter both a PC name and a username.")
            return

        try:
            start_dt, end_dt = self._parse_times()
        except ValueError as e:
            messagebox.showerror("Invalid time", f"{e}\nUse format: YYYY-MM-DD HH:MM")
            return

        self.on_clear()
        self.run_btn.config(state="disabled")
        self.log(f"Starting collection on {pc} for {user} ({browser})...")

        t = threading.Thread(
            target=self._run_worker,
            args=(pc, user, browser, start_dt, end_dt),
            daemon=True,
        )
        t.start()

    def _run_worker(self, pc, user, browser, start_dt, end_dt):
        try:
            rows, total = collect_history(pc, user, browser, start_dt, end_dt, self.log_from_worker)
            self.after(0, self._populate, rows, total)
        except Exception as e:
            self.after(0, self._on_error, str(e))

    def _populate(self, rows, total):
        self.results = rows
        for r in rows:
            self.tree.insert("", "end", values=(
                r["VisitTime"], r["Domain"], r["URL"], r["Title"], r["VisitCount"]
            ))
        self.count_lbl.config(text=f"Records: {len(rows)}")
        if total >= 0:
            self.log(f"Total visits in DB (all time): {total}")
        self.log(f"Done. {len(rows)} record(s) in the selected timeframe.")
        self.run_btn.config(state="normal")
        if rows:
            self.export_btn.config(state="normal")
        else:
            hint = ""
            if total > 0:
                hint = (f"\n\nNote: the DB contains {total} total visit(s), "
                        "but none fell in your time window. "
                        "Check the Start/End range (times are LOCAL).")
            messagebox.showinfo("No results", "No browsing history found for that timeframe." + hint)

    def _on_error(self, msg):
        self.log("ERROR: " + msg)
        self.run_btn.config(state="normal")
        messagebox.showerror("Collection failed", msg)

    def on_export(self):
        if not self.results:
            return
        default = f"BrowserHistory_{self.pc_var.get().strip()}_{self.user_var.get().strip()}.csv"
        default = default.replace("\\", "_").replace("/", "_")
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            initialfile=default,
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(
                    f, fieldnames=["VisitTime", "Domain", "URL", "Title", "VisitCount"]
                )
                writer.writeheader()
                writer.writerows(self.results)
            self.log(f"Exported {len(self.results)} record(s) to {path}")
            messagebox.showinfo("Export complete", f"Saved to:\n{path}")
        except Exception as e:
            messagebox.showerror("Export failed", str(e))


if __name__ == "__main__":
    app = BrowserHistoryApp()
    app.mainloop()
