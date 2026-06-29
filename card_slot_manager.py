"""
card_slot_manager.py
====================
Card Slot 設定模組（純 Slot 設定，韌體FW 已移至 Card Tab 設備列旁輸入框）

每列代表一個 Slot 的設定：
  - Slot 類型（PCIe / OCP）
  - Slot 位置（數字）
  - 測試結果（P / F / X）

app_state.card_slot_config 格式：
  [
    {'type': 'PCIe', 'position': '1', 'result': 'P'},
    {'type': 'OCP',  'position': '2', 'result': 'F'},
    ...
  ]
"""

import tkinter as tk
from tkinter import ttk, messagebox
from config import app_state
from log_utils import log

SLOT_TYPES   = ["請選擇", "PCIe", "OCP"]
SLOT_RESULTS = ["請選擇", "P", "F", "X"]

RESULT_COLORS = {
    "P":    {"bg": "#1b5e20", "fg": "#a5d6a7", "label": "✓ Pass"},
    "F":    {"bg": "#7f0000", "fg": "#ef9a9a", "label": "✗ Fail"},
    "X":    {"bg": "#37474f", "fg": "#b0bec5", "label": "✕ N/T"},
    "請選擇": {"bg": "#f5f5f5", "fg": "#888888", "label": "—"},
}

BG       = "#ffffff"
BG_ROW_A = "#ffffff"
BG_ROW_B = "#f8f9fa"
BG_HEAD  = "#1976D2"
FG_HEAD  = "#ffffff"
ACCENT   = "#1976D2"


