"""gui_tabs.py - Tab 界面（搜尋列直接內嵌在設備列表頂部）"""
import tkinter as tk
from tkinter import ttk
from config import Config, app_state
from log_utils import log


# ════════════════════════════════════════════════════════════════════
#  延遲建立（lazy load）：設備太多時，只建目前在看的分頁，其餘待切換才建
# ════════════════════════════════════════════════════════════════════

def mark_tabs_pending(tabs):
    """把有資料的分頁標記為『待建』，顯示輕量提示而非整列設備。
    使用者切到該分頁時，build_tab_if_pending 會真正建立設備列。"""
    if not hasattr(app_state, '_pending_tabs'):
        app_state._pending_tabs = set()
    device_tabs = app_state.device_tabs
    for tn in tabs:
        devices = app_state.all_devices.get(tn, [])
        if tn not in device_tabs:
            continue
        # 清掉舊畫面
        for w in device_tabs[tn].winfo_children():
            w.destroy()
        _update_tab_title(tn, len(devices) if devices else 0)
        if devices:
            app_state._pending_tabs.add(tn)
            # 輕量提示（只有一個 Label，不建任何設備列/下拉）
            holder = tk.Frame(device_tabs[tn], bg="white")
            holder.pack(fill=tk.BOTH, expand=True)
            tk.Label(holder,
                     text=f"找到 {len(devices)} 個設備\n\n點此載入清單",
                     font=("Arial", 13), bg="white", fg="#1976D2",
                     cursor="hand2", justify="center").pack(expand=True)
            # 點提示即建立
            def _click(_e, t=tn):
                build_tab_if_pending(t)
            for ch in holder.winfo_children():
                ch.bind("<Button-1>", _click)
            holder.bind("<Button-1>", _click)
            if tn in app_state.device_count_labels:
                app_state.device_count_labels[tn].config(
                    text=f"找到 {len(devices)} 個設備（點分頁內容載入）")
        else:
            app_state._pending_tabs.discard(tn)
            if tn in app_state.device_count_labels:
                app_state.device_count_labels[tn].config(text="未找到設備")
            tk.Label(device_tabs[tn], text="❌ 未找到設備",
                     font=("Arial", 12), fg="#999").pack(pady=50)


def build_tab_if_pending(tab_name):
    """若該分頁仍是『待建』狀態，現在才真正建立設備列。已建則略過。"""
    pending = getattr(app_state, '_pending_tabs', set())
    if tab_name in pending:
        app_state._pending_tabs.discard(tab_name)
        update_device_list_in_tab(tab_name, app_state.all_devices.get(tab_name, []))


def sync_left_result_to_rows(value=None):
    """左側 Result 一改變 → 當前分頁右邊『所有台』的下拉跟著連動成同一個值。
    （連動只是先幫每台填好結果；實際送出仍由『打勾』決定，沒勾的不會下。）
    value 為 None 時自動讀取左側 combo_result 目前的值。"""
    try:
        if value is None:
            value = app_state.widgets['combo_result'].get()
    except Exception:
        return
    value = (value or '').strip()
    if not value:
        return  # 左側為空 → 不連動
    # 找目前正在看的分頁
    try:
        nb = app_state.main_notebook
        idx = nb.index(nb.select())
        cur = nb.tab(idx, "text").strip().split("(")[0].strip()
    except Exception:
        return
    rvars = getattr(app_state, 'device_result_vars', {}).get(cur, {})
    for v in rvars.values():
        try:
            v.set(value)
        except Exception:
            pass


RESULT_STYLES = {
    'pass':         {'bg': '#1b5e20', 'fg': '#a5d6a7', 'text': '[Pass]'},
    'conditional':  {'bg': '#1b5e20', 'fg': '#a5d6a7', 'text': '[Conditional]'},
    'fail':         {'bg': '#7f0000', 'fg': '#ef9a9a', 'text': '[Fail]'},
    'insufficient': {'bg': '#0d2e5a', 'fg': '#90caf9', 'text': '[Insuf]'},
    'waiting':      {'bg': '#37474f', 'fg': '#cfd8dc', 'text': '[Waiting]'},
    'na':           {'bg': '#4a3800', 'fg': '#ffe082', 'text': '[N/A]'},
}
PRIORITY_STYLES = {
    'P0': {'bg': '#b71c1c', 'fg': '#ffffff'},
    'P1': {'bg': '#e65100', 'fg': '#ffffff'},
    'P2': {'bg': '#1565c0', 'fg': '#ffffff'},
    'P3': {'bg': '#2e7d32', 'fg': '#ffffff'},
    'P4': {'bg': '#4a148c', 'fg': '#ffffff'},
}

