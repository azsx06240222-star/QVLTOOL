"""executor.py - 完整自動填寫執行邏輯（原版完整移植）"""
import os
import time
import tkinter as tk
from tkinter import messagebox

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import Select, WebDriverWait
from webdriver_manager.chrome import ChromeDriverManager

from config import Config, Selectors, app_state
from log_utils import log, update_status, update_progress
from form_filler import find_and_fill_field


def perform_save_and_confirm(item_idx=0, total_items=1):
    """點擊儲存按鈕並處理確認對話框"""
    d = app_state.driver
    if not d:
        log("  ✗ 儲存失敗: 瀏覽器未開啟")
        return False

    save_clicked = False
    for by, selector in Selectors.Modal.SAVE_BUTTON:
        try:
            btn = WebDriverWait(d, 5).until(EC.element_to_be_clickable((by, selector)))
            d.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
            time.sleep(0.3)
            try:
                btn.click()
            except Exception:
                d.execute_script("arguments[0].click();", btn)
            log(f"  ✓ 已點擊儲存按鈕")
            save_clicked = True
            break
        except Exception:
            continue

    if not save_clicked:
        log(f"  ✗ 找不到儲存按鈕")
        return False

    time.sleep(2)

    for by, selector in Selectors.Modal.CONFIRM_BUTTON:
        try:
            confirm_btn = WebDriverWait(d, 5).until(EC.element_to_be_clickable((by, selector)))
            try:
                confirm_btn.click()
            except Exception:
                d.execute_script("arguments[0].click();", confirm_btn)
            log(f"  ✓ 已點擊確認按鈕")
            time.sleep(2)
            break
        except Exception:
            continue

    log(f"  ✓ 儲存完成 ({item_idx + 1}/{total_items})")
    return True


def _build_run_summary():
    """收集每個分頁的執行摘要：OS/測試工具/勾選台數/已設結果台數。
    回傳 (summary_lines, total_selected)。"""
    w = app_state.widgets
    # 先把目前所在分頁的值存回記憶，確保摘要正確
    try:
        if hasattr(app_state, 'save_current_tab_fields'):
            app_state.save_current_tab_fields()
    except Exception:
        pass
    tfv  = getattr(app_state, 'tab_field_values', {}) or {}
    drv  = getattr(app_state, 'device_result_vars', {}) or {}
    boxes = getattr(app_state, 'device_checkboxes', {}) or {}
    g_os   = w['entry_os'].get()
    g_tool = w['entry_test_tool'].get()

    lines = []
    total = 0
    for tab in Config.TAB_NAMES:
        chk = boxes.get(tab, {})
        n_sel = sum(1 for v in chk.values() if v.get())
        if n_sel == 0:
            continue  # 沒勾選的分頁不列
        total += n_sel
        # 該分頁的 OS / 測試工具（有自己的就用自己的，否則沿用全域）
        cfg = tfv.get(tab)
        if cfg:
            os_v   = cfg.get('os_version', g_os) or '(空)'
            tool_v = cfg.get('test_tool',  g_tool) or '(空)'
            b = cfg.get('burn', {})
            burn_on = [k for k, val in b.items() if val]
        else:
            os_v   = g_os or '(空)'
            tool_v = g_tool or '(空)'
            burn_on = []
        # 已設定本次結果（非「—」）的台數
        rv = drv.get(tab, {})
        n_res = 0
        for idx, var in chk.items():
            if var.get() and idx in rv:
                val = (rv[idx].get() or '').strip()
                if val and val != '—':
                    n_res += 1
        burn_txt = f"，燒錄{len(burn_on)}項" if burn_on else ""
        lines.append(
            f"【{tab}】勾選 {n_sel} 台，其中 {n_res} 台已設本次結果\n"
            f"     OS={os_v}，測試工具={tool_v}{burn_txt}")
    return lines, total


def execute_fill_wrapper():
    """execute_fill 的 wrapper — 使用執行緒管理"""
    # ── 執行前確認清單：列出每個分頁將套用的設定，避免漏填／填錯 ──
    try:
        lines, total = _build_run_summary()
    except Exception:
        lines, total = [], 0

    if total == 0:
        messagebox.showwarning("沒有勾選設備",
                               "目前沒有勾選任何設備。\n請先在分頁中勾選要填寫的設備再執行。")
        return

    detail = "\n\n".join(lines) if lines else "(無)"
    msg = (f"即將開始自動填寫，共 {total} 台設備：\n\n"
           f"{detail}\n\n"
           f"未列出的分頁代表未勾選設備、不會處理。\n"
           f"確認無誤後按「確定」開始執行。")
    if not messagebox.askokcancel("執行前確認", msg):
        log("[i] 使用者在確認清單取消執行")
        return

    def run():
        try:
            execute_fill()
        except Exception as e:
            log(f"\n✗ 執行失敗: {e}")
            import traceback
            log(f"詳細錯誤:\n{traceback.format_exc()}")
            messagebox.showerror("錯誤", f"執行失敗: {e}")
        finally:
            app_state.root.after(0, lambda: app_state.btn_submit.config(state=tk.NORMAL))
            update_status("就緒")

    app_state.btn_submit.config(state=tk.DISABLED)
    app_state.start_task(run, name="execute_fill")


