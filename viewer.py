import json
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os

# ── Load data ──────────────────────────────────────────────────────────────────

DEFAULT_PATH = os.path.join(".", "re_examples.jsonl")

def load_jsonl(path: str) -> list[dict]:
    entries = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries

# ── GUI ────────────────────────────────────────────────────────────────────────

class REViewer:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("RE Examples Viewer")
        self.root.geometry("900x700")
        self.root.configure(bg="#f5f5f5")

        self.entries: list[dict] = []
        self.index: int = 0

        self._build_ui()
        self._try_load_default()

    def _build_ui(self):
        # ── Top bar ───────────────────────────────────────────────────────────
        top = tk.Frame(self.root, bg="#2c3e50", pady=8)
        top.pack(fill="x")

        tk.Label(top, text="RE Examples Viewer", font=("Helvetica", 14, "bold"),
                 bg="#2c3e50", fg="white").pack(side="left", padx=16)

        tk.Button(top, text="Open file…", command=self._open_file,
                  bg="#3498db", fg="white", relief="flat",
                  padx=10, pady=4).pack(side="right", padx=12)

        # ── Counter label ─────────────────────────────────────────────────────
        self.counter_var = tk.StringVar(value="No file loaded")
        tk.Label(self.root, textvariable=self.counter_var,
                 font=("Helvetica", 10), bg="#f5f5f5", fg="#555").pack(pady=(8, 0))

        # ── Metadata strip ────────────────────────────────────────────────────
        meta_frame = tk.Frame(self.root, bg="#ecf0f1", pady=6, padx=12)
        meta_frame.pack(fill="x", padx=16, pady=(6, 0))

        self.meta_vars = {}
        meta_fields = [
            ("category",     "Category"),
            ("triple_count", "Triple count"),
            ("entity",       "Entity"),
            ("sentence_id",  "Sentence ID"),
        ]
        for col, (key, label) in enumerate(meta_fields):
            tk.Label(meta_frame, text=label + ":", font=("Helvetica", 9, "bold"),
                     bg="#ecf0f1", fg="#2c3e50").grid(row=0, column=col*2, sticky="w", padx=(0, 4))
            var = tk.StringVar()
            self.meta_vars[key] = var
            tk.Label(meta_frame, textvariable=var, font=("Helvetica", 9),
                     bg="#ecf0f1", fg="#555").grid(row=0, column=col*2+1, sticky="w", padx=(0, 20))

        # ── Sentence box ──────────────────────────────────────────────────────
        tk.Label(self.root, text="Sentence", font=("Helvetica", 10, "bold"),
                 bg="#f5f5f5", fg="#2c3e50", anchor="w").pack(fill="x", padx=16, pady=(10, 2))

        sent_frame = tk.Frame(self.root, bg="#f5f5f5")
        sent_frame.pack(fill="x", padx=16)

        self.sentence_text = tk.Text(sent_frame, height=4, wrap="word",
                                     font=("Helvetica", 10), relief="solid",
                                     bd=1, bg="white", fg="#2c3e50",
                                     padx=8, pady=6, state="disabled")
        sent_sb = tk.Scrollbar(sent_frame, command=self.sentence_text.yview)
        self.sentence_text.configure(yscrollcommand=sent_sb.set)
        self.sentence_text.pack(side="left", fill="x", expand=True)
        sent_sb.pack(side="right", fill="y")

        # ── Triples table ─────────────────────────────────────────────────────
        tk.Label(self.root, text="Triples", font=("Helvetica", 10, "bold"),
                 bg="#f5f5f5", fg="#2c3e50", anchor="w").pack(fill="x", padx=16, pady=(10, 2))

        table_frame = tk.Frame(self.root, bg="#f5f5f5")
        table_frame.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        cols = ("#", "Subject", "Predicate", "Object", "Subject ID", "Predicate ID", "Object ID")
        self.tree = ttk.Treeview(table_frame, columns=cols, show="headings", height=10)

        col_widths = [40, 160, 140, 160, 90, 100, 90]
        for col, width in zip(cols, col_widths):
            self.tree.heading(col, text=col)
            self.tree.column(col, width=width, anchor="w")

        vsb = ttk.Scrollbar(table_frame, orient="vertical",   command=self.tree.yview)
        hsb = ttk.Scrollbar(table_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)

        # Alternating row colours
        self.tree.tag_configure("odd",  background="#ffffff")
        self.tree.tag_configure("even", background="#eaf4fb")

        # ── Nav buttons ───────────────────────────────────────────────────────
        nav = tk.Frame(self.root, bg="#f5f5f5", pady=10)
        nav.pack()

        btn_style = dict(relief="flat", padx=20, pady=6,
                         font=("Helvetica", 10, "bold"), cursor="hand2")

        self.prev_btn = tk.Button(nav, text="◀  Previous", command=self._prev,
                                  bg="#95a5a6", fg="white", **btn_style)
        self.prev_btn.grid(row=0, column=0, padx=8)

        self.next_btn = tk.Button(nav, text="Next  ▶", command=self._next,
                                  bg="#2ecc71", fg="white", **btn_style)
        self.next_btn.grid(row=0, column=1, padx=8)

    # ── Data loading ───────────────────────────────────────────────────────────

    def _try_load_default(self):
        if os.path.isfile(DEFAULT_PATH):
            self._load(DEFAULT_PATH)

    def _open_file(self):
        path = filedialog.askopenfilename(
            title="Open JSONL file",
            filetypes=[("JSONL files", "*.jsonl"), ("All files", "*.*")]
        )
        if path:
            self._load(path)

    def _load(self, path: str):
        try:
            self.entries = load_jsonl(path)
        except Exception as e:
            messagebox.showerror("Error", f"Could not load file:\n{e}")
            return
        if not self.entries:
            messagebox.showwarning("Empty", "No entries found in file.")
            return
        self.index = 0
        self._render()

    # ── Navigation ─────────────────────────────────────────────────────────────

    def _prev(self):
        if self.entries and self.index > 0:
            self.index -= 1
            self._render()

    def _next(self):
        if self.entries and self.index < len(self.entries) - 1:
            self.index += 1
            self._render()

    # ── Rendering ──────────────────────────────────────────────────────────────

    def _render(self):
        if not self.entries:
            return

        entry = self.entries[self.index]
        total = len(self.entries)

        # Counter
        self.counter_var.set(f"Entry {self.index + 1} of {total}")

        # Metadata
        for key, var in self.meta_vars.items():
            var.set(str(entry.get(key, "")))

        # Sentence
        self.sentence_text.configure(state="normal")
        self.sentence_text.delete("1.0", "end")
        self.sentence_text.insert("end", entry.get("sentence", ""))
        self.sentence_text.configure(state="disabled")

        # Triples table
        for row in self.tree.get_children():
            self.tree.delete(row)

        for i, t in enumerate(entry.get("triples", [])):
            tag = "even" if i % 2 == 0 else "odd"
            self.tree.insert("", "end", values=(
                t.get("triple_index", ""),
                t.get("subject_label", ""),
                t.get("predicate_label", ""),
                t.get("object_label", ""),
                t.get("subject_id", ""),
                t.get("predicate_id", ""),
                t.get("object_id", ""),
            ), tags=(tag,))

        # Button states
        self.prev_btn.configure(bg="#bdc3c7" if self.index == 0 else "#95a5a6",
                                state="disabled" if self.index == 0 else "normal")
        self.next_btn.configure(bg="#27ae60" if self.index < total - 1 else "#bdc3c7",
                                state="disabled" if self.index >= total - 1 else "normal")


# ── Entry point ────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    root = tk.Tk()
    app = REViewer(root)
    root.mainloop()