class CardSlotManager:

    def __init__(self):
        self._win       = None
        self._rows      = []
        self._count_var = None

    def open(self, *_):
        if self._win and self._win.winfo_exists():
            self._win.lift()
            self._win.focus_force()
            return
        self._build()

    def close(self, *_):
        if self._win and self._win.winfo_exists():
            self._win.destroy()
        self._win = None

    def _build(self):
        self._rows = []
        root = app_state.root
        self._win = tk.Toplevel(root)
        self._win.title("🔧 Card Slot 設定")
        self._win.configure(bg=BG)
        self._win.resizable(True, True)

        W, H = 660, 500
        sx = root.winfo_x() + max(0, (root.winfo_width()  - W) // 2)
        sy = root.winfo_y() + max(0, (root.winfo_height() - H) // 2)
        self._win.geometry(f"{W}x{H}+{sx}+{sy}")
        self._win.minsize(540, 360)
        self._win.protocol("WM_DELETE_WINDOW", self.close)
        self._win.bind("<Escape>", self.close)

        self._build_toolbar()
        self._build_header()
        self._build_list()
        self._build_buttons()

        existing = getattr(app_state, 'card_slot_config', [])
        if existing:
            for row_data in existing:
                self._add_row(
                    row_data.get('type',     '請選擇'),
                    row_data.get('position', ''),
                    row_data.get('result',   '請選擇'),
                )
        else:
            self._add_row()

    def _build_toolbar(self):
        tb = tk.Frame(self._win, bg=BG_HEAD, height=40)
        tb.pack(fill=tk.X)
        tb.pack_propagate(False)
        tk.Label(tb, text="🔧 Card Slot 設定",
                 font=("Arial", 11, "bold"),
                 bg=BG_HEAD, fg=FG_HEAD).pack(side=tk.LEFT, padx=12, pady=8)
        tk.Label(tb,
                 text="設定每個 Slot 的類型、位置與測試結果，執行時自動填入網頁",
                 font=("Arial", 8), bg=BG_HEAD, fg="#bbdefb").pack(
                     side=tk.LEFT, padx=4)

    def _build_header(self):
        bar = tk.Frame(self._win, bg="#f0f0f0", pady=4)
        bar.pack(fill=tk.X)

        tk.Button(bar, text="＋ 新增列", command=self._add_row,
                  bg="#2196F3", fg="white", font=("Arial", 9, "bold"),
                  relief=tk.FLAT, padx=10, pady=3, cursor="hand2").pack(
                      side=tk.LEFT, padx=(10, 4), pady=4)
        tk.Button(bar, text="－ 減少列", command=self._remove_row,
                  bg="#f44336", fg="white", font=("Arial", 9, "bold"),
                  relief=tk.FLAT, padx=10, pady=3, cursor="hand2").pack(
                      side=tk.LEFT, padx=4)
        ttk.Separator(bar, orient="vertical").pack(
            side=tk.LEFT, fill=tk.Y, padx=12, pady=4)
        tk.Button(bar, text="⬇ 套用第一列到全部", command=self._apply_first_to_all,
                  bg="#FF9800", fg="white", font=("Arial", 9, "bold"),
                  relief=tk.FLAT, padx=10, pady=3, cursor="hand2").pack(
                      side=tk.LEFT, padx=4)

        self._count_var = tk.StringVar(value="共 0 列")
        tk.Label(bar, textvariable=self._count_var,
                 bg="#f0f0f0", fg="#555", font=("Arial", 9)).pack(
                     side=tk.RIGHT, padx=12)

        # 欄位標頭
        hdr = tk.Frame(self._win, bg="#e8eaf6")
        hdr.pack(fill=tk.X, padx=8)
        for txt, w in [("#", 4), ("Slot 類型", 12), ("Slot 位置", 14), ("測試結果", 18), ("", 5)]:
            tk.Label(hdr, text=txt, bg="#e8eaf6", fg=ACCENT,
                     font=("Arial", 9, "bold"), width=w,
                     anchor="center").pack(side=tk.LEFT, padx=4, pady=5)

    def _build_list(self):
        container = tk.Frame(self._win, bg=BG)
        container.pack(fill=tk.BOTH, expand=True, padx=8, pady=(0, 4))

        self._canvas = tk.Canvas(container, bg=BG, highlightthickness=0)
        vsb = ttk.Scrollbar(container, orient="vertical", command=self._canvas.yview)
        self._canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self._canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._list_frame = tk.Frame(self._canvas, bg=BG)
        self._canvas_win = self._canvas.create_window(
            (0, 0), window=self._list_frame, anchor="nw")
        self._list_frame.bind("<Configure>",
            lambda e: self._canvas.configure(
                scrollregion=self._canvas.bbox("all")))
        self._canvas.bind("<Configure>",
            lambda e: self._canvas.itemconfig(
                self._canvas_win, width=e.width))

        def _mw(ev):
            if ev.delta:
                self._canvas.yview_scroll(int(-1*(ev.delta/120)), "units")
            elif ev.num == 4: self._canvas.yview_scroll(-1, "units")
            elif ev.num == 5: self._canvas.yview_scroll( 1, "units")
        self._canvas.bind("<MouseWheel>", _mw)
        self._list_frame.bind("<MouseWheel>", _mw)

    def _build_buttons(self):
        foot = tk.Frame(self._win, bg="#f0f0f0", pady=4)
        foot.pack(fill=tk.X, side=tk.BOTTOM)
        tk.Button(foot, text="✓ 確認儲存", command=self._confirm,
                  bg="#4CAF50", fg="white", font=("Arial", 10, "bold"),
                  relief=tk.FLAT, padx=16, pady=5, cursor="hand2").pack(
                      side=tk.RIGHT, padx=10, pady=6)
        tk.Button(foot, text="✕ 取消", command=self.close,
                  bg="#9e9e9e", fg="white", font=("Arial", 9),
                  relief=tk.FLAT, padx=10, pady=5, cursor="hand2").pack(
                      side=tk.RIGHT, padx=4)
        tk.Button(foot, text="🗑 清除全部", command=self._clear_all,
                  bg="#607d8b", fg="white", font=("Arial", 9),
                  relief=tk.FLAT, padx=10, pady=5, cursor="hand2").pack(
                      side=tk.LEFT, padx=10)

    def _add_row(self, slot_type="請選擇", position="", result="請選擇"):
        idx    = len(self._rows)
        row_bg = BG_ROW_A if idx % 2 == 0 else BG_ROW_B

        row = tk.Frame(self._list_frame, bg=row_bg,
                       relief=tk.GROOVE, borderwidth=1)
        row.pack(fill=tk.X, padx=4, pady=2)

        # 序號
        tk.Label(row, text=f"{idx+1}", width=4,
                 bg=row_bg, fg="#888", font=("Arial", 9),
                 anchor="center").pack(side=tk.LEFT, padx=4, pady=8)

        # Slot 類型
        type_var = tk.StringVar(value=slot_type)
        ttk.Combobox(row, textvariable=type_var,
                     values=SLOT_TYPES, width=10,
                     font=("Arial", 9), state="readonly").pack(
                         side=tk.LEFT, padx=6, pady=6)

        # Slot 位置
        pos_var   = tk.StringVar(value=position)
        pos_entry = tk.Entry(row, textvariable=pos_var,
                             width=12, font=("Arial", 10),
                             relief=tk.SOLID, bd=1,
                             bg="white", fg="#212121")
        pos_entry.pack(side=tk.LEFT, padx=6, pady=6, ipady=3)

        # 測試結果
        res_var = tk.StringVar(value=result)
        res_cb  = ttk.Combobox(row, textvariable=res_var,
                               values=SLOT_RESULTS, width=8,
                               font=("Arial", 9), state="readonly")
        res_cb.pack(side=tk.LEFT, padx=6, pady=6)

        # 結果顏色標籤
        rc      = RESULT_COLORS.get(result, RESULT_COLORS["請選擇"])
        res_lbl = tk.Label(row, text=rc["label"],
                           bg=rc["bg"], fg=rc["fg"],
                           font=("Arial", 9, "bold"),
                           width=10, anchor="center", padx=4, pady=2)
        res_lbl.pack(side=tk.LEFT, padx=6, pady=6)

        def _on_res_change(*_, lbl=res_lbl, var=res_var):
            r  = var.get()
            rc = RESULT_COLORS.get(r, RESULT_COLORS["請選擇"])
            lbl.config(text=rc["label"], bg=rc["bg"], fg=rc["fg"])
        res_var.trace_add("write", _on_res_change)

        row_info = {
            'frame':    row,
            'type_var': type_var,
            'pos_var':  pos_var,
            'res_var':  res_var,
            'res_lbl':  res_lbl,
        }
        self._rows.append(row_info)
        self._update_count()

        # Enter 跳下一列
        def _next_row(e, cur_idx=idx):
            nxt = cur_idx + 1
            if nxt < len(self._rows):
                for child in self._rows[nxt]['frame'].winfo_children():
                    if isinstance(child, tk.Entry):
                        child.focus_set()
                        break
        pos_entry.bind("<Return>", _next_row)
        self._win.after(50, lambda: self._canvas.yview_moveto(1.0))

    def _remove_row(self):
        if not self._rows:
            return
        self._rows.pop()['frame'].destroy()
        self._update_count()

    def _clear_all(self):
        if not messagebox.askyesno("確認", "確定清除全部 Slot 列？", parent=self._win):
            return
        for r in self._rows:
            r['frame'].destroy()
        self._rows.clear()
        self._update_count()

    def _update_count(self):
        if self._count_var:
            self._count_var.set(f"共 {len(self._rows)} 列")

    def _apply_first_to_all(self):
        if not self._rows:
            messagebox.showinfo("提示", "請先新增至少一列", parent=self._win)
            return
        first = self._rows[0]
        t = first['type_var'].get()
        r = first['res_var'].get()
        for row in self._rows[1:]:
            row['type_var'].set(t)
            row['res_var'].set(r)
        messagebox.showinfo(
            "套用完成",
            f"已將第一列套用至全部 {len(self._rows)} 列\n"
            f"類型: {t}   結果: {r}\n\n（Slot 位置需個別填寫）",
            parent=self._win)

    def _confirm(self):
        config = []
        errors = []
        for i, row in enumerate(self._rows, 1):
            t   = row['type_var'].get()
            pos = row['pos_var'].get().strip()
            r   = row['res_var'].get()
            if t   == "請選擇": errors.append(f"第 {i} 列：請選擇 Slot 類型")
            if not pos:          errors.append(f"第 {i} 列：Slot 位置不可空白")
            if r   == "請選擇": errors.append(f"第 {i} 列：請選擇測試結果")
            config.append({'type': t, 'position': pos, 'result': r})

        if errors:
            messagebox.showwarning("資料不完整", "\n".join(errors[:5]), parent=self._win)
            return

        app_state.card_slot_config = config
        log(f"✓ Card Slot 設定已儲存：{len(config)} 列")
        for i, c in enumerate(config, 1):
            log(f"  [{i}] 類型={c['type']}  位置={c['position']}  結果={c['result']}")

        messagebox.showinfo("儲存成功",
            f"已儲存 {len(config)} 個 Slot 設定\n執行時將自動填入網頁表單",
            parent=self._win)
        self.close()

    @staticmethod
    def get_config():
        return getattr(app_state, 'card_slot_config', [])

    @staticmethod
    def has_config():
        return len(getattr(app_state, 'card_slot_config', [])) > 0


card_slot_manager = CardSlotManager()