def execute_fill():
    """主執行函式（完整對應原版 execute_fill）"""
    w = app_state.widgets

    account        = w['entry_account'].get()
    password       = w['entry_password'].get()
    mb_name        = w['entry_mb_name'].get().strip()
    system_name    = w['entry_system_name'].get().strip()
    search_type    = w['var_search_type'].get()
    bios_version   = w['entry_bios'].get()
    os_version     = w['entry_os'].get()
    bmc_version    = w['entry_bmc'].get()
    test_tool      = w['entry_test_tool'].get()
    firmware       = w['entry_firmware'].get()
    driver_version = w['entry_driver'].get()
    stage          = w['combo_stage'].get()
    result         = w['combo_result'].get()
    burn_items = {
        'Stress 30min':         w['var_stress'].get(),
        'BIOS info':            w['var_bios_info'].get(),
        'POST info':            w['var_post_info'].get(),
        'WebUI info':           w['var_webui_info'].get(),
        'System info under OS': w['var_system_info'].get(),
        'HDD LED':              w['var_hdd_led'].get(),
    }

    # ── 把目前所在分頁的欄位值存回記憶，確保 snapshot 完整 ──
    try:
        if hasattr(app_state, 'save_current_tab_fields'):
            app_state.save_current_tab_fields()
    except Exception:
        pass
    _tab_field_values = dict(getattr(app_state, 'tab_field_values', {}) or {})

    def _fields_for_tab(tab_name):
        """取得某分頁的 OS版本/測試工具/燒錄項目。
        有該分頁的記憶就用它，否則沿用左側全域值（向下相容）。
        回傳 (os_version, test_tool, burn_items_dict)。"""
        v = _tab_field_values.get(tab_name)
        if not v:
            return os_version, test_tool, burn_items
        b = v.get('burn', {})
        tab_burn = {
            'Stress 30min':         b.get('stress',      False),
            'BIOS info':            b.get('bios_info',   False),
            'POST info':            b.get('post_info',   False),
            'WebUI info':           b.get('webui_info',  False),
            'System info under OS': b.get('system_info', False),
            'HDD LED':              b.get('hdd_led',     False),
        }
        return v.get('os_version', os_version), v.get('test_tool', test_tool), tab_burn

    def _result_for_device(tab_name, device):
        """取得某台設備本次要下的 Result。
        優先用該台設備旁的下拉值；選「—」或無記憶則沿用左側全域 result。"""
        try:
            tab_idx = device.get('_tab_idx')
            rvars   = getattr(app_state, 'device_result_vars', {}).get(tab_name, {})
            if tab_idx in rvars:
                v = (rvars[tab_idx].get() or '').strip()
                if v and v != '—':
                    return v
        except Exception:
            pass
        return result

    def _remark_for_device(tab_name, device):
        """取得某台設備本次要填的『備註』文字（空字串代表不填）。"""
        try:
            tab_idx = device.get('_tab_idx')
            rvars   = getattr(app_state, 'device_remark_vars', {}).get(tab_name, {})
            if tab_idx in rvars:
                return (rvars[tab_idx].get() or '').strip()
        except Exception:
            pass
        return ''

    # 收集已勾選設備
    selected_tabs = []
    for tab_name in Config.TAB_NAMES:
        selected = _get_selected_for_tab(tab_name)
        if selected:
            selected_tabs.append(tab_name)
            app_state.selected_devices[tab_name] = selected
            log(f"  {tab_name}: {len(selected)} 個設備已選中")

    if not account or not password:
        messagebox.showwarning("錯誤", "請輸入帳號與密碼")
        return
    if not mb_name and not system_name:
        messagebox.showwarning("錯誤", "請至少輸入主機板名稱或系統名稱")
        return
    if not selected_tabs:
        messagebox.showinfo("提示",
            "尚未選擇任何設備\n\n"
            "請先點擊「開始執行」，程式會自動登入並讀取設備列表。\n"
            "設備顯示後，請在各Tab中勾選要填寫的設備。")
        return

    app_state.progress_bar['value'] = 0

    if app_state.log_file:
        log_file_path = app_state.log_file_path
        log(f"\n{'='*60}")
        log(f"繼續使用既有日誌: {log_file_path}")
    else:
        from log_utils import init_log_file
        log_file_path = init_log_file()
        if log_file_path:
            log(f"Log 檔案已建立: {log_file_path.name}")

    log(f"\n📋 執行參數:")
    log(f"  帳號: {account}")
    log(f"  搜尋類型: {search_type}")
    log(f"  MB: {mb_name or '無'}")
    log(f"  System: {system_name or '無'}")
    log(f"  選擇的 Tab: {', '.join(selected_tabs) if selected_tabs else '無'}")
    log(f"  BIOS版本: {bios_version or '無'}")
    log(f"  OS版本: {os_version or '無'}（各分頁可不同）")
    log(f"  BMC版本: {bmc_version or '無'}")
    log(f"  Stage: {stage or '無'}")
    log(f"  Result(預設): {result or '無'}（各設備可個別調整）")

    # 關閉舊瀏覽器，重新啟動
    app_state.close_browser()
    update_status("🚀 正在啟動 Chrome 瀏覽器...")
    log("="*60 + "\n開始執行自動填寫流程\n" + "="*60)
    log("\n🚀 正在啟動 Chrome 瀏覽器，請稍候...")

    chrome_options = Options()
    chrome_options.add_argument("--start-maximized")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--disable-extensions")
    chrome_options.add_argument("--disable-plugins")
    chrome_options.add_argument("--disable-images")
    chrome_options.add_argument("--log-level=3")
    chrome_options.add_argument("--silent")
    chrome_options.add_argument("--disable-logging")
    chrome_options.add_argument("--disable-infobars")
    chrome_options.add_experimental_option(
        "excludeSwitches", ["enable-logging", "enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)

    try:
        if Config._cached_driver_path and os.path.exists(Config._cached_driver_path):
            driver_path = Config._cached_driver_path
            log(f"  ✓ 使用快取的 ChromeDriver")
        else:
            log("  ⏳ 正在下載/檢查 ChromeDriver...")
            update_status("⏳ 正在準備 ChromeDriver...")
            driver_path = ChromeDriverManager().install()
            Config._cached_driver_path = driver_path
            log(f"  ✓ ChromeDriver 準備完成")

        log("  ⏳ 正在啟動 Chrome 瀏覽器...")
        update_status("⏳ 正在啟動 Chrome...")
        service = Service(driver_path)
        app_state.driver = webdriver.Chrome(service=service, options=chrome_options)
        app_state.wait   = WebDriverWait(app_state.driver, Config.ELEMENT_WAIT_TIMEOUT)
        log("  ✓ Chrome 瀏覽器啟動成功!")
    except Exception as e:
        error_msg = f"啟動 Chrome 失敗: {str(e)}"
        log(f"\n✗ {error_msg}")
        update_status("❌ Chrome 啟動失敗")
        messagebox.showerror("錯誤", error_msg)
        return

    try:
        # ── 登入 ──
        update_status("🔐 正在登入...")
        log("\n🔐 正在前往登入頁面...")
        app_state.driver.get(Config.LOGIN_URL)
        time.sleep(Config.Delays.EXTRA_LONG)

        log("\n📝 輸入帳號...")
        account_input = app_state.wait.until(
            EC.presence_of_element_located(Selectors.Login.ACCOUNT_INPUT))
        account_input.send_keys(account)
        time.sleep(Config.Delays.EXTRA_LONG)

        log("📝 輸入密碼...")
        password_input = app_state.wait.until(
            EC.presence_of_element_located(Selectors.Login.PASSWORD_INPUT))
        password_input.send_keys(password)
        time.sleep(Config.Delays.EXTRA_LONG)

        log("🚀 點選登入按鈕...")
        from config import ElementFinder
        login_button = ElementFinder.find_clickable_element(
            app_state.driver, Selectors.Login.LOGIN_BUTTON)
        if not login_button:
            raise Exception("找不到登入按鈕")
        ElementFinder.safe_click(app_state.driver, login_button)
        log("✓ 登入成功!")
        time.sleep(Config.Delays.LONG)

        # ── 測試中案件 ──
        update_status("📂 進入測試中案件...")
        log("\n📂 點選「測試中案件」選單...")
        test_case_menu = app_state.wait.until(
            EC.element_to_be_clickable((By.XPATH, '//a[contains(text(), "測試中案件")]')))
        test_case_menu.click()
        log("✓ 已進入測試中案件頁面")
        time.sleep(Config.Delays.LONG)

        # ── 呼叫後端 API（資料分析用）──
        _api_mb     = mb_name     if search_type in ('mb',     'both') else ""
        _api_system = system_name if search_type in ('system', 'both') else ""
        from api_client import search_from_backend_api
        search_from_backend_api(account, password, _api_mb, _api_system)

        # ── 在瀏覽器中執行搜尋 ──
        update_status("🔍 填寫搜尋條件...")
        log(f"\n🔍 填寫搜尋條件（搜尋類型: {search_type}）...")
        if _api_mb:
            mb_input = app_state.wait.until(
                EC.presence_of_element_located((By.ID, "sMB")))
            mb_input.clear()
            mb_input.send_keys(_api_mb)
            log(f"  ✓ 已輸入 MB: {_api_mb}")
            time.sleep(Config.Delays.EXTRA_LONG)
        if _api_system:
            system_input = app_state.wait.until(
                EC.presence_of_element_located((By.ID, "sSystem")))
            system_input.clear()
            system_input.send_keys(_api_system)
            log(f"  ✓ 已輸入 System: {_api_system}")
            time.sleep(Config.Delays.EXTRA_LONG)

        log("🚀 點擊搜尋按鈕...")
        search_button = app_state.wait.until(
            EC.element_to_be_clickable((By.ID, "search")))
        search_button.click()
        log("✓ 已點擊搜尋按鈕")
        time.sleep(Config.Delays.MEDIUM)

        try:
            app_state.wait.until(
                EC.presence_of_element_located((By.XPATH, '//table//tr[td]')))
            log("✓ 搜尋結果表格已載入")
            time.sleep(Config.Delays.MEDIUM)
            if system_name:
                system_cells = app_state.driver.find_elements(
                    By.XPATH, f'//table//td[contains(text(), "{system_name}")]')
                if system_cells:
                    log(f"✓ 找到包含 '{system_name}' 的資料")
                else:
                    log(f"⚠️ 表格中未找到包含 '{system_name}' 的資料，將繼續驗證所有項目")
        except Exception as e:
            log(f"⚠️ 等待搜尋結果載入時發生錯誤: {str(e)[:50]}，繼續執行...")

        # ── 讀取所有結果行並篩選 ──
        update_status("🔎 尋找項目...")
        log("\n🔎 尋找所有需要處理的項目...")
        table_rows = app_state.driver.find_elements(By.XPATH, '//table//tr[td]')

        valid_rows = []
        log(f"\n🔍 驗證搜尋結果是否符合條件...")
        log(f"  搜尋條件: MB={mb_name or '無'}, System={system_name or '無'}")

        mb_column_idx = sys_column_idx = None
        try:
            header_row   = app_state.driver.find_element(
                By.XPATH, '//table//thead//tr | //table//tr[1]')
            header_cells = header_row.find_elements(By.XPATH, './/th | .//td')
            all_headers  = [c.text.strip() for c in header_cells]
            log(f"  📋 表頭欄位: {', '.join(all_headers)}")
            for idx, hc in enumerate(header_cells):
                ht = hc.text.strip().upper()
                if ('MB' in ht or '主機板' in ht) and 'SYSTEM' not in ht and '測試SKU' not in ht:
                    mb_column_idx = idx
                    log(f"  ✓ 找到 MB 欄位，索引: {idx}, 標題: '{hc.text.strip()}'")
                elif 'SYSTEM' in ht or '系統' in ht:
                    sys_column_idx = idx
                    log(f"  ✓ 找到 System 欄位，索引: {idx}, 標題: '{hc.text.strip()}'")
            if mb_column_idx is None and len(header_cells) > 1:
                mb_column_idx = 1
                log(f"  ! 使用預設位置，假設 MB 在索引 {mb_column_idx}")
            if sys_column_idx is None and len(header_cells) > 2:
                sys_column_idx = 2
                log(f"  ! 使用預設位置，假設 System 在索引 {sys_column_idx}")
        except Exception as e:
            log(f"  ! 讀取表頭時發生錯誤: {str(e)[:50]}")
            log("  ! 使用預設位置")
            mb_column_idx  = 1
            sys_column_idx = 2

        for row_idx, row in enumerate(table_rows, 1):
            try:
                cells    = row.find_elements(By.XPATH, './/td')
                row_mb   = ""
                row_sys  = ""

                if row_idx <= 3:
                    all_cell_values = [c.text.strip() for c in cells]
                    log(f"  🔍 第 {row_idx} 筆所有欄位值: {all_cell_values}")

                if mb_column_idx is not None and mb_column_idx < len(cells):
                    row_mb = cells[mb_column_idx].text.strip()
                    if row_idx <= 3:
                        log(f"  📌 第 {row_idx} 筆 - 從索引 {mb_column_idx} 讀取 MB: '{row_mb}'")

                if sys_column_idx is not None and sys_column_idx < len(cells):
                    row_sys = cells[sys_column_idx].text.strip()
                    if row_idx <= 3:
                        log(f"  📌 第 {row_idx} 筆 - 從索引 {sys_column_idx} 讀取 System: '{row_sys}'")

                if not row_mb or not row_sys:
                    for ci, cell in enumerate(cells):
                        ct = cell.text.strip()
                        if not row_mb and ('MC' in ct or ('MB' in ct.upper() and len(ct) > 2)):
                            row_mb = ct
                        if not row_sys:
                            if system_name and system_name.upper() in ct.upper():
                                row_sys = ct
                            elif ('B' in ct and '-' in ct and
                                  any(x in ct for x in ('C', 'X', 'Z', 'S', 'T'))):
                                row_sys = ct

                matches       = True
                match_reasons = []

                if mb_name:
                    if row_mb:
                        mb_match = (mb_name.upper() in row_mb.upper() or
                                    row_mb.upper() in mb_name.upper() or
                                    mb_name.upper() == row_mb.upper())
                        if not mb_match:
                            matches = False
                            log(f"  ✗ 第 {row_idx} 筆 - MB 不匹配: '{row_mb}' (期望: '{mb_name}')")
                    else:
                        matches = False
                        log(f"  ✗ 第 {row_idx} 筆 - 找不到 MB 欄位")

                if system_name:
                    if row_sys:
                        su = system_name.upper().strip()
                        ru = row_sys.upper().strip()
                        sys_match = (su == ru or su in ru or ru in su)
                        if not sys_match:
                            matches = False
                            log(f"  ✗ 第 {row_idx} 筆 - System 不匹配: '{row_sys}' (期望: '{system_name}')")
                        else:
                            match_reasons.append(f"System 匹配: '{row_sys}'")
                    else:
                        matches = False
                        log(f"  ✗ 第 {row_idx} 筆 - 找不到 System 欄位")

                if not mb_name and not system_name:
                    matches = True
                    log(f"  ✓ 第 {row_idx} 筆 - 未設定搜尋條件，包含所有項目")

                if matches:
                    valid_rows.append((row_idx, row, row_mb, row_sys))
                    if match_reasons:
                        mb_info  = row_mb  or 'N/A'
                        sys_info = row_sys or 'N/A'
                        log(f"  ✓ 第 {row_idx} 筆符合條件 - MB: {mb_info}, System: {sys_info}")
                    else:
                        log(f"  ✓ 第 {row_idx} 筆符合條件 - MB: {row_mb or 'N/A'}, System: {row_sys or 'N/A'}")
                else:
                    log(f"  ⚠️ 第 {row_idx} 筆不符合搜尋條件，將跳過")
            except Exception as e:
                log(f"  ! 驗證第 {row_idx} 筆時發生錯誤: {str(e)[:50]}，將包含此項目")
                valid_rows.append((row_idx, row, "", ""))

        total_items = len(valid_rows)
        log(f"\n✓ 找到 {total_items} 個符合條件的項目需要處理")
        if total_items == 0:
            log("\n✗ 沒有找到任何符合搜尋條件的項目!")
            messagebox.showwarning(
                "警告",
                f"沒有找到符合條件的項目\n搜尋條件: MB={mb_name or '無'}, System={system_name or '無'}")
            return

        # ════════════════════════════════════════════════
        #  逐項處理
        # ════════════════════════════════════════════════
        time.sleep(Config.Delays.EXTRA_LONG)
        for item_idx, (original_index, row, row_mb, row_sys) in enumerate(valid_rows):
            edit_button_clicked = False
            update_status(f"⚙️ 處理第 {item_idx + 1}/{total_items} 個項目...")
            update_progress(item_idx, total_items)
            log(f"\n{'='*60}")
            log(f"📌 處理第 {item_idx + 1}/{total_items} 個項目 (原始索引: {original_index})")
            if row_mb or row_sys:
                log(f"   項目資訊: MB={row_mb or 'N/A'}, System={row_sys or 'N/A'}")
            log(f"{'='*60}")
            time.sleep(1)

            # ── 找並點擊編輯按鈕 ──
            try:
                edit_button = None
                edit_selectors = [
                    './/button[@title="修改"]',
                    './/button[contains(@title, "修改")]',
                    './/button[contains(@data-original-title, "修改")]',
                    './/button[@name="edit"]',
                    './/button[contains(@class, "fa-pencil")]',
                    './/button[contains(@class, "fa-edit")]',
                    './/i[contains(@class, "fa-pencil")]/parent::button',
                    './/i[contains(@class, "fa-edit")]/parent::button',
                    './/td[last()]//button[2]',
                    './/td[contains(@class, "action")]//button[2]',
                ]
                for selector in edit_selectors:
                    try:
                        buttons = row.find_elements(By.XPATH, selector)
                        if buttons:
                            edit_button = buttons[0]
                            log(f"  ✓ 使用選擇器找到編輯按鈕: {selector[:50]}...")
                            break
                    except Exception:
                        continue

                if not edit_button:
                    try:
                        all_buttons = row.find_elements(
                            By.XPATH, './/button | .//a[contains(@class, "btn")]')
                        if len(all_buttons) >= 2:
                            edit_button = all_buttons[1]
                            log(f"  ✓ 使用位置方式找到編輯按鈕（第2個按鈕）")
                        elif len(all_buttons) == 1:
                            edit_button = all_buttons[0]
                            log(f"  ✓ 使用位置方式找到編輯按鈕（唯一按鈕）")
                    except Exception:
                        pass

                if not edit_button:
                    log("✗ 找不到編輯按鈕，跳過此項目")
                    continue

                log(f"\n🖱️  點選第 {item_idx + 1} 個項目的修改按鈕...")
                app_state.driver.execute_script(
                    "arguments[0].scrollIntoView({block: 'center'});", edit_button)
                time.sleep(0.5)
                try:
                    edit_button.click()
                except Exception:
                    app_state.driver.execute_script("arguments[0].click();", edit_button)
                log(f"  ✓ 已開啟第 {item_idx + 1} 個項目的編輯視窗")
                edit_button_clicked = True
                time.sleep(1.5)
            except Exception as e:
                log(f"  ✗ 點選失敗: {e}")
                continue

            # ── 逐 Tab 填寫 ──
            for tab_index, tab_name in enumerate(selected_tabs):
                log(f"\n📑 處理 {tab_name} Tab ({tab_index + 1}/{len(selected_tabs)})...")
                update_status(f"⚙️ 項目 {item_idx+1}/{total_items} - 填寫 {tab_name}...")
                try:
                    tab_button = app_state.wait.until(EC.element_to_be_clickable(
                        (By.XPATH, f'//button[contains(text(), "{tab_name}")]')))
                    tab_button.click()
                    time.sleep(1.5)
                    log(f"✓ 已切換到 {tab_name} Tab")
                except Exception as e:
                    log(f"✗ 找不到 {tab_name} Tab: {e}")
                    continue

                devices_to_fill = app_state.selected_devices.get(tab_name, [])
                if devices_to_fill:
                    log(f"📋 開始處理 {len(devices_to_fill)} 個勾選的設備...")

                    for device_idx, device in enumerate(devices_to_fill, 1):
                        try:
                            priority     = device.get('Priority', 'N/A')
                            product_name = device.get('Product Name', 'N/A')
                            # 本台/本分頁要套用的值（每分頁 OS/測試工具/燒錄 + 每台 Result）
                            cur_os, cur_test_tool, cur_burn = _fields_for_tab(tab_name)
                            cur_result = _result_for_device(tab_name, device)
                            cur_remark = _remark_for_device(tab_name, device)
                            log(f"\n  [{device_idx}/{len(devices_to_fill)}] 處理設備: "
                                f"Priority={priority}, Product={product_name[:50]}")
                            log(f"      本台設定 → OS={cur_os or '無'}, 測試工具={cur_test_tool or '無'}, "
                                f"Result={cur_result or '無'}")
                            time.sleep(1)

                            # 找設備行
                            tables = app_state.driver.find_elements(
                                By.XPATH,
                                '//table[.//th[contains(text(), "Priority")] and '
                                './/th[contains(text(), "Product Name")]]')
                            device_row = None
                            for table in tables:
                                try:
                                    if not table.is_displayed():
                                        continue
                                    header_row   = table.find_element(
                                        By.XPATH, './/thead//tr | .//tr[1]')
                                    header_cells = header_row.find_elements(By.XPATH, './/th | .//td')
                                    headers      = [c.text.strip() for c in header_cells]
                                    pri_idx  = next((i for i,h in enumerate(headers)
                                                     if h.lower() == 'priority'), None)
                                    pn_idx   = next((i for i,h in enumerate(headers)
                                                     if 'product' in h.lower()
                                                     and 'name' in h.lower()), None)
                                    if pri_idx is None or pn_idx is None:
                                        continue
                                    rows = table.find_elements(
                                        By.XPATH, './/tbody//tr[td] | .//tr[td][position()>1]')
                                    for r in rows:
                                        cells = r.find_elements(By.XPATH, './/td')
                                        if (pri_idx < len(cells) and pn_idx < len(cells)
                                                and cells[pri_idx].text.strip() == priority
                                                and cells[pn_idx].text.strip() == product_name):
                                            device_row = r
                                            log("  ✓ 找到設備行")
                                            break
                                    if device_row:
                                        break
                                except Exception:
                                    continue

                            if not device_row:
                                log(f"  ✗ 找不到設備行，跳過此設備")
                                continue

                            # 找齒輪按鈕
                            gear_button = None
                            gear_selectors = [
                                './/td[last()]//button[2]',
                                './/button//i[contains(@class, "fa-cog")]/ancestor::button',
                                './/button//i[contains(@class, "fa-gear")]/ancestor::button',
                                './/button[@title="修改" or @title="編輯"]',
                            ]
                            for selector in gear_selectors:
                                try:
                                    buttons = device_row.find_elements(By.XPATH, selector)
                                    if buttons:
                                        button      = buttons[0]
                                        button_html = button.get_attribute('outerHTML')
                                        if 'fa-eye' not in button_html:
                                            gear_button = button
                                            break
                                except Exception:
                                    continue

                            if not gear_button:
                                log(f"  ✗ 找不到齒輪按鈕，跳過此設備")
                                continue

                            log(f"  🖱️ 點擊齒輪按鈕...")
                            app_state.driver.execute_script(
                                "arguments[0].scrollIntoView({block: 'center'});", gear_button)
                            time.sleep(0.5)
                            try:
                                gear_button.click()
                            except Exception:
                                app_state.driver.execute_script(
                                    "arguments[0].click();", gear_button)
                            log(f"  ✓ 已開啟設備編輯視窗")
                            time.sleep(1.5)

                            # ── 填寫 10 步驟 ──
                            log(f"  📝 開始填寫設備資料 "
                                "(順序: BIOS→OS→BMC→測試工具→FW→Driver→確認項目→Stage→Result→儲存)...")

                            if bios_version:
                                log(f"  ▶ 步驟 1/10: 填寫 BIOS 版本 = {bios_version}")
                                find_and_fill_field(app_state.driver, "BIOS版本", bios_version)
                                time.sleep(0.5)
                            else:
                                log(f"  ▶ 步驟 1/10: 跳過 BIOS 版本 (未填寫)")

                            if cur_os:
                                log(f"  ▶ 步驟 2/10: 填寫 OS 版本 = {cur_os}")
                                find_and_fill_field(app_state.driver, "OS版本", cur_os)
                                time.sleep(0.5)
                            else:
                                log(f"  ▶ 步驟 2/10: 跳過 OS 版本 (未填寫)")

                            if bmc_version:
                                log(f"  ▶ 步驟 3/10: 填寫 BMC 版本 = {bmc_version}")
                                find_and_fill_field(app_state.driver, "BMC版本", bmc_version)
                                time.sleep(0.5)
                            else:
                                log(f"  ▶ 步驟 3/10: 跳過 BMC 版本 (未填寫)")

                            if cur_test_tool:
                                log(f"  ▶ 步驟 4/10: 填寫測試工具 = {cur_test_tool}")
                                find_and_fill_field(app_state.driver, "測試工具", cur_test_tool)
                                time.sleep(0.5)
                            else:
                                log(f"  ▶ 步驟 4/10: 跳過測試工具 (未填寫)")

                            # 步驟 5: Card Tab 的韌體FW 由設備列旁輸入框個別填寫（左側FW欄反灰不填）
                            if tab_name == "Card":
                                log(f"  ▶ 步驟 5/10: Card Tab → 左側韌體FW已反灰，由各設備行旁輸入框個別填寫")
                            elif firmware:
                                log(f"  ▶ 步驟 5/10: 填寫設備 FW = {firmware}")
                                find_and_fill_field(app_state.driver, "韌體FW", firmware)
                                time.sleep(0.5)
                            else:
                                log(f"  ▶ 步驟 5/10: 跳過設備 FW (未填寫)")

                            if driver_version:
                                log(f"  ▶ 步驟 6/10: 填寫 Driver 版本 = {driver_version}")
                                find_and_fill_field(app_state.driver, "Driver", driver_version)
                                time.sleep(0.5)
                            else:
                                log(f"  ▶ 步驟 6/10: 跳過 Driver 版本 (未填寫)")

                            # ── 步驟 7: 確認項目（第一輪） ──
                            # 必須在 Slot 前對應網頁表單順序；若這輪有項目找不到，
                            # 記下來等 7.5 加完 Slot 列數觸發 re-render 後在 7.6 重試
                            log(f"  ▶ 步驟 7/10: 確認項目勾選（第一輪）")
                            burn_result = _handle_burn_items(cur_burn)

                            # ── 步驟 7.5: Card Slot + 韌體FW 填寫（確認項目後、Stage前）──
                            if tab_name == "Card":
                                try:
                                    from card_slot_manager import card_slot_manager
                                    if card_slot_manager.has_config():
                                        cfg_list = card_slot_manager.get_config()
                                        # 使用設備在 all_devices 裡的真實位置（_tab_idx）
                                        # 而非「第幾個被勾選的設備」，否則 card_fw_vars 對不到
                                        card_dev_idx = device.get('_tab_idx', device_idx - 1)
                                        card_cfg = (cfg_list[card_dev_idx]
                                                    if card_dev_idx < len(cfg_list)
                                                    else None)

                                        # 先填韌體 FW（input#fw）
                                        # 從 Card Tab 設備列旁的 FW 輸入框讀取
                                        fw_val = ""
                                        card_fw_vars = getattr(app_state, 'card_fw_vars', {})
                                        if card_dev_idx in card_fw_vars:
                                            fw_val = card_fw_vars[card_dev_idx].get().strip()
                                            # 備份 FW 值，reload 後 FW 輸入框可恢復
                                            if not hasattr(app_state, 'card_fw_backup'):
                                                app_state.card_fw_backup = {}
                                            app_state.card_fw_backup[card_dev_idx] = fw_val

                                        if fw_val:
                                            log(f"  ▶ 步驟 7.5a: 填寫 Card 韌體FW = {fw_val}")
                                            try:
                                                fw_inp = app_state.driver.find_element(
                                                    By.ID, "fw")
                                                app_state.driver.execute_script(
                                                    "arguments[0].scrollIntoView({block:'center'});",
                                                    fw_inp)
                                                fw_inp.clear()
                                                time.sleep(0.1)
                                                fw_inp.send_keys(fw_val)
                                                app_state.driver.execute_script(
                                                    "arguments[0].dispatchEvent("
                                                    "new Event('change',{bubbles:true}));",
                                                    fw_inp)
                                                log(f"     ✓ 韌體FW 填入成功: {fw_val}")
                                                time.sleep(0.3)
                                            except Exception as fw_e:
                                                log(f"     ✗ 韌體FW 填入失敗: {str(fw_e)[:60]}")
                                        else:
                                            log(f"  ▶ 步驟 7.5a: 此Card無獨立FW設定，跳過")

                                        # 填 Slot（所有 Card 共用同一套 slot_config）
                                        log(f"  ▶ 步驟 7.5b: 填寫 Card Slot")
                                        _fill_card_slots(app_state.driver, cfg_list)
                                    else:
                                        log(f"  ▶ 步驟 7.5: Card Slot+FW 未設定，跳過")
                                except Exception as e:
                                    log(f"  ▶ 步驟 7.5: Card Slot+FW 填寫失敗: {str(e)[:80]}")

                            # ── 步驟 7.6: 確認項目補勾 ──
                            # Slot 列數變動可能會導致網頁重新渲染 burn 區塊，
                            # 把第一輪找不到的項目重試一次。
                            try:
                                missing = (burn_result or {}).get('missing', [])
                                if missing:
                                    log(f"  ▶ 步驟 7.6: 確認項目補勾"
                                        f"（第一輪有 {len(missing)} 項未勾到，重試）")
                                    _handle_burn_items(cur_burn, only_items=missing)
                            except Exception as e:
                                log(f"  ▶ 步驟 7.6: 補勾失敗: {str(e)[:80]}")

                            # ── 步驟 8: Stage ──
                            if stage:
                                log(f"  ▶ 步驟 8/10: 選擇 Stage = {stage}")
                                try:
                                    stage_select = app_state.driver.find_element(By.ID, "stage")
                                    Select(stage_select).select_by_visible_text(stage)
                                    log(f"     ✓ 已選擇 Stage: {stage}")
                                    time.sleep(0.5)
                                except Exception as e:
                                    log(f"     ✗ 選擇 Stage 失敗: {str(e)[:50]}")
                            else:
                                log(f"  ▶ 步驟 8/10: 跳過 Stage (未選擇)")

                            # ── 步驟 9: Result ──
                            if cur_result:
                                log(f"  ▶ 步驟 9/10: 選擇 Result = {cur_result}")
                                try:
                                    result_select = app_state.driver.find_element(By.ID, "result")
                                    Select(result_select).select_by_visible_text(cur_result)
                                    log(f"     ✓ 已選擇 Result: {cur_result}")
                                    time.sleep(0.5)
                                except Exception as e:
                                    log(f"     ✗ 選擇 Result 失敗: {str(e)[:50]}")
                            else:
                                log(f"  ▶ 步驟 9/10: 跳過 Result (未選擇)")

                            # ── 步驟 9.5: 備註 ──
                            if cur_remark:
                                log(f"  ▶ 步驟 9.5: 填寫 備註 = {cur_remark[:40]}")
                                if _fill_remark_field(app_state.driver, cur_remark, log):
                                    log(f"     ✓ 備註 填入成功")
                                    time.sleep(0.3)
                                else:
                                    log(f"     ✗ 找不到備註欄位，已跳過（不影響其他步驟）")
                            else:
                                log(f"  ▶ 步驟 9.5: 跳過 備註 (未填寫)")

                            # ── 步驟 10: 儲存 ──
                            log(f"  ▶ 步驟 10/10: 儲存資料...")
                            try:
                                perform_save_and_confirm(item_idx, total_items)
                            except Exception as e:
                                log(f"     ✗ 儲存失敗: {str(e)[:50]}")

                        except Exception as e:
                            log(f"  ✗ 處理設備時發生錯誤: {str(e)[:100]}")
                            continue

                    log(f"✅ {tab_name} Tab 處理完成")
                    continue
                else:
                    log(f"⚠️ {tab_name} Tab 沒有勾選的設備，跳過")
                    continue

        # ── 完成統計 ──
        total_devices_filled = 0
        devices_summary      = []
        for tn in selected_tabs:
            cnt = len(app_state.selected_devices.get(tn, []))
            if cnt > 0:
                total_devices_filled += cnt
                devices_summary.append(f"{tn}({cnt})")

        update_status("✅ 全部完成!")
        update_progress(total_items, total_items)
        log("\n" + "="*60)
        log(f"🎉 所有項目處理完成! 共處理 {total_devices_filled} 個設備")
        if devices_summary:
            log(f"  詳細: {', '.join(devices_summary)}")
        log("="*60)

        summary_text = ', '.join(devices_summary) if devices_summary else ''
        messagebox.showinfo("完成", f"已完成處理 {total_devices_filled} 個設備!\n{summary_text}")

        # 自動 Reload 更新設備狀態（直接用 case_id，不重新搜尋），完成後登出
        log("\n🔄 自動更新設備狀態...")
        from device_reader import reload_current_case

        def _do_logout():
            """在背景執行緒執行登出，避免卡住 GUI"""
            def _logout_thread():
                try:
                    app_state.root.after(0, lambda: update_status("🚪 正在登出..."))
                    log("\n🚪 正在登出 QVL 網站...")
                    if app_state.driver:
                        app_state.driver.get(f"{Config.BASE_URL}/Sign/Logout")
                        time.sleep(1.0)
                    log("✓ 已登出")
                    app_state.root.after(0, lambda: update_status("✅ 完成並登出"))
                except Exception as e:
                    log(f"! 登出失敗（不影響結果）: {str(e)[:50]}")
            import threading as _th
            _th.Thread(target=_logout_thread, daemon=True).start()

        app_state.root.after(500, lambda: reload_current_case(on_done=_do_logout))

    except Exception as e:
        error_msg = f"執行失敗: {str(e)}"
        log(f"\n✗ {error_msg}")
        update_status("執行失敗")
        import traceback
        error_trace = traceback.format_exc()
        log(f"\n錯誤詳情:\n{error_trace}")
        messagebox.showerror("錯誤", error_msg)
        traceback.print_exc()


# ── 輔助函式 ──────────────────────────────────────────────────────────────────

def _fill_remark_field(driver, text, log):
    """填寫網站『備註』欄位。

    各治具/頁面備註欄位的 id 不一定相同，故不寫死。
    依序嘗試多種定位策略，命中即填，全部失敗回傳 False（不影響其他步驟）：
      1. 直接 id/name = remark / Remark / note / memo（常見命名）
      2. 由含「備註」字樣的 <label> 用 for 屬性連到輸入框
      3. 找含「備註」文字的儲存格/容器，取其相鄰或內部的 textarea/input
    『官網註解』不會被誤選（策略 2、3 比對的是「備註」字樣本身）。
    """
    def _set(el):
        try:
            driver.execute_script(
                "arguments[0].scrollIntoView({block:'center'});", el)
            el.clear()
            time.sleep(0.1)
            el.send_keys(text)
            driver.execute_script(
                "arguments[0].dispatchEvent(new Event('input',{bubbles:true}));"
                "arguments[0].dispatchEvent(new Event('change',{bubbles:true}));",
                el)
            return True
        except Exception:
            return False

    # 策略 1：常見 id / name
    for by, val in [(By.ID, "remark"), (By.NAME, "remark"),
                    (By.ID, "Remark"), (By.NAME, "Remark"),
                    (By.ID, "note"), (By.NAME, "note"),
                    (By.ID, "memo"), (By.NAME, "memo")]:
        try:
            el = driver.find_element(by, val)
            if el.is_displayed() and _set(el):
                return True
        except Exception:
            pass

    # 策略 2：<label>備註</label> → for 指向的輸入框
    try:
        lbl = driver.find_element(
            By.XPATH, '//label[contains(normalize-space(.), "備註")]')
        for_id = lbl.get_attribute("for")
        if for_id:
            el = driver.find_element(By.ID, for_id)
            if _set(el):
                return True
    except Exception:
        pass

    # 策略 3：含「備註」文字的元素 → 同列/相鄰容器內的 textarea 或 input
    try:
        anchors = driver.find_elements(
            By.XPATH,
            '//*[contains(normalize-space(text()), "備註") '
            'and not(contains(normalize-space(text()), "官網"))]')
        for anchor in anchors:
            for xp in ('./following-sibling::*//textarea',
                       './following-sibling::*//input',
                       '../following-sibling::*//textarea',
                       '../following-sibling::*//input',
                       '..//textarea', '..//input',
                       '../..//textarea', '../..//input'):
                try:
                    el = anchor.find_element(By.XPATH, xp)
                    if el.is_displayed() and _set(el):
                        return True
                except Exception:
                    continue
    except Exception:
        pass

    return False


def _get_selected_for_tab(tab_name):
    """取得指定 Tab 的已勾選設備（含 _tab_idx 供 Card FW 對應用）"""
    if (tab_name not in app_state.device_checkboxes or
            tab_name not in app_state.all_devices):
        return []
    selected = []
    for idx, var in app_state.device_checkboxes[tab_name].items():
        if var.get() and idx < len(app_state.all_devices[tab_name]):
            device = dict(app_state.all_devices[tab_name][idx])  # 複製避免污染原始資料
            device['_tab_idx'] = idx  # 記錄在 all_devices 中的真實位置
            selected.append(device)
    return selected


def _handle_burn_items(burn_items, only_items=None):
    """
    勾選確認項目 — 完整 5 種方法

    Parameters
    ----------
    burn_items : dict[str, bool]
        e.g. {'Stress 30min': True, 'BIOS info': False, ...}
    only_items : list[str] | None
        若提供，只處理這個清單裡的項目（用於補勾）；None = 全部都跑。

    Returns
    -------
    dict
        {'checked': [<item_name>, ...], 'missing': [<item_name>, ...]}
    """
    # 過濾出需要勾選的項目（值為 True 的）
    targets = [name for name, v in burn_items.items() if v]
    if only_items is not None:
        # 補勾模式：只處理 only_items 裡的
        only_set = set(only_items)
        targets = [n for n in targets if n in only_set]

    if not targets:
        log(f"     (無確認項目需要勾選)")
        return {'checked': [], 'missing': []}

    burn_items_mapping = {
        'Stress 30min':         ['Stress 30min','Stress30min','stress 30min','stress30min'],
        'BIOS info':            ['BIOS info','BIOSinfo','bios info','biosinfo'],
        'POST info':            ['POST info','POSTinfo','post info','postinfo'],
        'WebUI info':           ['WebUI info','WebUIinfo','webui info','webuiinfo'],
        'System info under OS': ['System info under OS','SysteminfounderOS',
                                 'system info under OS','systeminfounderOS'],
        'HDD LED':              ['HDD LED','HDDLED','hdd led','hddled'],
    }
    burn_checkbox_ids = {
        'Stress 30min':         ['cbxTestItem_0','stress30min','stress','chkStress',
                                 'stress30','chkStress30min','Stress30min','stress_30min'],
        'BIOS info':            ['cbxTestItem_1','biosInfo','biosinfo','chkBiosInfo',
                                 'bios','chkBios','BIOSinfo','bios_info'],
        'POST info':            ['cbxTestItem_2','postInfo','postinfo','chkPostInfo',
                                 'post','chkPost','POSTinfo','post_info'],
        'WebUI info':           ['cbxTestItem_3','webuiInfo','webuiinfo','chkWebuiInfo',
                                 'webui','chkWebui','WebUIinfo','webui_info'],
        'System info under OS': ['cbxTestItem_4','systemInfo','systeminfo','chkSystemInfo',
                                 'system','chkSystem','SysteminfounderOS',
                                 'system_info','systeminfounderOS'],
        'HDD LED':              ['cbxTestItem_5','hddLed','hddled','chkHddLed',
                                 'hdd','chkHdd','HDDLED','hdd_led'],
    }

    d = app_state.driver
    search_scope = d
    try:
        modals = d.find_elements(By.XPATH,
            '//div[contains(@class, "modal") and '
            '(contains(@class, "show") or @style[contains(., "display: block")])]')
        if modals:
            search_scope = modals[-1]
            log(f"     ℹ️  在 modal 中尋找確認項目")
    except Exception:
        pass

    checked_count = 0
    checked_list  = []
    missing_list  = []
    for item_name, possible_ids in burn_checkbox_ids.items():
        if item_name not in targets:
            continue
        if not burn_items.get(item_name):
            continue
        found = False

        # 方法1: ID
        for item_id in possible_ids:
            try:
                checkbox = search_scope.find_element(By.ID, item_id)
                if checkbox.is_displayed():
                    d.execute_script("arguments[0].scrollIntoView({block:'center'});", checkbox)
                    time.sleep(0.5)
                    if not checkbox.is_selected():
                        try: checkbox.click()
                        except Exception: d.execute_script("arguments[0].click();", checkbox)
                    log(f"     ✓ 已勾選 {item_name} (ID: {item_id})")
                    checked_count += 1; found = True; time.sleep(0.3); break
            except Exception: pass

        # 方法2: NAME
        if not found:
            for item_id in possible_ids:
                try:
                    checkbox = search_scope.find_element(By.NAME, item_id)
                    if checkbox.is_displayed():
                        d.execute_script("arguments[0].scrollIntoView({block:'center'});", checkbox)
                        time.sleep(0.5)
                        if not checkbox.is_selected():
                            try: checkbox.click()
                            except Exception: d.execute_script("arguments[0].click();", checkbox)
                        log(f"     ✓ 已勾選 {item_name} (NAME: {item_id})")
                        checked_count += 1; found = True; time.sleep(0.3); break
                except Exception: pass

        # 方法3: label 文字
        if not found:
            label_texts = [item_name, item_name.lower(), item_name.replace(" ", "").lower()]
            for lt in label_texts:
                try:
                    label = search_scope.find_element(By.XPATH,
                        f'//label[contains(text(), "{lt}")] | //label[contains(., "{lt}")]')
                    label_for = label.get_attribute('for')
                    if label_for:
                        checkbox = search_scope.find_element(By.ID, label_for)
                        if checkbox.is_displayed():
                            d.execute_script("arguments[0].scrollIntoView({block:'center'});", checkbox)
                            time.sleep(0.5)
                            if not checkbox.is_selected():
                                try: checkbox.click()
                                except Exception: d.execute_script("arguments[0].click();", checkbox)
                            log(f"     ✓ 已勾選 {item_name} (透過 label: {lt})")
                            checked_count += 1; found = True; time.sleep(0.3); break
                    try:
                        checkbox = label.find_element(By.XPATH,
                            './following-sibling::input[@type="checkbox"][1] | '
                            './following::input[@type="checkbox"][1]')
                        if checkbox.is_displayed():
                            d.execute_script("arguments[0].scrollIntoView({block:'center'});", checkbox)
                            time.sleep(0.3)
                            if not checkbox.is_selected():
                                try: checkbox.click()
                                except Exception: d.execute_script("arguments[0].click();", checkbox)
                            log(f"     ✓ 已勾選 {item_name} (透過 label 的下一個 checkbox)")
                            checked_count += 1; found = True; time.sleep(0.3); break
                    except Exception: pass
                except Exception: pass

        # 方法4: 文字內容
        if not found:
            try:
                text_elems = search_scope.find_elements(By.XPATH,
                    f'//*[contains(text(), "{item_name}") or contains(text(), "{item_name.lower()}")]')
                for te in text_elems:
                    try:
                        parent   = te.find_element(By.XPATH, './..')
                        checkbox = parent.find_element(By.XPATH, './/input[@type="checkbox"]')
                        if checkbox.is_displayed():
                            d.execute_script("arguments[0].scrollIntoView({block:'center'});", checkbox)
                            time.sleep(0.3)
                            if not checkbox.is_selected():
                                try: checkbox.click()
                                except Exception: d.execute_script("arguments[0].click();", checkbox)
                            log(f"     ✓ 已勾選 {item_name} (透過文字內容)")
                            checked_count += 1; found = True; time.sleep(0.3); break
                    except Exception: continue
            except Exception: pass

        # 方法5: 掃描所有 form-check-input checkbox
        if not found:
            try:
                name_variants = burn_items_mapping.get(item_name, [item_name])
                all_cbs = search_scope.find_elements(By.XPATH,
                    './/input[@type="checkbox" and @class="form-check-input"]')
                log(f"  ℹ️  掃描到 {len(all_cbs)} 個 checkbox")
                for chk in all_cbs:
                    try:
                        chk_id = chk.get_attribute('id') or ''
                        try:
                            label    = search_scope.find_element(By.XPATH, f'.//label[@for="{chk_id}"]')
                            lbl_text = label.text.strip()
                            for variant in name_variants:
                                if variant.lower() in lbl_text.lower() or lbl_text.lower() in variant.lower():
                                    if chk.is_displayed():
                                        d.execute_script("arguments[0].scrollIntoView({block:'center'});", chk)
                                        time.sleep(0.3)
                                        if not chk.is_selected():
                                            try: chk.click()
                                            except Exception: d.execute_script("arguments[0].click();", chk)
                                        log(f"  ✓ 已勾選 {item_name} (掃描 checkbox，ID: {chk_id}, Label: {lbl_text})")
                                        checked_count += 1; found = True; time.sleep(0.3); break
                        except Exception: pass
                        if found: break
                    except Exception: continue
            except Exception as e:
                log(f"  ! 方法5掃描失敗: {str(e)[:50]}")

        if found:
            checked_list.append(item_name)
        else:
            missing_list.append(item_name)
            log(f"     ✗ 找不到 {item_name} 勾選框")

    total_targets = len(targets)
    mode_tag = "（補勾）" if only_items is not None else ""
    log(f"  📊 確認項目勾選完成{mode_tag}：已勾選 {checked_count}/{total_targets} 個項目")
    if missing_list:
        log(f"     未勾到: {missing_list}")
    return {'checked': checked_list, 'missing': missing_list}


# ══════════════════════════════════════════════════════════════════
#  Card Slot 自動填寫 v8
#
#  修正重點（依截圖問題）：
#  1. Slot位置不填 → 改用 ActionChains 真實鍵盤模擬，框架一定接收得到
#  2. 列數不夠    → 新增後明確等待 DOM 變化確認成功，不夠就重試
#  3. 每次填入前  → 重新抓 rows 避免 stale element
# ══════════════════════════════════════════════════════════════════


def _fill_card_slots(driver, slot_config):
    """
    Card Slot 精確版（依 DevTools 截圖確認的真實 HTML 結構）

    網頁真實結構：
      <div id="slotDetail" class="col-12">
        <button id="addSlot">新增</button>
        <button id="reduceSlot">減少</button>

        <!-- 每個 Slot 列 -->
        <div class="input-group">
          <span class="input-group-text">Slot</span>
          <select name="slotType"   class="form-select">PCIe/OCP</select>
          <span class="input-group-text">Slot位置</span>
          <input name="slotPos"     type="number" min="0" class="form-control">
          <span class="input-group-text">測試結果</span>
          <select name="slotResult" class="form-select">P/F/X</select>
        </div>
        ...
      </div>
    """
    if not slot_config:
        return

    from selenium.webdriver.common.action_chains import ActionChains
    from selenium.webdriver.common.keys import Keys

    target = len(slot_config)

    # ══════════════════════════════════════════════════════════════
    # STEP 1：讀取 GUI 設定
    # ══════════════════════════════════════════════════════════════
    log(f"  [Slot STEP 1] GUI 設定共 {target} 個 Slot")
    for i, cfg in enumerate(slot_config, 1):
        log(f"    [{i}] 類型={cfg.get('type','')}  "
            f"位置={cfg.get('position','')}  "
            f"結果={cfg.get('result','')}")

    # ── 精確工具：直接用 id/name 找元素 ──────────────────────────

    def get_container():
        """找 slotDetail 容器（優先用 ID）"""
        try:
            return driver.find_element(By.ID, "slotDetail")
        except Exception:
            pass
        # modal 內 fallback
        try:
            modals = driver.find_elements(
                By.XPATH,
                '//div[contains(@class,"modal") and '
                '(contains(@class,"show") or @style[contains(.,"display: block")])]')
            for m in reversed(modals):
                try:
                    return m.find_element(By.ID, "slotDetail")
                except Exception:
                    pass
        except Exception:
            pass
        return None

    def get_slot_rows():
        """精確取得所有 Slot 列（#slotDetail 內的 .input-group）"""
        container = get_container()
        if container:
            try:
                rows = container.find_elements(
                    By.CSS_SELECTOR, "div.input-group")
                return rows
            except Exception:
                pass
        # fallback：全頁找含 slotType select 的容器
        try:
            return driver.find_elements(
                By.XPATH,
                '//div[contains(@class,"input-group") and '
                './/select[@name="slotType"]]')
        except Exception:
            return []

    def get_count():
        return len(get_slot_rows())

    def click_btn(btn_id):
        """精確點擊 addSlot / reduceSlot（用 ID 找，最可靠）"""
        try:
            btn = driver.find_element(By.ID, btn_id)
            driver.execute_script(
                "arguments[0].scrollIntoView({block:'center'});", btn)
            time.sleep(0.15)
            btn.click()
            return True
        except Exception:
            pass
        # fallback: 在容器內找
        try:
            container = get_container()
            if container:
                btn = container.find_element(By.ID, btn_id)
                btn.click()
                return True
        except Exception:
            pass
        return False

    # ══════════════════════════════════════════════════════════════
    # STEP 2：偵測網頁目前 Slot 列數
    # ══════════════════════════════════════════════════════════════
    current = get_count()
    log(f"  [Slot STEP 2] 網頁目前 {current} 個 Slot 列（#slotDetail .input-group）")

    # ══════════════════════════════════════════════════════════════
    # STEP 3：比較差值，調整列數
    # ══════════════════════════════════════════════════════════════
    diff = target - current
    log(f"  [Slot STEP 3] GUI={target}  網頁={current}  差值={diff:+d}")

    if diff > 0:
        log(f"    需新增 {diff} 列 → 點擊 #addSlot")
        added = 0
        fail = 0
        while added < diff:
            cur = get_count()
            if cur >= target:
                log(f"    ✓ 已達目標（{cur} 列）")
                break
            before = cur
            ok = click_btn("addSlot")
            if not ok:
                fail += 1
                log(f"    ! 找不到 #addSlot 按鈕（第 {fail} 次）")
                if fail >= 3:
                    log(f"    ✗ 連續 3 次失敗，停止")
                    break
                time.sleep(1.0)
                continue
            fail = 0
            # 等待 DOM 更新（最多 3 秒）
            confirmed = False
            for _ in range(12):
                time.sleep(0.25)
                after = get_count()
                if after > before:
                    added += 1
                    confirmed = True
                    log(f"    ✓ 新增成功 {before}→{after} 列（{added}/{diff}）")
                    break
            if not confirmed:
                log(f"    ⚠ 點擊後列數無變化，重試…")

    elif diff < 0:
        log(f"    需減少 {abs(diff)} 列 → 點擊 #reduceSlot")
        removed = 0
        while removed < abs(diff):
            cur = get_count()
            if cur <= target:
                log(f"    ✓ 已達目標（{cur} 列）")
                break
            before = cur
            ok = click_btn("reduceSlot")
            if not ok:
                log(f"    ! 找不到 #reduceSlot 按鈕，停止")
                break
            for _ in range(12):
                time.sleep(0.25)
                if get_count() < before:
                    removed += 1
                    log(f"    ✓ 減少成功 {before}→{get_count()} 列")
                    break
    else:
        log(f"    ✓ 列數已符合（{current} 列）")

    final = get_count()
    log(f"  [Slot STEP 3 完成] 網頁 {final} 列 / 目標 {target} 列")
    time.sleep(0.4)

    # ══════════════════════════════════════════════════════════════
    # STEP 4：逐列填入（用精確 name 屬性定位）
    # ══════════════════════════════════════════════════════════════
    rows = get_slot_rows()
    fill_n = min(target, len(rows))
    log(f"  [Slot STEP 4] 開始填入 {fill_n} 列")

    # Slot 類型映射（網頁 select name="slotType" 的 option value/text）
    TYPE_MAP = {
        "PCIe": ["PCIe", "P", "pcie"],
        "OCP":  ["OCP",  "C", "O",   "ocp"],
    }
    # 結果映射（select name="slotResult"）
    RES_MAP = {
        "P": ["P", "Pass", "PASS"],
        "F": ["F", "Fail", "FAIL"],
        "X": ["X", "NT",   "N/T"],
    }

    def try_select(sel_el, value, vmap):
        candidates = vmap.get(value, [value])
        try:
            s = Select(sel_el)
            for c in candidates:
                try: s.select_by_visible_text(c); return True
                except Exception: pass
            for c in candidates:
                try: s.select_by_value(c); return True
                except Exception: pass
        except Exception:
            pass
        # JS option 部分匹配
        try:
            for opt in sel_el.find_elements(By.XPATH, './/option'):
                t = opt.text.strip()
                for c in candidates:
                    if c.lower() in t.lower():
                        driver.execute_script(
                            "arguments[0].selected=true;"
                            "arguments[0].parentElement.dispatchEvent("
                            "new Event('change',{bubbles:true}));", opt)
                        return True
        except Exception:
            pass
        return False

    def fill_number_input(inp_el, value):
        """
        填入 type="number" 的 input（name="slotPos"）
        用 ActionChains 真實鍵盤輸入，確保 Vue/React 接收
        """
        try:
            driver.execute_script(
                "arguments[0].scrollIntoView({block:'center'});", inp_el)
            time.sleep(0.1)

            # ActionChains：點擊 → Ctrl+A → Delete → 輸入數字
            ac = ActionChains(driver)
            ac.click(inp_el)
            ac.key_down(Keys.CONTROL).send_keys('a').key_up(Keys.CONTROL)
            ac.send_keys(Keys.DELETE)
            ac.send_keys(str(value))
            ac.perform()
            time.sleep(0.2)

            # 驗證是否成功
            actual = inp_el.get_attribute('value') or ''
            if actual.strip() == str(value):
                return True

            # fallback：clear + send_keys
            inp_el.clear()
            time.sleep(0.05)
            inp_el.send_keys(str(value))
            time.sleep(0.1)
            actual2 = inp_el.get_attribute('value') or ''
            return actual2.strip() == str(value)

        except Exception as e:
            log(f"      ✗ 位置填寫例外: {str(e)[:60]}")
            return False

    ok_count = 0
    for i in range(fill_n):
        cfg       = slot_config[i]
        slot_type = cfg.get("type",     "")
        slot_pos  = cfg.get("position", "")
        slot_res  = cfg.get("result",   "")

        log(f"    [{i+1}/{fill_n}] 類型={slot_type}  位置={slot_pos}  結果={slot_res}")

        # ★ 每次填入前重新抓（避免 stale element）
        rows = get_slot_rows()
        if i >= len(rows):
            log(f"      ⚠ 只有 {len(rows)} 列，跳過第 {i+1} 列")
            continue

        row = rows[i]
        try:
            driver.execute_script(
                "arguments[0].scrollIntoView({block:'center'});", row)
            time.sleep(0.2)
        except Exception:
            pass

        # 1. 精確找 select[name="slotType"]
        t_ok = False
        if slot_type:
            try:
                sel_type = row.find_element(
                    By.CSS_SELECTOR, 'select[name="slotType"]')
                t_ok = try_select(sel_type, slot_type, TYPE_MAP)
                log(f"      slotType  {'✓' if t_ok else '✗'} ({slot_type})")
            except Exception:
                log(f"      slotType  ✗ 找不到 select[name='slotType']")
            time.sleep(0.25)

        # 2. 精確找 input[name="slotPos"]
        p_ok = False
        if slot_pos:
            try:
                inp_pos = row.find_element(
                    By.CSS_SELECTOR, 'input[name="slotPos"]')
                p_ok = fill_number_input(inp_pos, slot_pos)
                log(f"      slotPos   {'✓' if p_ok else '✗'} ({slot_pos})")
            except Exception:
                log(f"      slotPos   ✗ 找不到 input[name='slotPos']")
            time.sleep(0.2)

        # 3. 精確找 select[name="slotResult"]
        r_ok = False
        if slot_res:
            try:
                sel_res = row.find_element(
                    By.CSS_SELECTOR, 'select[name="slotResult"]')
                r_ok = try_select(sel_res, slot_res, RES_MAP)
                log(f"      slotResult{'✓' if r_ok else '✗'} ({slot_res})")
            except Exception:
                log(f"      slotResult✗ 找不到 select[name='slotResult']")
            time.sleep(0.25)

        if t_ok and p_ok and r_ok:
            ok_count += 1
            log(f"      ✓ 第 {i+1} 列完成")
        else:
            log(f"      ⚠ 第 {i+1} 列部分失敗 "
                f"(類型={'✓' if t_ok else '✗'} "
                f"位置={'✓' if p_ok else '✗'} "
                f"結果={'✓' if r_ok else '✗'})")

    log(f"  [Slot 完成] 成功 {ok_count}/{fill_n} 列")
