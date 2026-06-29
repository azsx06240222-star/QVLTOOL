"""main.py - 完整 GUI 建立與啟動（完整對應原版 QVL_Test_Tool__2_.py）"""
import tkinter as tk
from tkinter import ttk, messagebox

from config import Config, app_state
from log_utils import log, start_log_console, close_log_file
from settings_manager import save_settings, auto_load_settings
from device_reader import read_devices_api, read_devices, reload_devices
from executor import execute_fill_wrapper
from gui_tabs import update_device_list_in_tab, focus_current_tab_search
from statistics_window import stats_window


# ── 建立 GUI ──────────────────────────────────────────────────────────────────

def build_gui():
    root = tk.Tk()
    root.title("QVL 自動填寫工具 - 順序填寫版")

    # 視窗 / 工作列圖示（一般執行與打包成 EXE 都能找到圖示檔）
    try:
        import sys, os
        _base = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))
        _ico = os.path.join(_base, "app_icon.ico")
        if os.path.exists(_ico):
            root.iconbitmap(_ico)
    except Exception:
        pass

    # 動態視窗大小（最大不超過螢幕 90%）
    _sw   = root.winfo_screenwidth()
    _sh   = root.winfo_screenheight()
    _win_w = min(1400, int(_sw * 0.92))
    _win_h = min(900,  int(_sh * 0.92))
    root.geometry(f"{_win_w}x{_win_h}")
    root.minsize(900, 600)
    root.configure(bg="#f5f5f5")

    # 設置主題樣式
    style = ttk.Style()
    style.theme_use('clam')
    style.configure('TNotebook', background='#f5f5f5')
    style.configure('TNotebook.Tab', padding=[20, 10], font=('Arial', 10, 'bold'))
    style.map('TNotebook.Tab',
              background=[('selected', '#2196F3'), ('!selected', '#e0e0e0')],
              foreground=[('selected', 'white'),   ('!selected', '#666')])

    # ── 標題欄 ──
    title_frame = tk.Frame(root, bg="#2196F3", height=36)
    title_frame.pack(fill=tk.X)
    title_frame.pack_propagate(False)
    tk.Label(title_frame, text="🔧 QVL 自動填寫工具 - 順序填寫版",
             font=("Arial", 12, "bold"), bg="#2196F3", fg="white").pack(
                 side=tk.LEFT, padx=12, pady=6)
    tk.Label(title_frame, text="按順序填寫每個設備 | 自動化測試工具",
             font=("Arial", 8), bg="#2196F3", fg="#E3F2FD").pack(side=tk.LEFT, padx=6)

    # ── 狀態欄 ──
    status_frame = tk.Frame(root, bg="#e3f2fd", height=24)
    status_frame.pack(fill=tk.X)
    status_frame.pack_propagate(False)
    status_label = tk.Label(status_frame, text="就緒", font=("Arial", 9),
                             bg="#e3f2fd", fg="#1976D2", anchor="w", padx=15)
    status_label.pack(fill=tk.BOTH, expand=True)

    # -- 進度條 --
    progress_bar = ttk.Progressbar(root, orient="horizontal", mode="determinate")
    progress_bar.pack(fill=tk.X, padx=15, pady=2)


    # ── 主容器 ──
    main_container = tk.Frame(root, bg="#f5f5f5")
    main_container.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

    # ── 左側控制面板（加入捲軸）──
    left_panel = tk.Frame(main_container, bg="white",
                          relief=tk.RAISED, borderwidth=1, width=390)
    left_panel.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
    left_panel.pack_propagate(False)

    _left_canvas = tk.Canvas(left_panel, bg="white", highlightthickness=0)
    _left_vsb    = ttk.Scrollbar(left_panel, orient="vertical", command=_left_canvas.yview)
    _left_canvas.configure(yscrollcommand=_left_vsb.set)
    _left_vsb.pack(side=tk.RIGHT, fill=tk.Y)
    _left_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    left_scrollable = tk.Frame(_left_canvas, bg="white")
    left_scrollable.columnconfigure(1, weight=1)
    _left_canvas_window = _left_canvas.create_window(
        (0, 0), window=left_scrollable, anchor="nw")

    def _on_left_frame_configure(event):
        _left_canvas.configure(scrollregion=_left_canvas.bbox("all"))
    def _on_left_canvas_configure(event):
        _left_canvas.itemconfig(_left_canvas_window, width=event.width)
    left_scrollable.bind("<Configure>", _on_left_frame_configure)
    _left_canvas.bind("<Configure>", _on_left_canvas_configure)

    def _on_left_mousewheel(event):
        if event.delta:
            _left_canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        elif event.num == 4:
            _left_canvas.yview_scroll(-1, "units")
        elif event.num == 5:
            _left_canvas.yview_scroll(1, "units")
    _left_canvas.bind_all("<MouseWheel>", _on_left_mousewheel)
    _left_canvas.bind_all("<Button-4>",   _on_left_mousewheel)
    _left_canvas.bind_all("<Button-5>",   _on_left_mousewheel)

    # ── 左側表單 helper functions ──
    def create_section(parent, title, row):
        frame = tk.Frame(parent, bg="#2196F3")
        frame.grid(row=row, column=0, columnspan=2, sticky="ew", pady=(6, 2), padx=5)
        tk.Label(frame, text=title, font=("Arial", 9, "bold"),
                 bg="#2196F3", fg="white", anchor="w", padx=8, pady=2).pack(fill=tk.X)

    def create_input(parent, label_text, row, show=None, width=22):
        tk.Label(parent, text=label_text, font=("Arial", 9),
                 bg="white", anchor="e").grid(
                     row=row, column=0, padx=(8, 3), pady=2, sticky="e")
        entry = tk.Entry(parent, width=width, font=("Arial", 9), show=show)
        entry.grid(row=row, column=1, padx=(3, 8), pady=2, sticky="ew")
        return entry

    # ── 登入資訊 ──
    create_section(left_scrollable, "🔐 登入資訊", 0)
    entry_account  = create_input(left_scrollable, "帳號:", 1)
    entry_password = create_input(left_scrollable, "密碼:", 2, show="*")

    # ── 搜尋條件 ──
    create_section(left_scrollable, "🔍 搜尋條件", 3)

    tk.Label(left_scrollable, text="搜尋類型:", font=("Arial", 9),
             bg="white", anchor="e").grid(row=4, column=0, padx=(8, 3), pady=2, sticky="e")
    search_type_frame = tk.Frame(left_scrollable, bg="white")
    search_type_frame.grid(row=4, column=1, padx=(3, 8), pady=2, sticky="w")
    var_search_type = tk.StringVar(value="both")

    entry_mb_name     = create_input(left_scrollable, "主機板(MB):", 5)
    entry_system_name = create_input(left_scrollable, "系統(System):", 6)

    def _on_search_type_change():
        st = var_search_type.get()
        if st == "mb":
            entry_mb_name.config(state=tk.NORMAL)
            entry_system_name.delete(0, tk.END)
            entry_system_name.config(state=tk.DISABLED)
            entry_mb_name.focus_set()
        elif st == "system":
            entry_system_name.config(state=tk.NORMAL)
            entry_mb_name.delete(0, tk.END)
            entry_mb_name.config(state=tk.DISABLED)
            entry_system_name.focus_set()
        else:
            entry_mb_name.config(state=tk.NORMAL)
            entry_system_name.config(state=tk.NORMAL)

    rb_mb   = tk.Radiobutton(search_type_frame, text="主機(MB)",     variable=var_search_type,
                              value="mb",     bg="white", font=("Arial", 9),
                              command=lambda: _on_search_type_change())
    rb_sys  = tk.Radiobutton(search_type_frame, text="系統(System)", variable=var_search_type,
                              value="system", bg="white", font=("Arial", 9),
                              command=lambda: _on_search_type_change())
    rb_both = tk.Radiobutton(search_type_frame, text="兩者",         variable=var_search_type,
                              value="both",   bg="white", font=("Arial", 9),
                              command=lambda: _on_search_type_change())
    rb_mb.pack(side=tk.LEFT)
    rb_sys.pack(side=tk.LEFT)
    rb_both.pack(side=tk.LEFT)

    # ── 測試資訊 ──
    create_section(left_scrollable, "📝 測試資訊", 7)
    entry_bios      = create_input(left_scrollable, "BIOS版本:", 8)
    entry_os        = create_input(left_scrollable, "OS版本:",   9)
    entry_bmc       = create_input(left_scrollable, "BMC版本:",  10)
    entry_test_tool = create_input(left_scrollable, "測試工具:", 11)
    entry_firmware  = create_input(left_scrollable, "韌體FW:",   12)
    entry_driver    = create_input(left_scrollable, "Driver:",   13)

    # ── Stage / Result ──
    tk.Label(left_scrollable, text="Stage:", font=("Arial", 9),
             bg="white", anchor="e").grid(row=14, column=0, padx=(8, 3), pady=2, sticky="e")
    combo_stage = ttk.Combobox(left_scrollable, width=20, font=("Arial", 9),
                               values=["DVT", "PVT", "Regression"])
    combo_stage.grid(row=14, column=1, padx=(3, 8), pady=2, sticky="ew")

    tk.Label(left_scrollable, text="Result:", font=("Arial", 9),
             bg="white", anchor="e").grid(row=15, column=0, padx=(8, 3), pady=2, sticky="e")
    combo_result = ttk.Combobox(left_scrollable, width=20, font=("Arial", 9),
                                values=["Pass", "Fail", "Conditional", "Insufficient", "NA", "Waiting"])
    combo_result.grid(row=15, column=1, padx=(3, 8), pady=2, sticky="ew")

    # 左側 Result 一改 → 當前分頁右邊所有台的下拉跟著連動（沒打勾仍不會送）
    def _on_left_result_changed(_e=None):
        try:
            from gui_tabs import sync_left_result_to_rows
            sync_left_result_to_rows()
        except Exception:
            pass
    combo_result.bind("<<ComboboxSelected>>", _on_left_result_changed)
    combo_result.bind("<KeyRelease>", _on_left_result_changed)

    # ── 燒錄項目（2 欄排列）──
    create_section(left_scrollable, "🔥 燒錄項目", 16)
    burn_frame = tk.Frame(left_scrollable, bg="white")
    burn_frame.grid(row=17, column=0, columnspan=2, sticky="ew", padx=8, pady=2)

    var_stress      = tk.BooleanVar()
    var_bios_info   = tk.BooleanVar()
    var_post_info   = tk.BooleanVar()
    var_webui_info  = tk.BooleanVar()
    var_system_info = tk.BooleanVar()
    var_hdd_led     = tk.BooleanVar()

    tk.Checkbutton(burn_frame, text="Stress 30min",         variable=var_stress,
                   bg="white", font=("Arial", 8)).grid(row=0, column=0, sticky="w", padx=3)
    tk.Checkbutton(burn_frame, text="BIOS info",            variable=var_bios_info,
                   bg="white", font=("Arial", 8)).grid(row=0, column=1, sticky="w", padx=3)
    tk.Checkbutton(burn_frame, text="POST info",            variable=var_post_info,
                   bg="white", font=("Arial", 8)).grid(row=1, column=0, sticky="w", padx=3)
    tk.Checkbutton(burn_frame, text="WebUI info",           variable=var_webui_info,
                   bg="white", font=("Arial", 8)).grid(row=1, column=1, sticky="w", padx=3)
    tk.Checkbutton(burn_frame, text="System info under OS", variable=var_system_info,
                   bg="white", font=("Arial", 8)).grid(row=2, column=0, sticky="w", padx=3)
    tk.Checkbutton(burn_frame, text="HDD LED",              variable=var_hdd_led,
                   bg="white", font=("Arial", 8)).grid(row=2, column=1, sticky="w", padx=3)

    # ── 按鈕區（儲存）──
    btn_row = tk.Frame(left_scrollable, bg="white")
    btn_row.grid(row=18, column=0, columnspan=2, pady=(8, 3))

    btn_save = tk.Button(btn_row, text="💾 儲存設定", command=save_settings,
                         bg="#4CAF50", fg="white", font=("Arial", 9, "bold"),
                         padx=10, pady=4, relief=tk.RAISED, borderwidth=2, cursor="hand2")
    btn_save.grid(row=0, column=0, padx=4)

    # ── 主要操作按鈕（並排）──
    action_frame = tk.Frame(left_scrollable, bg="white")
    action_frame.grid(row=19, column=0, columnspan=2, pady=(3, 5))

    btn_read = tk.Button(action_frame, text="📥 讀取設備", command=read_devices_api,
                         bg="#2196F3", fg="white", font=("Arial", 10, "bold"),
                         padx=12, pady=6, relief=tk.RAISED, borderwidth=2, cursor="hand2")
    btn_read.grid(row=0, column=0, padx=4)

    btn_submit = tk.Button(action_frame, text="🚀 開始執行", command=execute_fill_wrapper,
                           bg="#FF5722", fg="white", font=("Arial", 10, "bold"),
                           padx=12, pady=6, relief=tk.RAISED, borderwidth=2, cursor="hand2",
                           state=tk.DISABLED)
    btn_submit.grid(row=0, column=1, padx=4)

    # ── 右側 Tab 區域 ──
    right_panel = tk.Frame(main_container, bg="white", relief=tk.RAISED, borderwidth=1)
    right_panel.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

    info_label = tk.Label(right_panel,
        text="💡 填寫左側資訊後點擊「讀取設備」→ 勾選設備 → 點擊「開始執行」自動填寫",
        font=("Arial", 8), bg="#fff3cd", fg="#856404",
        relief=tk.SOLID, borderwidth=1, padx=8, pady=3, wraplength=900, justify="left")
    info_label.pack(fill=tk.X, padx=8, pady=(4, 2))

    # Tab 列與 Reload 按鈕並排
    notebook_bar = tk.Frame(right_panel, bg="white")
    notebook_bar.pack(fill=tk.X, padx=10, pady=(0, 0))

    btn_reload = tk.Button(notebook_bar, text="🔄 Reload",
                           command=reload_devices,
                           bg="#FF9800", fg="white", font=("Arial", 9, "bold"),
                           padx=10, pady=4, relief=tk.RAISED, borderwidth=2, cursor="hand2")
    btn_reload.pack(side=tk.RIGHT, padx=(0, 0), pady=4)

    btn_stats = tk.Button(notebook_bar, text="📊 統計總覽",
                          command=stats_window.open,
                          bg="#5C6BC0", fg="white", font=("Arial", 9, "bold"),
                          padx=10, pady=4, relief=tk.RAISED, borderwidth=2, cursor="hand2")
    btn_stats.pack(side=tk.RIGHT, padx=(0, 4), pady=4)

    # 創建 Notebook
    main_notebook = ttk.Notebook(right_panel)
    main_notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

    def _create_tab(tab_name):
        """動態建立一個新 Tab（用於 API 回傳但不在 TAB_NAMES 的類別，如 LAN）"""
        if tab_name in app_state.device_tabs:
            return  # 已存在
        tab_container = tk.Frame(main_notebook, bg="white")
        main_notebook.add(tab_container, text=f"  {tab_name}  ")
        top_bar = tk.Frame(tab_container, bg="#f5f5f5", height=40)
        top_bar.pack(fill=tk.X)
        top_bar.pack_propagate(False)
        count_label = tk.Label(top_bar, text="未載入設備",
                               font=("Arial", 10), bg="#f5f5f5", fg="#666")
        count_label.pack(side=tk.LEFT, padx=10, pady=8)
        app_state.device_count_labels[tab_name] = count_label
        device_frame = tk.Frame(tab_container, bg="white")
        device_frame.pack(fill=tk.BOTH, expand=True)
        tk.Label(device_frame,
                 text=f"請先點擊左側「讀取設備」載入 {tab_name} 設備列表",
                 font=("Arial", 12), bg="white", fg="#999").pack(pady=50)
        app_state.device_tabs[tab_name] = device_frame

    app_state.create_tab = _create_tab  # 供 device_reader / gui_tabs 呼叫

    # 為每個 Tab 創建頁面
    for tab_name in Config.TAB_NAMES:
        tab_container = tk.Frame(main_notebook, bg="white")
        main_notebook.add(tab_container, text=f"  {tab_name}  ")

        top_bar = tk.Frame(tab_container, bg="#f5f5f5", height=40)
        top_bar.pack(fill=tk.X)
        top_bar.pack_propagate(False)

        count_label = tk.Label(top_bar, text="未載入設備",
                               font=("Arial", 10), bg="#f5f5f5", fg="#666")
        count_label.pack(side=tk.LEFT, padx=10, pady=8)
        app_state.device_count_labels[tab_name] = count_label

        device_frame = tk.Frame(tab_container, bg="white")
        device_frame.pack(fill=tk.BOTH, expand=True)
        tk.Label(device_frame,
                 text=f"請先點擊左側「讀取設備」載入 {tab_name} 設備列表",
                 font=("Arial", 12), bg="white", fg="#999").pack(pady=50)
        app_state.device_tabs[tab_name] = device_frame

    # ── 每分頁測試資訊記憶（OS版本/測試工具/燒錄項目）──
    # app_state.tab_field_values[tab] = {os_version, test_tool, burn:{...}}
    if not hasattr(app_state, 'tab_field_values'):
        app_state.tab_field_values = {}
    # 記住目前顯示的是哪個分頁，切換時才知道要把現值存回哪裡
    app_state._current_field_tab = [None]

    def _collect_current_fields():
        """讀取左側 OS/測試工具/燒錄目前的值"""
        return {
            "os_version": entry_os.get(),
            "test_tool":  entry_test_tool.get(),
            "burn": {
                "stress":      var_stress.get(),
                "bios_info":   var_bios_info.get(),
                "post_info":   var_post_info.get(),
                "webui_info":  var_webui_info.get(),
                "system_info": var_system_info.get(),
                "hdd_led":     var_hdd_led.get(),
            },
        }

    def _apply_fields(vals):
        """把一組值套回左側 OS/測試工具/燒錄"""
        entry_os.delete(0, tk.END);        entry_os.insert(0, vals.get("os_version", ""))
        entry_test_tool.delete(0, tk.END); entry_test_tool.insert(0, vals.get("test_tool", ""))
        b = vals.get("burn", {})
        var_stress.set(b.get("stress", False))
        var_bios_info.set(b.get("bios_info", False))
        var_post_info.set(b.get("post_info", False))
        var_webui_info.set(b.get("webui_info", False))
        var_system_info.set(b.get("system_info", False))
        var_hdd_led.set(b.get("hdd_led", False))

    def _save_current_tab_fields():
        """把目前左側欄位的值，存回目前所在分頁的記憶"""
        cur = app_state._current_field_tab[0]
        if cur is not None:
            app_state.tab_field_values[cur] = _collect_current_fields()

    def _load_tab_fields(tab_name):
        """載入某分頁的欄位值到左側。
        - 該分頁已有自己的記憶 → 套用它的值
        - 該分頁尚無記憶（還沒填過）→ 清空，讓使用者看到空白、知道要重新填
          （避免殘留前一個分頁的值造成混淆）"""
        if tab_name in app_state.tab_field_values:
            _apply_fields(app_state.tab_field_values[tab_name])
        else:
            _apply_fields({"os_version": "", "test_tool": "", "burn": {}})
        app_state._current_field_tab[0] = tab_name

    app_state.save_current_tab_fields = _save_current_tab_fields
    app_state.collect_current_fields  = _collect_current_fields

    # ── Tab 切換時：Card Tab → 反灰韌體FW；其他 Tab → 恢復 ──
    def _on_tab_changed(event=None):
        try:
            idx      = main_notebook.index(main_notebook.select())
            tab_text = main_notebook.tab(idx, "text").strip().split("(")[0].strip()
            # ① 先把離開的分頁欄位值存起來，再載入新分頁的值
            _save_current_tab_fields()
            _load_tab_fields(tab_text)
            # ② 延遲建立：若此分頁的設備列尚未建立，現在才建
            try:
                from gui_tabs import build_tab_if_pending
                main_notebook.after(10, lambda t=tab_text: build_tab_if_pending(t))
            except Exception:
                pass
            if tab_text == "Card":
                entry_firmware.config(state="disabled", bg="#e0e0e0")
                # 找到韌體FW 的 label 也變灰
                for widget in left_scrollable.winfo_children():
                    try:
                        if (hasattr(widget, 'cget') and
                                widget.cget('text') == "韌體FW:"):
                            widget.config(fg="#aaaaaa")
                    except Exception:
                        pass
            else:
                entry_firmware.config(state="normal", bg="white")
                for widget in left_scrollable.winfo_children():
                    try:
                        if (hasattr(widget, 'cget') and
                                widget.cget('text') == "韌體FW:"):
                            widget.config(fg="#000000")
                    except Exception:
                        pass
        except Exception:
            pass

    main_notebook.bind("<<NotebookTabChanged>>", _on_tab_changed)

    # 初始化：把目前所在分頁記為 CPU（預設第一個），讓第一次切換能正確存回
    try:
        _init_idx  = main_notebook.index(main_notebook.select())
        _init_text = main_notebook.tab(_init_idx, "text").strip().split("(")[0].strip()
        app_state._current_field_tab[0] = _init_text
    except Exception:
        app_state._current_field_tab[0] = Config.TAB_NAMES[0]

    # ── 將所有 GUI 引用存入 app_state ──
    app_state.root          = root
    app_state.status_label  = status_label
    app_state.progress_bar  = progress_bar
    app_state.main_notebook = main_notebook
    app_state.btn_submit    = btn_submit

    # widgets dict（供 settings_manager / executor 使用）
    app_state.widgets = {
        'entry_account':     entry_account,
        'entry_password':    entry_password,
        'entry_mb_name':     entry_mb_name,
        'entry_system_name': entry_system_name,
        'entry_bios':        entry_bios,
        'entry_os':          entry_os,
        'entry_bmc':         entry_bmc,
        'entry_test_tool':   entry_test_tool,
        'entry_firmware':    entry_firmware,
        'entry_driver':      entry_driver,
        'combo_stage':       combo_stage,
        'combo_result':      combo_result,
        'var_stress':        var_stress,
        'var_bios_info':     var_bios_info,
        'var_post_info':     var_post_info,
        'var_webui_info':    var_webui_info,
        'var_system_info':   var_system_info,
        'var_hdd_led':       var_hdd_led,
        'var_search_type':   var_search_type,
        'btn_read':          btn_read,
    }

    return root


# ── 主程式 ────────────────────────────────────────────────────────────────────

def main():
    root = build_gui()

    # 啟動獨立日誌視窗
    log_path = start_log_console()
    if not log_path:
        log("! 獨立日誌視窗啟動失敗，日誌將輸出到控制台")

    # 自動載入設定（靜默模式，不彈出提示框）
    auto_load_settings()

    # 關閉事件
    def on_closing():
        app_state.wait_all_tasks(timeout=5)
        app_state.close_browser()
        close_log_file()
        try: stats_window.close()
        except Exception: pass
        root.destroy()

    # 綁定 Ctrl+F 快捷鍵
    root.bind("<Control-f>", focus_current_tab_search)
    root.bind("<Control-F>", focus_current_tab_search)

    root.protocol("WM_DELETE_WINDOW", on_closing)

    # 啟動 GUI
    root.mainloop()


if __name__ == "__main__":
    main()
