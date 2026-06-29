"""
statistics_window.py
====================
統計總覽視窗模組（對應截圖功能）

欄位結構：
  類別 | P0[✓✗↓?] | P1[✓✗↓?] | P2[✓✗↓?] | P3[✓✗↓?] | P4[✓✗↓?] | Total | PASS | FAIL | Insufficient | 未下結果

Result 對應：
  ✓ 綠色  = Pass / Conditional
  ✗ 紅色  = Fail
  ↓ 藍色  = Insufficient
  ? 黃色  = N/A / 未下結果
"""

import tkinter as tk
from tkinter import ttk
from config import Config, app_state
from log_utils import log


# ════════════════════════════════════════════════════════════════════
#  Result 正規化
# ════════════════════════════════════════════════════════════════════

def _normalize_result(result_str: str) -> str:
    """將各種 Result 字串統一為 pass / fail / insufficient / na"""
    r = (result_str or '').strip().lower()
    if r in ('pass', 'conditional', 'p'):
        return 'pass'
    if r in ('fail', 'f'):
        return 'fail'
    if r in ('insufficient', 'insuf', 'i'):
        return 'insufficient'
    return 'na'


def _normalize_priority(priority_str: str) -> str:
    """將 Priority 值轉成 P0~P4，未知的歸入 P0"""
    p = (priority_str or '').strip().upper()
    mapping = {
        'P0': 'P0', '0': 'P0',
        'P1': 'P1', '1': 'P1',
        'P2': 'P2', '2': 'P2',
        'P3': 'P3', '3': 'P3',
        'P4': 'P4', '4': 'P4',
    }
    return mapping.get(p, 'P0')


# ════════════════════════════════════════════════════════════════════
#  統計計算
# ════════════════════════════════════════════════════════════════════

PRIORITIES = ['P0', 'P1', 'P2', 'P3', 'P4']
RESULTS    = ['pass', 'fail', 'insufficient', 'na']


def compute_stats() -> dict:
    """
    從 app_state.all_devices 計算統計資料。
    回傳結構：
    {
      tab_name: {
        'P0': {'pass':0,'fail':0,'insufficient':0,'na':0},
        ...
        'total': int,
        'pass':int, 'fail':int, 'insufficient':int, 'na':int
      }, ...
    }
    """
    stats = {}
    for tab in Config.TAB_NAMES:
        tab_stat = {}
        for p in PRIORITIES:
            tab_stat[p] = {r: 0 for r in RESULTS}
        tab_stat['total']        = 0
        tab_stat['pass']         = 0
        tab_stat['fail']         = 0
        tab_stat['insufficient'] = 0
        tab_stat['na']           = 0

        devices = app_state.all_devices.get(tab, [])
        for dev in devices:
            prio   = _normalize_priority(dev.get('Priority', ''))
            result = _normalize_result(dev.get('Result', ''))
            tab_stat[prio][result] += 1
            tab_stat['total']       += 1
            tab_stat[result]        += 1

        stats[tab] = tab_stat
    return stats


# ════════════════════════════════════════════════════════════════════
#  統計總覽視窗
# ════════════════════════════════════════════════════════════════════

