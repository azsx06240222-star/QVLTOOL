"""device_reader.py - 讀取設備主流程（API 模式 + Selenium fallback，完整原版）"""
import os
import time
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

from config import Config, app_state
from log_utils import log, update_status
from api_client import (
    create_api_session, api_login, api_setup_context,
    api_search_cases_json, api_get_sku_detail,
    extract_devices_from_product_list, search_from_backend_api,
)
from selenium_utils import fetch_device_list


# ── 案件篩選 ──────────────────────────────────────────────────────────────────

def _select_best_case(test_cases, search_type, mb_name, system_name):
    """依照搜尋類型精確篩選，回傳符合的案件列表"""
    if not test_cases:
        return []
    filtered = []
    for tc in test_cases:
        tc_mb  = (tc.get('MBName')     or '').strip()
        tc_sys = (tc.get('SystemName') or '').strip()
        if search_type == 'mb':
            if mb_name and mb_name.lower() in tc_mb.lower():
                filtered.append(tc)
        elif search_type == 'system':
            if system_name and system_name.lower() in tc_sys.lower():
                filtered.append(tc)
        else:
            mb_ok  = (not mb_name)     or (mb_name.lower()     in tc_mb.lower())
            sys_ok = (not system_name) or (system_name.lower() in tc_sys.lower())
            if mb_ok and sys_ok:
                filtered.append(tc)
    return filtered if filtered else test_cases


# ── 選案對話框 ──────────────────────────────────────────────────────────────