# 「本次要下的結果」下拉選項；「—」代表不改（沿用左側全域 Result / 不送）
RESULT_CHOICES = ["—", "Pass", "Fail", "Conditional", "Insufficient", "NA", "Waiting"]

def _result_style(result):
    r = (result or '').strip().lower()
    if r in ('pass','p'):                  return RESULT_STYLES['pass']
    if r == 'conditional':                 return RESULT_STYLES['conditional']
    if r in ('fail','f'):                  return RESULT_STYLES['fail']
    if r in ('insufficient','insuf','i'):  return RESULT_STYLES['insufficient']
    if r == 'waiting':                     return RESULT_STYLES['waiting']
    return RESULT_STYLES['na']

def _priority_style(priority):
    p = (priority or '').strip().upper()
    p = f"P{p}" if p.isdigit() else p
    return PRIORITY_STYLES.get(p, {'bg': '#37474f', 'fg': '#ffffff'})

def _priority_display(priority):
    p = (priority or '').strip().upper()
    return f"P{p}" if p.isdigit() else (p if p else '—')

def _count_results(devices):
    c = {'pass':0,'fail':0,'insufficient':0,'na':0}
    for dev in devices:
        r = (dev.get('Result','') or '').strip().lower()
        if r in ('pass','conditional','p'):      c['pass'] += 1
        elif r in ('fail','f'):                  c['fail'] += 1
        elif r in ('insufficient','insuf','i'):  c['insufficient'] += 1
        else:                                    c['na'] += 1
    return c

def _update_tab_title(tab_name, count):
    nb = app_state.main_notebook
    if nb is None:
        return
    for i in range(nb.index("end")):
        base = nb.tab(i,"text").strip().split("(")[0].strip()
        if base == tab_name:
            nb.tab(i, text=f"  {tab_name}({count})  " if count>0 else f"  {tab_name}  ")
            break