class StatisticsWindow:
    """統計總覽視窗（可獨立開啟，也可嵌在主視窗旁）"""

    # 顏色配置（仿照截圖深色風格）
    BG_DARK   = "#1e2228"
    BG_ROW_A  = "#22272e"
    BG_ROW_B  = "#1e2228"
    BG_HEADER = "#16191e"
    BG_PRIO   = "#1a2030"

    FG_WHITE  = "#e0e0e0"
    FG_GREY   = "#8b949e"
    FG_PASS   = "#3fb950"   # 綠
    FG_FAIL   = "#f85149"   # 紅
    FG_INSUF  = "#58a6ff"   # 藍
    FG_NA     = "#d29922"   # 黃
    FG_TOTAL  = "#e0e0e0"

    COL_P     = {"pass": FG_PASS, "fail": FG_FAIL,
                 "insufficient": FG_INSUF, "na": FG_NA}
    ICONS     = {"pass": "P", "fail": "F", "insufficient": "I", "na": "-"}
    ICON_FG   = {"pass": FG_PASS, "fail": FG_FAIL,
                 "insufficient": FG_INSUF, "na": FG_NA}

    def __init__(self, parent=None):
        self._win        = None
        self._cells      = {}   # (tab, col_key) -> tk.Label
        self._auto_var   = None
        self._auto_id    = None
        self._parent     = parent

    # ── 開啟 / 關閉 ──────────────────────────────────────────────

    def open(self):
        if self._win and self._win.winfo_exists():
            self._win.lift()
            return
        self._build()

    def close(self):
        if self._auto_id:
            try:
                self._win.after_cancel(self._auto_id)
            except Exception:
                pass
        if self._win and self._win.winfo_exists():
            self._win.destroy()
        self._win = None

    # ── 建立視窗 ──────────────────────────────────────────────────

    def _build(self):
        root = app_state.root
        self._win = tk.Toplevel(root)
        self._win.title("📊 統計總覽")
        self._win.configure(bg=self.BG_DARK)
        self._win.resizable(True, True)

        # 置中顯示
        self._win.update_idletasks()
        w_w, w_h = 1100, 380
        sx = root.winfo_x() + max(0, (root.winfo_width()  - w_w) // 2)
        sy = root.winfo_y() + max(0, (root.winfo_height() - w_h) // 2)
        self._win.geometry(f"{w_w}x{w_h}+{sx}+{sy}")
        self._win.minsize(900, 300)

        # ── 頂部工具列 ──
        toolbar = tk.Frame(self._win, bg=self.BG_HEADER, height=36)
        toolbar.pack(fill=tk.X)
        toolbar.pack_propagate(False)

        tk.Label(toolbar, text="📊 統計總覽",
                 font=("Arial", 11, "bold"),
                 bg=self.BG_HEADER, fg=self.FG_WHITE).pack(side=tk.LEFT, padx=12, pady=6)

        self._auto_var = tk.BooleanVar(value=True)
        tk.Checkbutton(toolbar, text="獲取設備後自動更新",
                       variable=self._auto_var,
                       bg=self.BG_HEADER, fg=self.FG_GREY,
                       selectcolor=self.BG_DARK,
                       activebackground=self.BG_HEADER,
                       activeforeground=self.FG_WHITE,
                       font=("Arial", 9)).pack(side=tk.LEFT, padx=8)

        tk.Button(toolbar, text="🔄 立即更新", command=self.refresh,
                  bg="#2d333b", fg=self.FG_WHITE, font=("Arial", 9),
                  relief=tk.FLAT, padx=10, pady=2, cursor="hand2").pack(
                      side=tk.RIGHT, padx=8, pady=5)

        # ── 圖例 ──
        legend_frame = tk.Frame(toolbar, bg=self.BG_HEADER)
        legend_frame.pack(side=tk.RIGHT, padx=10)
        for txt, fg in [("[Pass]", self.FG_PASS), ("[Fail]", self.FG_FAIL),
                        ("[Insuf]", self.FG_INSUF), ("[未下結果]", self.FG_NA)]:
            tk.Label(legend_frame, text=txt, fg=fg,
                     bg=self.BG_HEADER, font=("Arial", 8)).pack(side=tk.LEFT, padx=5)

        # ── 表格捲動區 ──
        outer = tk.Frame(self._win, bg=self.BG_DARK)
        outer.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        canvas  = tk.Canvas(outer, bg=self.BG_DARK, highlightthickness=0)
        h_scroll = ttk.Scrollbar(outer, orient="horizontal", command=canvas.xview)
        v_scroll = ttk.Scrollbar(outer, orient="vertical",   command=canvas.yview)
        canvas.configure(xscrollcommand=h_scroll.set, yscrollcommand=v_scroll.set)
        h_scroll.pack(side=tk.BOTTOM, fill=tk.X)
        v_scroll.pack(side=tk.RIGHT,  fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self._table_frame = tk.Frame(canvas, bg=self.BG_DARK)
        self._canvas_win = canvas.create_window((0, 0), window=self._table_frame, anchor="nw")
        # 讓 table_frame 寬度跟 canvas 一樣
        canvas.bind("<Configure>",
            lambda e: canvas.itemconfig(self._canvas_win, width=e.width))
        self._table_frame.bind("<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        # 滑鼠滾輪
        def _mw(ev):
            if ev.delta:
                canvas.yview_scroll(int(-1*(ev.delta/120)), "units")
            elif ev.num == 4:
                canvas.yview_scroll(-1, "units")
            elif ev.num == 5:
                canvas.yview_scroll(1, "units")
        canvas.bind_all("<MouseWheel>", _mw)

        self._canvas = canvas
        self._build_table()
        self.refresh()

        self._win.protocol("WM_DELETE_WINDOW", self.close)

    # ── 建立表頭與列 ──────────────────────────────────────────────

    def _build_table(self):
        f   = self._table_frame
        PAD = dict(padx=3, pady=4, sticky="nsew")
        FONT_H = ("Arial", 9, "bold")
        FONT_D = ("Arial", 10)

        # ── 計算欄寬 ──
        # 類別欄, P0~P4各4子欄, Total, PASS, FAIL, Insufficient, 未下結果
        col = 0

        def _lbl(parent, text, row, col, fg, bg, font, width=4, **kw):
            lb = tk.Label(parent, text=text, fg=fg, bg=bg, font=font,
                          width=width, anchor="center",
                          relief=tk.FLAT, borderwidth=0)
            lb.grid(row=row, column=col, **{**PAD, **kw})
            return lb

        # ══ 第一行：大欄頭 ══
        # 類別
        _lbl(f, "類別", 0, 0, self.FG_WHITE, self.BG_HEADER,
             FONT_H, width=8, rowspan=2, pady=1, padx=2)

        # P0~P4 大欄頭（跨 4 子欄）
        for pi, p in enumerate(PRIORITIES):
            c_start = 1 + pi * 4
            hdr = tk.Label(f, text=p, fg=self.FG_INSUF, bg=self.BG_PRIO,
                           font=FONT_H, anchor="center",
                           relief=tk.FLAT, borderwidth=0)
            hdr.grid(row=0, column=c_start, columnspan=4,
                     padx=1, pady=1, sticky="nsew")
        # Total / PASS / FAIL / Insufficient / 未下結果
        fixed_cols = [
            ("Total",        self.FG_WHITE),
            ("PASS",         self.FG_PASS),
            ("FAIL",         self.FG_FAIL),
            ("Insuf",        self.FG_INSUF),
            ("未下結果",      self.FG_NA),
        ]
        c_fixed = 1 + len(PRIORITIES) * 4
        for fi, (txt, fg) in enumerate(fixed_cols):
            _lbl(f, txt, 0, c_fixed + fi, fg, self.BG_HEADER,
                 FONT_H, width=6, rowspan=2)

        # ══ 第二行：P0~P4 的子欄頭（✓✗↓?）══
        for pi in range(len(PRIORITIES)):
            c_start = 1 + pi * 4
            for ri, r in enumerate(RESULTS):
                ic = self.ICONS[r]
                fg = self.ICON_FG[r]
                _lbl(f, ic, 1, c_start + ri, fg, self.BG_PRIO, FONT_H, width=3)

        # ══ 分隔線 ══
        sep = tk.Frame(f, bg="#30363d", height=2)
        sep.grid(row=2, column=0, columnspan=100, sticky="ew", padx=0, pady=0)

        # ══ 資料列 ══
        self._cells = {}
        for ti, tab in enumerate(Config.TAB_NAMES):
            row   = 3 + ti
            bg_r  = self.BG_ROW_A if ti % 2 == 0 else self.BG_ROW_B

            # 類別名稱
            _lbl(f, tab, row, 0, self.FG_WHITE, bg_r, FONT_D, width=9, padx=4)

            # P0~P4 子欄
            for pi, p in enumerate(PRIORITIES):
                c_start = 1 + pi * 4
                for ri, r in enumerate(RESULTS):
                    lb = tk.Label(f, text="—", fg=self.FG_GREY, bg=bg_r,
                                  font=FONT_D, width=3, anchor="center")
                    lb.grid(row=row, column=c_start + ri, **PAD)
                    self._cells[(tab, p, r)] = lb

            # Total / PASS / FAIL / Insufficient / 未下結果
            c_fixed = 1 + len(PRIORITIES) * 4
            for fi, key in enumerate(['total', 'pass', 'fail', 'insufficient', 'na']):
                fg = (self.FG_PASS   if key == 'pass'         else
                      self.FG_FAIL   if key == 'fail'         else
                      self.FG_INSUF  if key == 'insufficient' else
                      self.FG_NA     if key == 'na'           else
                      self.FG_WHITE)
                lb = tk.Label(f, text="—", fg=fg, bg=bg_r,
                              font=FONT_D, width=6, anchor="center")
                lb.grid(row=row, column=c_fixed + fi, **PAD)
                self._cells[(tab, 'fixed', key)] = lb

        # 讓所有欄等寬
        for c in range(100):
            f.columnconfigure(c, weight=1)

        # ★ 讓每個資料列平均分配垂直空間（撐滿視窗）
        total_rows = 3 + len(Config.TAB_NAMES)   # 2 header + 1 sep + N data
        for r in range(total_rows):
            f.rowconfigure(r, weight=1 if r >= 3 else 0, minsize=32 if r >= 3 else 0)

    # ── 更新數值 ──────────────────────────────────────────────────

    def refresh(self, *_):
        if not self._win or not self._win.winfo_exists():
            return

        stats = compute_stats()

        for tab in Config.TAB_NAMES:
            ts = stats[tab]

            # P0~P4 子欄
            for p in PRIORITIES:
                for r in RESULTS:
                    lb  = self._cells.get((tab, p, r))
                    val = ts[p][r]
                    if lb:
                        if val == 0:
                            lb.config(text="—", fg=self.FG_GREY)
                        else:
                            lb.config(text=str(val), fg=self.ICON_FG[r])

            # 固定欄
            for key in ['total', 'pass', 'fail', 'insufficient', 'na']:
                lb  = self._cells.get((tab, 'fixed', key))
                val = ts[key]
                if lb:
                    if val == 0:
                        lb.config(text="—", fg=self.FG_GREY)
                    else:
                        fg = (self.FG_PASS   if key == 'pass'         else
                              self.FG_FAIL   if key == 'fail'         else
                              self.FG_INSUF  if key == 'insufficient' else
                              self.FG_NA     if key == 'na'           else
                              self.FG_WHITE)
                        lb.config(text=str(val), fg=fg)

    def auto_refresh_if_enabled(self):
        """供外部（device_reader）在讀取設備完成後呼叫"""
        if self._auto_var and self._auto_var.get():
            if self._win and self._win.winfo_exists():
                self._win.after(200, self.refresh)


# ════════════════════════════════════════════════════════════════════
#  全域單例
# ════════════════════════════════════════════════════════════════════
stats_window = StatisticsWindow()