def _show_case_select_dialog(cases, on_selected, on_cancelled):
    """在主執行緒顯示選案對話框（非阻塞 callback 模式）"""
    root = app_state.root
    win  = tk.Toplevel(root)
    win.title("請選擇案件")
    win.geometry("780x460")
    win.resizable(True, True)
    win.grab_set()
    win.focus_force()

    win.update_idletasks()
    x = root.winfo_x() + max(0, (root.winfo_width()  - 780) // 2)
    y = root.winfo_y() + max(0, (root.winfo_height() - 460) // 2)
    win.geometry(f"780x460+{x}+{y}")

    tk.Label(win, text=f"找到 {len(cases)} 筆符合案件，請選擇要讀取的案件：",
             font=("Arial", 11, "bold"), pady=8).pack(fill=tk.X, padx=10)

    frame = tk.Frame(win)
    frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

    cols      = ("編號", "Platform", "MB", "System", "測試SKU", "ID")
    col_widths = {"編號": 45, "Platform": 165, "MB": 130, "System": 130, "測試SKU": 100, "ID": 60}
    tree = ttk.Treeview(frame, columns=cols, show="headings", selectmode="browse")
    for c in cols:
        tree.heading(c, text=c)
        tree.column(c, width=col_widths.get(c, 100), anchor="w")
    for i, tc in enumerate(cases, 1):
        tree.insert("", "end", iid=str(i), values=(
            i,
            tc.get('PlatformName', '') or '',
            tc.get('MBName',       '') or '',
            tc.get('SystemName',   '') or '',
            tc.get('SkuName',      '') or '',
            tc.get('ID',           '') or '',
        ))
    if cases:
        tree.selection_set("1")
        tree.focus("1")

    vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    vsb.pack(side=tk.RIGHT, fill=tk.Y)
    tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    def on_ok(*_):
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("提示", "請先選擇一筆案件", parent=win)
            return
        idx    = int(sel[0]) - 1
        chosen = cases[idx]
        win.destroy()
        on_selected(chosen)

    def on_cancel(*_):
        win.destroy()
        on_cancelled()

    win.protocol("WM_DELETE_WINDOW", on_cancel)
    btn_frame = tk.Frame(win)
    btn_frame.pack(pady=8)
    tk.Button(btn_frame, text="✅ 確認選擇", command=on_ok,
              bg="#2196F3", fg="white", font=("Arial", 10, "bold"),
              padx=15, pady=5).grid(row=0, column=0, padx=8)
    tk.Button(btn_frame, text="❌ 取消", command=on_cancel,
              bg="#f44336", fg="white", font=("Arial", 10, "bold"),
              padx=15, pady=5).grid(row=0, column=1, padx=8)
    tree.bind("<Double-1>", on_ok)
    tree.bind("<Return>",   on_ok)


# ── 載入並顯示設備 ────────────────────────────────────────────────────────────

def _load_and_display_devices(session, selected_case, on_done=None):
    """子執行緒：依選定案件取詳情並更新所有 Tab 的設備列表"""
    root = app_state.root
    try:
        first_id = selected_case.get('ID')
        if not first_id:
            log("[x] [API] 選定案件沒有 ID，改用瀏覽器模式")
            session.close()
            root.after(0, read_devices)
            return

        app_state.case_id = first_id
        update_status(f"[API] 載入案件詳情 (ID: {first_id})...")
        log(f"\n[API] 載入案件詳情 → ID={first_id}  "
            f"MB={selected_case.get('MBName','')}  "
            f"System={selected_case.get('SystemName','')}  "
            f"SKU={selected_case.get('SkuName','')}")

        detail_data = api_get_sku_detail(session, first_id)
        if not detail_data:
            log("[x] [API] 無法取得案件詳情，改用瀏覽器模式")
            session.close()
            root.after(0, read_devices)
            return

        sku_info     = detail_data.get('SkuInfo',     {})
        product_list = detail_data.get('ProductList', [])
        log(f"  [API] SkuInfo: Platform={sku_info.get('PlatformName')}, "
            f"MB={sku_info.get('MBName')}, System={sku_info.get('SystemName')}, "
            f"SKU={sku_info.get('SkuName')}")
        log(f"  [API] ProductList: {len(product_list)} 個 Tab")

        log("\n[API] 解析各 Tab 設備...")
        api_devices = extract_devices_from_product_list(product_list)

        # 在覆寫前，先備份現有設備資料（供 gui_tabs fallback 用）

        # 記錄 API 實際回傳的所有 Tab 名稱，方便診斷
        api_tab_keys = list(api_devices.keys())
        log(f"  [API] 實際 Tab 列表: {api_tab_keys}")
        missing = [k for k in api_tab_keys if k not in Config.TAB_NAMES and api_devices[k]]
        if missing:
            log(f"  [!] 以下 Tab 在 API 有設備但未在設定中（將自動補充）: {missing}")

        # 建立完整清單 = 設定 TAB_NAMES + API 多出來的有設備 Tab
        effective_tabs = list(Config.TAB_NAMES) + [t for t in missing if t not in Config.TAB_NAMES]

        for tab_name in effective_tabs:
            devices = api_devices.get(tab_name, [])
            app_state.all_devices[tab_name] = devices
            if devices:
                log(f"  [v] {tab_name}: {len(devices)} 個設備")
            else:
                log(f"  -   {tab_name}: 無設備")

        # ── 畫面更新：延遲建立（lazy load）──
        # 設備總數可能很多（數百個），若一次把所有分頁的設備列全部建出來，
        # 每台一個下拉(Combobox)等重元件，會壓垮 tkinter 繪製管線造成殘影/破圖。
        # 改為：只建「目前正在看的那個分頁」，其餘分頁等使用者切過去時才建。
        def _lazy_build_visible_tab():
            from gui_tabs import update_device_list_in_tab, mark_tabs_pending
            # 先把所有有資料的分頁標記為「待建」（顯示提示，不建設備列）
            mark_tabs_pending(effective_tabs)
            # 只建目前可見的分頁
            try:
                cur = None
                nb = app_state.main_notebook
                if nb is not None:
                    idx = nb.index(nb.select())
                    cur = nb.tab(idx, "text").strip().split("(")[0].strip()
                if cur and cur in effective_tabs:
                    update_device_list_in_tab(cur, app_state.all_devices.get(cur, []))
            except Exception as e:
                log(f"  ! 建立當前分頁失敗: {e}")

        root.after(0, _lazy_build_visible_tab)

        total     = sum(len(app_state.all_devices.get(t, [])) for t in effective_tabs)
        tabs_with = [f"{t}({len(app_state.all_devices[t])})"
                     for t in effective_tabs if app_state.all_devices.get(t)]

        log("\n" + "=" * 80)
        log("[API] 設備讀取完成！")
        log(f"  統計: {len(tabs_with)} 個 Tab 有設備, 共 {total} 個設備")
        if tabs_with:
            log(f"  詳細: {', '.join(tabs_with)}")
        log("=" * 80)
        update_status(f"[v] [API] 讀取完成 -- {total} 個設備")
        root.after(0, lambda: app_state.btn_submit.config(state=tk.NORMAL))

        if total > 0:
            msg = (f"[API 模式] 設備讀取完成！\n\n"
                   f"找到 {len(tabs_with)} 個 Tab 有設備:\n"
                   + "\n".join(f"  - {t}" for t in tabs_with)
                   + f"\n\n共 {total} 個設備\n\n"
                   f"請在各 Tab 中勾選要填寫的設備，\n然後點擊「開始執行」按鈕。")
        else:
            msg = ("[API 模式] 讀取完成，但沒有找到設備。\n\n"
                   "可能原因:\n- 案件中未添加設備\n\n可點擊「瀏覽器讀取」重試。")
        root.after(0, lambda m=msg: messagebox.showinfo("完成", m))

        # 自動更新統計總覽
        try:
            from statistics_window import stats_window
            stats_window.auto_refresh_if_enabled()
        except Exception:
            pass

        # 通知呼叫端讀取完成（供登出等後續動作使用）
        if on_done:
            root.after(0, on_done)

    except Exception as e:
        import traceback
        log(f"\n[x] [API] 讀取設備詳情失敗: {e}")
        log(f"詳細錯誤:\n{traceback.format_exc()}")
        root.after(0, lambda e=e: messagebox.showerror("錯誤", f"讀取設備詳情失敗: {e}"))
        if on_done:
            root.after(0, on_done)


# ── API 模式主入口 ─────────────────────────────────────────────────────────────

def reload_current_case(on_done=None):
    """填寫完後的專用 Reload：直接用已儲存的 case_id 重讀，不重新搜尋案件。
    避免搜尋結果因填寫後狀態改變而讀錯案件或 Card Tab 消失。"""
    root = app_state.root
    case_id = getattr(app_state, 'case_id', None)

    if not case_id:
        # 沒有 case_id 就退回到完整搜尋
        log("[!] 無法取得案件 ID，改用完整搜尋模式")
        read_devices_api(on_done=on_done)
        return

    w        = app_state.widgets
    account  = w['entry_account'].get()
    password = w['entry_password'].get()

    def run():
        try:
            log("\n" + "="*80)
            log(f"[API] Reload 案件 ID={case_id}（直接讀，不重新搜尋）")
            log("="*80)

            update_status("[API] 建立連線...")
            session = create_api_session()

            update_status("[API] 登入中...")
            if not api_login(session, account, password):
                log("[x] [API] 登入失敗，改用完整搜尋")
                session.close()
                root.after(0, lambda: read_devices_api(on_done=on_done))
                return
            log("[v] [API] 登入成功")

            api_setup_context(session)

            update_status(f"[API] 讀取案件 {case_id}...")
            detail_data = api_get_sku_detail(session, case_id)
            session.close()

            if not detail_data:
                log("[x] [API] 無法取得案件詳情")
                if on_done:
                    root.after(0, on_done)
                return

            product_list = detail_data.get('ProductList', [])
            api_devices  = extract_devices_from_product_list(product_list)

            api_tab_keys = list(api_devices.keys())
            log(f"  [API] 實際 Tab 列表: {api_tab_keys}")
            missing = [k for k in api_tab_keys if k not in Config.TAB_NAMES and api_devices[k]]
            effective_tabs = list(Config.TAB_NAMES) + [t for t in missing if t not in Config.TAB_NAMES]

            for tab_name in effective_tabs:
                devices = api_devices.get(tab_name, [])
                # keep_if_empty 保護：reload 無資料時保留舊資料
                if devices or not (app_state.all_devices.get(tab_name)):
                    app_state.all_devices[tab_name] = devices
                log(f"  {'[v]' if devices else '-  '} {tab_name}: {len(devices)} 個設備")

            # 延遲建立：只重建目前在看的分頁，其餘標記待建
            def _reload_lazy():
                from gui_tabs import update_device_list_in_tab, mark_tabs_pending
                mark_tabs_pending(effective_tabs)
                try:
                    cur = None
                    nb = app_state.main_notebook
                    if nb is not None:
                        idx = nb.index(nb.select())
                        cur = nb.tab(idx, "text").strip().split("(")[0].strip()
                    if cur:
                        update_device_list_in_tab(cur, app_state.all_devices.get(cur, []),
                                                  keep_if_empty=True)
                        if hasattr(app_state, '_pending_tabs'):
                            app_state._pending_tabs.discard(cur)
                except Exception as e:
                    log(f"  ! 建立當前分頁失敗: {e}")
            root.after(0, _reload_lazy)

            total = sum(len(app_state.all_devices.get(t, [])) for t in effective_tabs)
            update_status(f"[v] [API] 更新完成 -- {total} 個設備")
            log(f"[v] Reload 完成，共 {total} 個設備")

            try:
                from statistics_window import stats_window
                stats_window.auto_refresh_if_enabled()
            except Exception:
                pass

            if on_done:
                root.after(500, on_done)  # 等 GUI 更新完再執行 callback

        except Exception as e:
            import traceback
            log(f"\n[x] Reload 失敗: {e}\n{traceback.format_exc()}")
            if on_done:
                root.after(0, on_done)

    threading.Thread(target=run, daemon=True).start()


def read_devices_api(on_done=None):
    """透過 JSON API 讀取設備（不開啟 Chrome），失敗時自動 fallback 到 Selenium"""
    w           = app_state.widgets
    account     = w['entry_account'].get()
    password    = w['entry_password'].get()
    mb_name     = w['entry_mb_name'].get().strip()
    system_name = w['entry_system_name'].get().strip()
    search_type = w['var_search_type'].get()
    root        = app_state.root

    if not account or not password:
        messagebox.showwarning("錯誤", "請輸入帳號與密碼")
        return
    if not mb_name and not system_name:
        messagebox.showwarning("錯誤", "請至少輸入主機板名稱或系統名稱")
        return

    # ── 防重入：讀取進行中就擋掉重複點擊 ──
    # （原本每按一次就開一條執行緒，按快幾下會有多條讀取同時往主執行緒丟
    #   「重建畫面」指令、彼此打架，造成殘影/破圖。這是真正的根因。）
    if getattr(app_state, '_is_reading', False):
        log("[!] 讀取進行中，已忽略重複點擊")
        return
    app_state._is_reading = True

    def _set_read_button(enabled):
        """讀取期間把『讀取設備』按鈕變灰、禁止再按；完成後恢復"""
        try:
            btn = app_state.widgets.get('btn_read')
            if btn is not None:
                btn.config(state=("normal" if enabled else "disabled"),
                           text=("📥 讀取設備" if enabled else "⏳ 讀取中..."))
        except Exception:
            pass
    root.after(0, lambda: _set_read_button(False))

    def _finish_reading():
        app_state._is_reading = False
        root.after(0, lambda: _set_read_button(True))

    def run():
        try:
            log("\n" + "="*80)
            log(f"[API] 開始讀取設備（JSON API 模式，搜尋類型: {search_type}）")
            log("="*80)

            update_status("[API] 建立連線...")
            session = create_api_session()

            update_status("[API] 登入中...")
            log("\n[API] 正在登入...")
            if not api_login(session, account, password):
                log("[x] [API] 登入失敗，改用瀏覽器模式")
                update_status("API 登入失敗，切換瀏覽器模式...")
                session.close()
                _finish_reading()
                root.after(0, read_devices)
                return
            log("[v] [API] 登入成功")
            app_state.session = session

            update_status("[API] 建立 session context...")
            api_setup_context(session)

            if search_type == 'mb':
                api_mb, api_system = mb_name, ""
                log(f"\n[API] 搜尋模式: 主機(MB) → MB={api_mb!r}")
            elif search_type == 'system':
                api_mb, api_system = "", system_name
                log(f"\n[API] 搜尋模式: 系統(System) → System={api_system!r}")
            else:
                api_mb, api_system = mb_name, system_name
                log(f"\n[API] 搜尋模式: 兩者 → MB={api_mb!r}, System={api_system!r}")

            update_status("[API] 搜尋案件...")
            test_cases, total_count = api_search_cases_json(session, api_mb, api_system)
            if not test_cases:
                log("[x] [API] 搜尋無結果，改用瀏覽器模式")
                session.close()
                _finish_reading()
                root.after(0, read_devices)
                return
            log(f"[v] [API] 找到 {total_count} 筆案件（API 原始結果）")
            for i, tc in enumerate(test_cases):
                log(f"  [{i+1}] ID={tc.get('ID')}  Platform={tc.get('PlatformName')}  "
                    f"MB={tc.get('MBName')}  System={tc.get('SystemName')}  SKU={tc.get('SkuName')}")

            filtered = _select_best_case(test_cases, search_type, mb_name, system_name)
            log(f"\n[API] 篩選後符合案件: {len(filtered)} 筆")
            for i, tc in enumerate(filtered):
                log(f"  [{i+1}] ID={tc.get('ID')}  MB={tc.get('MBName')}  "
                    f"System={tc.get('SystemName')}  SKU={tc.get('SkuName')}")

            if len(filtered) == 1:
                _load_and_display_devices(session, filtered[0], on_done=on_done)
                _finish_reading()
            else:
                log(f"[API] 有 {len(filtered)} 筆符合，切回主執行緒讓使用者選擇...")
                update_status("[API] 請在彈出視窗中選擇案件...")

                def on_selected(chosen_case):
                    log(f"[API] 使用者選擇: ID={chosen_case.get('ID')}  "
                        f"MB={chosen_case.get('MBName','')}  System={chosen_case.get('SystemName','')}")
                    def _load_then_finish():
                        try:
                            _load_and_display_devices(session, chosen_case, on_done=on_done)
                        finally:
                            _finish_reading()
                    t = threading.Thread(target=_load_then_finish, daemon=True)
                    t.start()

                def on_cancelled():
                    log("[x] [API] 使用者取消選擇，中止操作")
                    update_status("已取消")
                    _finish_reading()
                    messagebox.showinfo("取消", "已取消讀取設備")

                root.after(0, lambda: _show_case_select_dialog(filtered, on_selected, on_cancelled))

        except Exception as e:
            import traceback
            log(f"\n[x] [API] 執行失敗: {e}")
            log(f"詳細錯誤:\n{traceback.format_exc()}")
            _finish_reading()
            root.after(0, lambda e=e: messagebox.showerror("錯誤", f"API 模式失敗: {e}"))

    thread = threading.Thread(target=run, daemon=True)
    thread.start()


# ── Selenium 模式 ─────────────────────────────────────────────────────────────

def read_devices():
    """Selenium 模式：登入並讀取所有Tab設備"""
    w           = app_state.widgets
    account     = w['entry_account'].get()
    password    = w['entry_password'].get()
    mb_name     = w['entry_mb_name'].get().strip()
    system_name = w['entry_system_name'].get().strip()
    search_type = w['var_search_type'].get()
    root        = app_state.root

    if not account or not password:
        messagebox.showwarning("錯誤", "請輸入帳號與密碼")
        return
    if not mb_name and not system_name:
        messagebox.showwarning("錯誤", "請至少輸入主機板名稱或系統名稱")
        return

    def run():
        try:
            log("\n" + "="*80 + "\n開始讀取設備\n" + "="*80)
            app_state.close_browser()

            update_status("🚀 正在啟動 Chrome...")
            log("\n🚀 正在啟動 Chrome 瀏覽器...")

            chrome_options = Options()
            chrome_options.add_argument("--start-maximized")
            chrome_options.add_argument("--disable-blink-features=AutomationControlled")
            chrome_options.add_experimental_option("excludeSwitches", ["enable-logging"])

            try:
                if Config._cached_driver_path and os.path.exists(Config._cached_driver_path):
                    driver_path = Config._cached_driver_path
                    log("  使用快取的 ChromeDriver 路徑...")
                else:
                    log("  首次下載/檢查 ChromeDriver...")
                    driver_path = ChromeDriverManager().install()
                    Config._cached_driver_path = driver_path
                service = Service(driver_path)
                app_state.driver = webdriver.Chrome(service=service, options=chrome_options)
                app_state.wait   = WebDriverWait(app_state.driver, 30)
                log("✓ Chrome 啟動成功")
            except Exception as e:
                Config._cached_driver_path = None
                log(f"✗ Chrome 啟動失敗: {e}")
                root.after(0, lambda e=e: messagebox.showerror("錯誤", f"Chrome 啟動失敗: {e}"))
                return

            # 登入
            update_status("🔐 登入中...")
            log("\n🔐 正在登入...")
            app_state.driver.get(Config.LOGIN_URL)
            time.sleep(2)

            account_input = app_state.wait.until(
                EC.presence_of_element_located((By.NAME, "account")))
            password_input = app_state.driver.find_element(By.NAME, "password")
            account_input.send_keys(account)
            password_input.send_keys(password)

            try:
                login_button = app_state.wait.until(
                    EC.element_to_be_clickable((By.CSS_SELECTOR, "button[type='submit']")))
            except Exception:
                try:
                    login_button = app_state.wait.until(EC.element_to_be_clickable(
                        (By.XPATH, "//button[contains(text(), '登入') or contains(text(), 'Login')]")))
                except Exception:
                    login_button = app_state.wait.until(
                        EC.element_to_be_clickable((By.ID, "btnLogin")))

            login_button.click()
            log("✓ 已點擊登入按鈕，等待頁面跳轉...")
            time.sleep(5)
            log("✓ 登入成功")

            # 進入測試中案件頁面
            update_status("📂 進入測試中案件...")
            log("\n📂 點選「測試中案件」選單...")
            try:
                test_case_menu = app_state.wait.until(EC.element_to_be_clickable(
                    (By.XPATH, '//a[contains(text(), "測試中案件")]')))
                test_case_menu.click()
                log("✓ 已點擊「測試中案件」選單，等待頁面載入...")
                time.sleep(5)
                log("✓ 測試中案件頁面已載入")
            except Exception as e:
                log(f"⚠️ 未找到「測試中案件」選單: {e}")

            # 搜尋
            update_status("🔍 填寫搜尋條件...")
            log(f"\n🔍 填寫搜尋條件（搜尋類型: {search_type}）...")
            fill_mb     = mb_name     if search_type in ('mb',     'both') else ""
            fill_system = system_name if search_type in ('system', 'both') else ""

            if fill_mb:
                try:
                    mb_input = app_state.wait.until(
                        EC.presence_of_element_located((By.ID, "sMB")))
                    mb_input.clear()
                    mb_input.send_keys(fill_mb)
                    log(f"  ✓ 已輸入 MB: {fill_mb}")
                    time.sleep(Config.Delays.STANDARD)
                except Exception:
                    log("  ⚠️ 未找到 MB 輸入框")

            if fill_system:
                try:
                    system_input = app_state.wait.until(
                        EC.presence_of_element_located((By.ID, "sSystem")))
                    system_input.clear()
                    system_input.send_keys(fill_system)
                    log(f"  ✓ 已輸入 System: {fill_system}")
                    time.sleep(Config.Delays.STANDARD)
                except Exception:
                    log("  ⚠️ 未找到 System 輸入框")

            log("🚀 點擊搜尋按鈕...")
            try:
                search_button = app_state.wait.until(
                    EC.element_to_be_clickable((By.ID, "search")))
                search_button.click()
                log("✓ 已點擊搜尋按鈕，等待搜尋結果...")
                time.sleep(5)
            except Exception as e:
                log(f"✗ 未找到搜尋按鈕: {e}")
                root.after(0, lambda: messagebox.showerror("錯誤", "未找到搜尋按鈕"))
                return

            # 等待結果
            try:
                app_state.wait.until(EC.presence_of_element_located(
                    (By.XPATH, '//table//tbody//tr[td]')))
                log("✓ 搜尋結果表格已載入")
                time.sleep(5)
                log("✓ 搜尋結果已完全載入")
            except Exception as e:
                log(f"✗ 未找到符合條件的案件: {e}")
                root.after(0, lambda: messagebox.showerror("錯誤", "未找到符合條件的案件"))
                return

            # 點擊編輯按鈕（7 種方法）
            log("\n📝 尋找並點擊編輯按鈕...")
            update_status("📝 進入編輯模式...")
            edit_clicked = False

            for xpath, label in [
                ('//table//tbody//tr[1]//button[@name="edit"]',                   "name='edit'"),
                ('//table//tbody//tr[1]//button[@title="修改"]',                   "title='修改'"),
                ('//table//tbody//tr[1]//button[@data-bs-target="#testCaseModal"]', "testCaseModal"),
                ('//table//tbody//tr[1]//i[contains(@class,"fa-cog")]/..',          "fa-cog"),
                ('//table//tbody//tr[1]//i[contains(@class,"fa-edit")]/..',         "fa-edit"),
            ]:
                if edit_clicked:
                    break
                try:
                    btn = app_state.wait.until(EC.element_to_be_clickable((By.XPATH, xpath)))
                    btn.click()
                    log(f"✓ 已點擊編輯按鈕（{label}）")
                    time.sleep(5)
                    edit_clicked = True
                except Exception as e:
                    log(f"  {label} 方法失敗: {e}")

            if not edit_clicked:
                try:
                    buttons = app_state.driver.find_elements(
                        By.XPATH, '//table//tbody//tr[1]//button')
                    if len(buttons) >= 2:
                        buttons[1].click()
                        log(f"✓ 已點擊第一行的第2個按鈕，共有 {len(buttons)} 個按鈕")
                        time.sleep(5)
                        edit_clicked = True
                    else:
                        log(f"  方法6失敗: 只找到 {len(buttons)} 個按鈕")
                except Exception as e:
                    log(f"  方法6失敗: {e}")

            if not edit_clicked:
                try:
                    edit_link = app_state.wait.until(
                        EC.element_to_be_clickable((By.LINK_TEXT, "Edit")))
                    edit_link.click()
                    log("✓ 已點擊 Edit 連結（方法7）")
                    time.sleep(5)
                    edit_clicked = True
                except Exception as e:
                    log(f"  方法7失敗: {e}")

            if not edit_clicked:
                log("✗ 無法找到編輯按鈕，所有方法都失敗了")
                root.after(0, lambda: messagebox.showerror(
                    "錯誤", "無法找到編輯按鈕\n請檢查搜尋結果是否正確"))
                return

            log("✓ 成功點擊編輯按鈕")

            # 等待 Modal
            try:
                app_state.wait.until(EC.presence_of_element_located(
                    (By.CSS_SELECTOR, '.modal.show, .modal.fade.show, #testCaseModal')))
                log("✓ 詳細資訊頁面已顯示")
                time.sleep(5)
            except Exception as e:
                log(f"⚠️ 等待模態對話框時發生錯誤: {e}")
                time.sleep(3)

            # 清除所有 Tab 的舊設備資料（先備份供 fallback 用）
            for tab_name in Config.TAB_NAMES:
                app_state.all_devices[tab_name] = []
                def clear_gui(tn=tab_name):
                    try:
                        from gui_tabs import update_device_list_in_tab
                        update_device_list_in_tab(tn, [])
                    except Exception:
                        pass
                root.after(0, clear_gui)

            # 檢測可用的 Tab
            available_tabs = []
            log("\n🔍 檢測可用的Tab...")
            for tab_name in Config.TAB_NAMES:
                try:
                    tab_elements = app_state.driver.find_elements(
                        By.XPATH, f'//button[contains(text(), "{tab_name}")]')
                    if tab_elements and tab_elements[0].is_displayed():
                        available_tabs.append(tab_name)
                        log(f"  ✓ 找到 {tab_name} Tab")
                    else:
                        log(f"  ⊗ {tab_name} Tab 不存在或不可見，將跳過")
                except Exception:
                    log(f"  ⊗ {tab_name} Tab 不存在或不可見，將跳過")

            if not available_tabs:
                log("✗ 沒有找到任何可用的Tab！")
                root.after(0, lambda: messagebox.showerror(
                    "錯誤", "沒有找到任何可用的設備Tab"))
                return

            log(f"\n✓ 找到 {len(available_tabs)} 個可用Tab: {', '.join(available_tabs)}")

            # 讀取各 Tab
            for tab_name in available_tabs:
                try:
                    log(f"\n{'='*60}\n→ 讀取 {tab_name} Tab...\n{'='*60}")
                    update_status(f"📋 讀取 {tab_name}...")
                    log(f"  正在切換到 {tab_name} Tab...")
                    tab_clicked = False
                    try:
                        tab_button = app_state.wait.until(EC.element_to_be_clickable(
                            (By.XPATH, f'//button[contains(text(), "{tab_name}")]')))
                        tab_button.click()
                        log(f"  ✓ 已切換到 {tab_name} Tab")
                        tab_clicked = True
                    except Exception as e:
                        log(f"  ✗ 切換失敗: {e}")

                    if not tab_clicked:
                        log(f"  ✗ 無法切換到 {tab_name} Tab，跳過此Tab")
                        continue

                    log(f"  等待 {tab_name} Tab內容載入...")
                    time.sleep(5)
                    log(f"  ✓ {tab_name} Tab內容已載入")

                    log(f"  正在讀取 {tab_name} 的設備列表...")
                    fetch_device_list(app_state.driver, app_state.wait, tab_name)

                    devices = app_state.all_devices.get(tab_name, [])
                    if devices:
                        log(f"✅ {tab_name} 找到 {len(devices)} 個設備")
                    else:
                        log(f"⚠️ {tab_name} 沒有找到設備（這是正常的）")
                        app_state.all_devices[tab_name] = []

                    def update_gui(tn=tab_name, devs=list(devices)):
                        try:
                            from gui_tabs import update_device_list_in_tab
                            update_device_list_in_tab(tn, devs)
                        except Exception as e:
                            log(f"! GUI更新錯誤: {e}")
                    root.after(0, update_gui)
                    time.sleep(0.5)

                except Exception as e:
                    log(f"✗ 讀取 {tab_name} 失敗: {e}")
                    import traceback
                    log(f"詳細錯誤: {traceback.format_exc()}")
                    app_state.all_devices[tab_name] = []

            # 統計結果
            total_devices  = 0
            tabs_with_devs = []
            for tn in available_tabs:
                if app_state.all_devices.get(tn):
                    cnt = len(app_state.all_devices[tn])
                    total_devices += cnt
                    tabs_with_devs.append(f"{tn}({cnt})")

            log("\n" + "="*80 + "\n✓ 設備讀取完成！")
            log(f"📊 讀取統計:\n  • 檢測到 {len(available_tabs)} 個可用Tab")
            log(f"  • 找到設備的Tab: {len(tabs_with_devs)} 個")
            if tabs_with_devs:
                log(f"  • 詳細: {', '.join(tabs_with_devs)}")
            log(f"  • 總共讀取 {total_devices} 個設備\n" + "="*80)
            log("\n👉 下一步：請在各Tab中勾選要填寫的設備，然後點擊「🚀 開始執行」")
            update_status("✓ 設備讀取完成，請勾選設備")
            root.after(0, lambda: app_state.btn_submit.config(state=tk.NORMAL))

            if total_devices > 0:
                info_msg = (f"設備讀取完成！\n\n找到 {len(tabs_with_devs)} 個Tab有設備:\n"
                            + "\n".join(f"  • {t}" for t in tabs_with_devs)
                            + f"\n\n總共 {total_devices} 個設備\n\n"
                            "請在各Tab中勾選要填寫的設備，\n然後點擊「🚀 開始執行」按鈕。")
            else:
                info_msg = (f"設備讀取完成！\n\n"
                            f"檢測到 {len(available_tabs)} 個可用Tab，\n但沒有找到任何設備數據。\n\n"
                            "這可能表示:\n• 此案件還沒有添加設備\n• 設備數據載入失敗\n\n"
                            "請檢查網頁或稍後重試。")
            root.after(0, lambda msg=info_msg: messagebox.showinfo("完成", msg))

            # 自動更新統計總覽
            try:
                from statistics_window import stats_window
                stats_window.auto_refresh_if_enabled()
            except Exception:
                pass

        except Exception as e:
            log(f"\n✗ 執行失敗: {e}")
            import traceback
            traceback.print_exc()
            root.after(0, lambda msg=str(e): messagebox.showerror("錯誤", f"執行失敗: {msg}"))

    thread = threading.Thread(target=run, daemon=True)
    thread.start()


# ── 其他輔助 ──────────────────────────────────────────────────────────────────

def auto_load_devices_for_tab(driver, wait, tab_name):
    """Tab切換後自動讀取並顯示設備"""
    root = app_state.root
    try:
        log(f"\n📋 正在讀取 {tab_name} 的設備列表...")
        update_status(f"📋 讀取 {tab_name} 設備...")
        time.sleep(1)
        fetch_device_list(driver, wait, tab_name)
        if app_state.all_devices.get(tab_name):
            devices = app_state.all_devices[tab_name]
            log(f"✓ 找到 {len(devices)} 個 {tab_name} 設備")
            def update_gui():
                try:
                    from gui_tabs import update_device_list_in_tab
                    update_device_list_in_tab(tab_name, devices)
                except Exception as e:
                    log(f"! GUI更新錯誤: {e}")
            root.after(0, update_gui)
            time.sleep(0.5)
            log(f"✓ {tab_name} 設備已顯示在Tab中，請勾選要填寫的項目")
        else:
            log(f"⚠️ {tab_name} 中沒有找到設備")
    except Exception as e:
        log(f"✗ 讀取 {tab_name} 設備失敗: {e}")
        import traceback
        traceback.print_exc()


def reload_devices():
    """Reload 按鈕的回調：重新讀取所有 Tab 的設備狀態"""
    w           = app_state.widgets
    account     = w['entry_account'].get()
    password    = w['entry_password'].get()
    mb_name     = w['entry_mb_name'].get()
    system_name = w['entry_system_name'].get()

    if not account or not password:
        messagebox.showwarning("錯誤", "請輸入帳號與密碼")
        return
    if not mb_name and not system_name:
        messagebox.showwarning("錯誤", "請至少輸入主機板名稱或系統名稱")
        return

    log("\n🔄 Reload：重新讀取設備...")
    read_devices_api()