def update_device_list_in_tab(tab_name, devices, keep_if_empty=False):
    """更新 Tab 設備列表（搜尋列直接內嵌）。

    ★ 虛擬捲動版：畫面上永遠只渲染「看得到的那一段」設備列（約 15~25 列），
      捲到哪建到哪、離開畫面就回收。如此一來不論有 200 或 2000 台，
      畫面上的 widget 數量都是固定的少量，徹底解決 Windows 上大量列捲動破圖/殘影。

    保留所有既有功能：勾選、全選、篩選、Result 點擊循環、Card FW、備註、executor 讀值。
    keep_if_empty=True：若新資料為空，且原本有設備，保留現有畫面不清空（reload 保護）。
    """
    device_tabs         = app_state.device_tabs
    device_checkboxes   = app_state.device_checkboxes
    device_count_labels = app_state.device_count_labels

    if tab_name not in device_tabs:
        try:
            if hasattr(app_state, 'create_tab'):
                app_state.root.after(0, lambda tn=tab_name: app_state.create_tab(tn))
                import time as _t; _t.sleep(0.15)
        except Exception:
            pass
        if tab_name not in device_tabs:
            return

    if not devices and keep_if_empty:
        existing = device_checkboxes.get(tab_name)
        if existing is not None and len(existing) > 0:
            log(f"  [保護] {tab_name}: reload 無資料，保留現有 {len(existing)} 個設備畫面")
            return

    # ── 重新載入前先清理上一輪殘留，避免長時間多次讀取累積記憶體/widget（洩漏）──
    # 0) 取消上一輪此 Tab 仍掛著的 after 重繪回呼（canvas 已銷毀則回呼無意義）
    try:
        pend = getattr(app_state, '_tab_render_after', {})
        aid = pend.get(tab_name)
        if aid:
            app_state.root.after_cancel(aid)
            pend[tab_name] = None
    except Exception:
        pass
    # 1) 解除全域滾輪綁定（舊 canvas 的 bind_all 會殘留在 root 上）
    try:
        app_state.root.unbind_all("<MouseWheel>")
        app_state.root.unbind_all("<Button-4>")
        app_state.root.unbind_all("<Button-5>")
    except Exception:
        pass
    # 2) 釋放此 Tab 上一輪的所有變數參照（讓 Tcl 端變數可被回收）
    try:
        for _d in (getattr(app_state, 'device_result_vars', {}).get(tab_name),
                   getattr(app_state, 'device_remark_vars', {}).get(tab_name)):
            if isinstance(_d, dict):
                _d.clear()
        if tab_name == "Card" and isinstance(getattr(app_state, 'card_fw_vars', None), dict):
            app_state.card_fw_vars.clear()
        old_cb = device_checkboxes.get(tab_name)
        if isinstance(old_cb, dict):
            old_cb.clear()
    except Exception:
        pass

    for w in device_tabs[tab_name].winfo_children():
        try:
            w.destroy()
        except Exception:
            pass

    _update_tab_title(tab_name, len(devices) if devices else 0)

    if not devices:
        if tab_name in device_count_labels:
            device_count_labels[tab_name].config(text="未找到設備")
        tk.Label(device_tabs[tab_name], text="❌ 未找到設備",
                 font=("Arial",12), fg="#999").pack(pady=50)
        return

    if tab_name in device_count_labels:
        device_count_labels[tab_name].config(text=f"找到 {len(devices)} 個設備")

    # ── per-tab 狀態：checkbox / result / remark / fw 的「值」全部先建好（輕量，無 widget）──
    # widget 之後才依可視範圍建立，但「值」一直存在 → 篩選/全選/executor 都讀得到。
    device_checkboxes[tab_name] = {}
    if not hasattr(app_state, 'device_result_vars'):
        app_state.device_result_vars = {}
    app_state.device_result_vars[tab_name] = {}
    if not hasattr(app_state, 'device_remark_vars'):
        app_state.device_remark_vars = {}
    app_state.device_remark_vars[tab_name] = {}
    if tab_name == "Card":
        app_state.card_fw_vars = {}

    # 每台設備的純資料（給篩選/重建 widget 用）
    meta = {}   # idx -> dict(priority, product_name, result, group_name)
    try:
        _global_res = app_state.widgets['combo_result'].get()
    except Exception:
        _global_res = ""
    _init_res = _global_res if _global_res in RESULT_CHOICES else "—"

    for idx, device in enumerate(devices):
        device_checkboxes[tab_name][idx] = tk.BooleanVar(value=False)
        rv = tk.StringVar(value=_init_res)
        app_state.device_result_vars[tab_name][idx] = rv
        # 備註 / FW 的值用普通 StringVar 預先持有（取消勾選也保留輸入內容）
        app_state.device_remark_vars[tab_name][idx] = tk.StringVar(value="")
        if tab_name == "Card":
            fw_backup = getattr(app_state, 'card_fw_backup', {})
            app_state.card_fw_vars[idx] = tk.StringVar(value=fw_backup.get(idx, ""))
        meta[idx] = {
            'priority':     (device.get('Priority','') or '').strip(),
            'product_name': (device.get('Product Name','') or '').strip() or 'N/A',
            'result':       (device.get('Result','') or '').strip(),
            'group_name':   (device.get('GroupName','') or '').strip(),
        }

    counts = _count_results(devices)

    # ① 資訊列
    info_bar = tk.Frame(device_tabs[tab_name], bg="#e3f2fd")
    info_bar.pack(fill=tk.X)
    tk.Label(info_bar,
             text=f"找到 {len(devices)} 個設備，請勾選要填寫的項目",
             font=("Arial",10,"bold"), bg="#e3f2fd", fg="#1976D2").pack(
                 side=tk.LEFT, padx=12, pady=7)
    sf = tk.Frame(info_bar, bg="#e3f2fd")
    sf.pack(side=tk.RIGHT, padx=10, pady=5)
    for key, label, sk in [
        ('pass','PASS','pass'),('fail','FAIL','fail'),
        ('insufficient','INSUF','insufficient'),('na','N/A','na')]:
        st = RESULT_STYLES[sk]; n = counts[key]
        chip = tk.Frame(sf, bg=st['bg'], padx=7, pady=2)
        chip.pack(side=tk.LEFT, padx=2)
        tk.Label(chip, text=f"{label} {n}",
                 bg=st['bg'], fg=st['fg'], font=("Arial",8,"bold")).pack()

    if tab_name == "Card":
        try:
            from card_slot_manager import card_slot_manager
            has_cfg = card_slot_manager.has_config()
            cfg_cnt = len(card_slot_manager.get_config())
            btn_txt = f"🔧 Slot設定 ({cfg_cnt}列)" if has_cfg else "🔧 Slot設定"
            tk.Button(info_bar, text=btn_txt,
                      command=card_slot_manager.open,
                      bg="#5C6BC0" if has_cfg else "#78909C",
                      fg="white", font=("Arial", 8, "bold"),
                      relief=tk.FLAT, padx=8, pady=3, cursor="hand2").pack(
                          side=tk.LEFT, padx=(8, 0), pady=5)
        except Exception:
            pass

    # ② 搜尋列
    sbar = tk.Frame(device_tabs[tab_name], bg="#f0f0f0", pady=2)
    sbar.pack(fill=tk.X)
    tk.Label(sbar, text="🔍", font=("Arial",11), bg="#f0f0f0", fg="#555").pack(
        side=tk.LEFT, padx=(10,2), pady=4)
    search_var = tk.StringVar()
    search_entry = tk.Entry(sbar, textvariable=search_var,
                            font=("Arial",10), relief=tk.SOLID, bd=1,
                            bg="white", fg="#212121", insertbackground="#212121")
    search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, pady=4, padx=2, ipady=3)

    def _clear():
        search_var.set("")
        search_entry.focus_set()
    tk.Button(sbar, text="✕", command=_clear, bg="#f0f0f0", fg="#888",
              font=("Arial",10), relief=tk.FLAT, bd=0, cursor="hand2",
              padx=4).pack(side=tk.LEFT, pady=4)

    tk.Label(sbar, text="Priority:", font=("Arial",8), bg="#f0f0f0", fg="#555").pack(
        side=tk.LEFT, padx=(8,2))
    filter_pri = tk.StringVar(value="全部")
    cb_pri = ttk.Combobox(sbar, textvariable=filter_pri,
                          values=["全部","P0","P1","P2","P3","P4"],
                          width=5, font=("Arial",8), state="readonly")
    cb_pri.pack(side=tk.LEFT, pady=4, padx=2)

    tk.Label(sbar, text="Result:", font=("Arial",8), bg="#f0f0f0", fg="#555").pack(
        side=tk.LEFT, padx=(6,2))
    filter_res = tk.StringVar(value="全部")
    cb_res = ttk.Combobox(sbar, textvariable=filter_res,
                          values=["全部","Pass","Fail","Conditional","Insufficient","N/A","Waiting"],
                          width=10, font=("Arial",8), state="readonly")
    cb_res.pack(side=tk.LEFT, pady=4, padx=2)

    match_var = tk.StringVar(value="")
    tk.Label(sbar, textvariable=match_var,
             bg="#f0f0f0", fg="#888", font=("Arial",8)).pack(side=tk.LEFT, padx=8)

    # ③ 全選列
    all_var = tk.BooleanVar(value=False)
    all_frame = tk.Frame(device_tabs[tab_name], bg="#f0f4f8", relief=tk.RAISED, borderwidth=1)
    all_frame.pack(fill=tk.X, padx=5, pady=(5,2))

    def toggle_all():
        # 對「目前篩選後可見」的所有設備一次設定（即使該列 widget 沒建出來，值照樣設）
        val = all_var.get()
        for idx in _filtered:
            device_checkboxes[tab_name][idx].set(val)
    tk.Checkbutton(all_frame, text="全選 / 取消全選",
                   variable=all_var, command=toggle_all,
                   bg="#f0f4f8", font=("Arial",10,"bold"),
                   fg="#1976D2").pack(anchor="w", padx=10, pady=6)

    # ④ 設備列表 Canvas（虛擬捲動）
    lc = tk.Frame(device_tabs[tab_name], bg="white")
    lc.pack(fill=tk.BOTH, expand=True)
    canvas = tk.Canvas(lc, bg="white", highlightthickness=0)
    scrollbar = ttk.Scrollbar(lc, orient="vertical", command=canvas.yview)
    # viewport：固定高度容器，內含 top spacer + 可視列區 + bottom spacer
    viewport = tk.Frame(canvas, bg="white")
    cwin = canvas.create_window((0,0), window=viewport, anchor="nw")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.bind("<Configure>", lambda e: canvas.itemconfig(cwin, width=e.width))
    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    ROW_H = 34          # 每列估計高度(px)，用來算 spacer 與可視範圍
    OVERSCAN = 6        # 可視範圍上下各多建幾列，捲動時較平滑

    _filtered = list(range(len(devices)))   # 篩選後要顯示的 idx（順序即顯示順序）
    _built = {}          # 目前畫面上實際存在的列 widget： idx -> frame
    _state = {'first': -1, 'last': -1}       # 目前已建的可視範圍（_filtered 的位置）

    top_spacer = tk.Frame(viewport, bg="white")
    rows_holder = tk.Frame(viewport, bg="white")
    bottom_spacer = tk.Frame(viewport, bg="white")
    top_spacer.pack(fill=tk.X)
    rows_holder.pack(fill=tk.X)
    bottom_spacer.pack(fill=tk.X)

    def _build_row(idx, display_pos):
        """實際建立第 idx 台設備的列 widget（display_pos 用來決定斑馬底色）。"""
        m = meta[idx]
        row_bg = "white" if display_pos % 2 == 0 else "#f8f9fa"
        rst = _result_style(m['result'])
        pst = _priority_style(m['priority'])
        p_d = _priority_display(m['priority'])
        var = device_checkboxes[tab_name][idx]

        row = tk.Frame(rows_holder, bg=row_bg, relief=tk.GROOVE, borderwidth=1)
        row.pack(fill=tk.X, padx=5, pady=1)

        cb = tk.Checkbutton(row, variable=var, bg=row_bg,
                            activebackground=row_bg, relief=tk.FLAT)
        cb.pack(side=tk.LEFT, padx=(8,2), pady=5)
        tk.Label(row, text=f"[{idx+1}]", bg=row_bg, fg="#888",
                 font=("Arial",8)).pack(side=tk.LEFT, padx=(0,4))
        pri_chip = tk.Frame(row, bg=pst['bg'], padx=6, pady=2)
        pri_chip.pack(side=tk.LEFT, padx=(0,6), pady=4)
        tk.Label(pri_chip, text=p_d, bg=pst['bg'], fg=pst['fg'],
                 font=("Consolas",8,"bold")).pack()
        name_lbl = tk.Label(row, text=m['product_name'], bg=row_bg, fg="#212121",
                            font=("Consolas",9), anchor="w", width=38)
        name_lbl.pack(side=tk.LEFT, padx=(4,2), pady=3)
        gn_lbl = tk.Label(row, text=(f"[{m['group_name']}]" if m['group_name'] else ""),
                          bg=row_bg, fg="#1565c0", font=("Consolas",9), anchor="w", width=18)
        gn_lbl.pack(side=tk.LEFT, padx=(0,4), pady=3)
        tk.Frame(row, bg=row_bg).pack(side=tk.LEFT, fill=tk.X, expand=True)

        # Result 下拉選單（值存在 device_result_vars，widget 重建時讀回）
        # 因虛擬捲動，畫面同時只有 ~25 個 Combobox，不會回到當初幾百個的卡頓。
        res_var = app_state.device_result_vars[tab_name][idx]
        res_combo = ttk.Combobox(row, textvariable=res_var, state="readonly",
                                 width=13, font=("Arial",9,"bold"),
                                 values=RESULT_CHOICES)
        res_combo.pack(side=tk.RIGHT, padx=(4,10), pady=3)
        # 別名供下方排除點列勾選用（沿用 res_lbl 名稱，減少改動）
        res_lbl = res_combo
        _tr = None

        tk.Label(row, text=rst['text'], bg=rst['bg'], fg=rst['fg'],
                 font=("Arial",8), padx=5, pady=2, width=6).pack(
                     side=tk.RIGHT, padx=(0,4), pady=4)

        # Card FW 輸入框（綁回該台的 fw StringVar）
        if tab_name == "Card":
            fw_frame = tk.Frame(row, bg=row_bg)
            fw_frame.pack(side=tk.RIGHT, padx=(0,4), pady=3)
            tk.Label(fw_frame, text="FW:", bg=row_bg, fg="#555",
                     font=("Arial",8)).pack(side=tk.LEFT, padx=(0,2))
            fv = app_state.card_fw_vars[idx]
            tk.Entry(fw_frame, textvariable=fv, width=14, font=("Arial",9),
                     relief=tk.SOLID, bd=1, bg="white", fg="#212121").pack(
                         side=tk.LEFT, ipady=2)

        # 備註輸入框（綁回該台的 remark StringVar）
        remark_frame = tk.Frame(row, bg=row_bg)
        remark_frame.pack(side=tk.RIGHT, padx=(0,4), pady=3)
        _rw = 12 if tab_name == "Card" else 18
        tk.Label(remark_frame, text="備註:", bg=row_bg, fg="#555",
                 font=("Arial",8)).pack(side=tk.LEFT, padx=(0,2))
        rmv = app_state.device_remark_vars[tab_name][idx]
        tk.Entry(remark_frame, textvariable=rmv, width=_rw, font=("Arial",9),
                 relief=tk.SOLID, bd=1, bg="white", fg="#212121").pack(
                     side=tk.LEFT, ipady=2)

        # 點整列空白處可勾選（排除 checkbox / 輸入框 / Result 循環 Label）
        def _row_click(e, v=var, c=cb, rl=res_lbl):
            w = e.widget
            if w is c or w is rl or isinstance(w, (tk.Entry, ttk.Combobox)):
                return
            v.set(not v.get())
        row.bind("<Button-1>", _row_click)
        for child in row.winfo_children():
            if isinstance(child, tk.Label) and child is not res_lbl:
                child.bind("<Button-1>", _row_click)

        # 記住 trace，回收列時移除，避免殘留 callback
        row._res_var = res_var
        row._res_trace = _tr
        return row

    def _clear_built():
        for idx, row in list(_built.items()):
            try:
                if getattr(row, '_res_trace', None) is not None:
                    row._res_var.trace_remove("write", row._res_trace)
            except Exception:
                pass
            try:
                row.destroy()
            except Exception:
                pass
        _built.clear()
        _state['first'] = _state['last'] = -1

    def _render_visible():
        """依目前捲動位置，只建可視範圍(+overscan)的列，其餘用 spacer 撐高度。"""
        # 防護：若此 canvas 已因重新載入而被銷毀，直接放棄（避免 TclError）
        try:
            if not canvas.winfo_exists():
                return
        except Exception:
            return
        total = len(_filtered)
        if total == 0:
            _clear_built()
            top_spacer.configure(height=1)
            bottom_spacer.configure(height=1)
            canvas.configure(scrollregion=(0,0,0,1))
            return

        view_h = canvas.winfo_height() or 400
        # 目前捲到的 y（px）
        try:
            y_top = canvas.canvasy(0)
        except Exception:
            y_top = 0
        first = max(0, int(y_top // ROW_H) - OVERSCAN)
        visible_cnt = int(view_h // ROW_H) + OVERSCAN * 2 + 2
        last = min(total, first + visible_cnt)

        # 範圍沒變就不重建（避免捲一點點就狂重畫）
        if first == _state['first'] and last == _state['last']:
            return

        _clear_built()
        # 上方 spacer 撐出 first 列的高度
        top_spacer.configure(height=max(1, first * ROW_H))
        bottom_spacer.configure(height=max(1, (total - last) * ROW_H))

        for pos in range(first, last):
            idx = _filtered[pos]
            row = _build_row(idx, pos)
            _built[idx] = row

        _state['first'] = first
        _state['last'] = last

        viewport.update_idletasks()
        # scrollregion = 全部列的總高（含未建出來的，用 spacer 模擬）
        total_h = total * ROW_H
        canvas.configure(scrollregion=(0, 0, 0, total_h))

    # 捲動：先讓 canvas 捲，再(防抖)重算可視列
    if not hasattr(app_state, '_tab_render_after'):
        app_state._tab_render_after = {}
    _after = {'id': None}
    def _schedule_render():
        if _after['id']:
            try: canvas.after_cancel(_after['id'])
            except Exception: pass
        _after['id'] = canvas.after(16, _render_visible)
        app_state._tab_render_after[tab_name] = _after['id']

    def _yview(*args):
        canvas.yview(*args)
        _schedule_render()
    scrollbar.configure(command=_yview)

    def _mw(ev):
        if ev.delta:
            canvas.yview_scroll(int(-1*(ev.delta/120)), "units")
        elif ev.num == 4: canvas.yview_scroll(-1, "units")
        elif ev.num == 5: canvas.yview_scroll( 1, "units")
        _schedule_render()

    def _wheel_on(_e=None):
        canvas.bind_all("<MouseWheel>", _mw)
        canvas.bind_all("<Button-4>",   _mw)
        canvas.bind_all("<Button-5>",   _mw)
    def _wheel_off(_e=None):
        canvas.unbind_all("<MouseWheel>")
        canvas.unbind_all("<Button-4>")
        canvas.unbind_all("<Button-5>")
    lc.bind("<Enter>", _wheel_on)
    lc.bind("<Leave>", _wheel_off)
    canvas.bind("<MouseWheel>", _mw)
    canvas.bind("<Button-4>",   _mw)
    canvas.bind("<Button-5>",   _mw)
    canvas.bind("<Configure>", lambda e: (canvas.itemconfig(cwin, width=e.width),
                                          _schedule_render()))

    # ⑤ 篩選
    _after_id = [None]

    def _apply_filter(*_):
        keyword = search_var.get().strip().lower()
        pri_f   = filter_pri.get()
        res_f   = filter_res.get()
        nonlocal_filtered = []
        for idx in range(len(devices)):
            m = meta[idx]
            show = True
            if pri_f != "全部":
                pn = m['priority'].upper()
                pn = f"P{pn}" if pn.isdigit() else pn
                if pn != pri_f:
                    show = False
            if show and res_f != "全部":
                rl = m['result'].lower()
                if res_f.lower() == 'n/a':
                    if rl not in ('n/a','na',''):
                        show = False
                elif res_f.lower() not in rl:
                    show = False
            if show and keyword:
                s = f"{m['product_name']} {m['priority']} {m['result']}".lower()
                if not all(k in s for k in keyword.split()):
                    show = False
            if show:
                nonlocal_filtered.append(idx)

        _filtered[:] = nonlocal_filtered
        if keyword or pri_f != "全部" or res_f != "全部":
            match_var.set(f"共 {len(_filtered)} 筆")
        else:
            match_var.set("")
        # 篩選後回到頂端並重建可視列
        try:
            canvas.yview_moveto(0)
        except Exception:
            pass
        _state['first'] = _state['last'] = -1   # 強制重建
        _render_visible()

    def _on_change(*_):
        if _after_id[0]:
            try: device_tabs[tab_name].after_cancel(_after_id[0])
            except Exception: pass
        _after_id[0] = device_tabs[tab_name].after(200, _apply_filter)

    search_var.trace_add("write", _on_change)
    cb_pri.bind("<<ComboboxSelected>>", _apply_filter)
    cb_res.bind("<<ComboboxSelected>>", _apply_filter)
    search_entry.bind("<Return>", _apply_filter)

    # ⑥ 供 Ctrl+F 聚焦
    if not hasattr(app_state, 'tab_search_entries'):
        app_state.tab_search_entries = {}
    app_state.tab_search_entries[tab_name] = search_entry

    # 首次渲染（等版面尺寸確定後算可視範圍）
    app_state._tab_render_after[tab_name] = canvas.after(30, _render_visible)

    log(f"✓ {tab_name} 設備列表已更新（虛擬捲動，共 {len(devices)} 台）")


def focus_current_tab_search(*_):
    """Ctrl+F：聚焦目前 Tab 的搜尋欄"""
    nb = app_state.main_notebook
    if nb is None:
        return
    try:
        idx  = nb.index(nb.select())
        name = nb.tab(idx,"text").strip().split("(")[0].strip()
        entries = getattr(app_state,'tab_search_entries',{})
        entry   = entries.get(name)
        if entry and entry.winfo_exists():
            entry.focus_set()
            entry.select_range(0, tk.END)
    except Exception:
        pass


def get_selected_devices_for_tab(tab_name):
    device_checkboxes = app_state.device_checkboxes
    all_devices       = app_state.all_devices
    if tab_name not in device_checkboxes or tab_name not in all_devices:
        return []
    return [
        all_devices[tab_name][idx]
        for idx, var in device_checkboxes[tab_name].items()
        if var.get() and idx < len(all_devices[tab_name])
    ]
