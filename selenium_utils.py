"""selenium_utils.py - Selenium 設備讀取（完整對應原版）"""
import time
from selenium.webdriver.common.by import By
from config import Config, app_state
from log_utils import log


def determine_table_type(driver, table):
    """判斷表格類型（Lan Cards 或 BlueField DPU Cards）"""
    try:
        try:
            parent = table.find_element(By.XPATH, './..')
            parent_text = parent.text
            if 'Lan Cards' in parent_text:
                lan_index       = parent_text.find('Lan Cards')
                bluefield_index = parent_text.find('BlueField')
                if bluefield_index == -1 or lan_index < bluefield_index:
                    return 'Lan Cards'
            if 'BlueField' in parent_text or 'DPU Cards' in parent_text:
                return 'BlueField DPU Cards'
        except Exception:
            pass

        try:
            first_data_row = table.find_element(
                By.XPATH, './/tbody//tr[td] | .//tr[td][position()>1]')
            cells        = first_data_row.find_elements(By.XPATH, './/td')
            header_row   = table.find_element(By.XPATH, './/thead//tr | .//tr[1]')
            header_cells = header_row.find_elements(By.XPATH, './/th | .//td')
            headers      = [cell.text.strip() for cell in header_cells]
            vendor_index = None
            for idx, header in enumerate(headers):
                if 'Vendor' in header or '廠商' in header:
                    vendor_index = idx
                    break
            if vendor_index is not None and vendor_index < len(cells):
                vendor_value = cells[vendor_index].text.strip()
                if vendor_value.upper() == 'NVIDIA':
                    return 'BlueField DPU Cards'
                elif vendor_value.upper() in ['BROADCOM', 'INTEL', 'MARVELL', 'QLOGIC']:
                    return 'Lan Cards'
        except Exception:
            pass

        try:
            first_data_row = table.find_element(
                By.XPATH, './/tbody//tr[td] | .//tr[td][position()>1]')
            cells        = first_data_row.find_elements(By.XPATH, './/td')
            header_row   = table.find_element(By.XPATH, './/thead//tr | .//tr[1]')
            header_cells = header_row.find_elements(By.XPATH, './/th | .//td')
            headers      = [cell.text.strip() for cell in header_cells]
            product_name_index = None
            for idx, header in enumerate(headers):
                if 'Product Name' in header or '產品名稱' in header:
                    product_name_index = idx
                    break
            if product_name_index is not None and product_name_index < len(cells):
                pn = cells[product_name_index].text.strip()
                if any(m in pn.upper() for m in ['MBF', 'B3220', 'B3221', 'BLUEFIELD']):
                    return 'BlueField DPU Cards'
        except Exception:
            pass

        table_text = table.text
        if '未借出' in table_text and '借出' in table_text:
            return 'BlueField DPU Cards'
        elif '未出' in table_text:
            return 'Lan Cards'
        if 'BlueField' in table_text or 'DPU' in table_text:
            return 'BlueField DPU Cards'
        return 'Lan Cards'
    except Exception as e:
        log(f"  ! 判斷表格類型時發生錯誤: {str(e)[:50]}")
        return 'Lan Cards'


def extract_table_data(driver, table, table_name="表格"):
    """提取表格中的 Priority、Product Name 和 Result（含齒輪按鈕位置）"""
    try:
        log(f"\n📊 開始讀取 {table_name} 的資料...")
        headers            = []
        priority_index     = None
        product_name_index = None
        result_index       = None

        try:
            header_row   = table.find_element(By.XPATH, './/thead//tr | .//tr[1]')
            header_cells = header_row.find_elements(By.XPATH, './/th | .//td')
            headers      = [cell.text.strip() for cell in header_cells if cell.text.strip()]
            log(f"  ✓ 找到 {len(headers)} 個欄位: {', '.join(headers)}")

            for idx, header in enumerate(headers):
                hl = header.lower().replace(" ", "").replace("_", "")
                if hl == "priority":
                    priority_index = idx
                    log(f"  ✓ 找到 Priority 欄位，索引: {idx}")
                elif "product" in hl and "name" in hl:
                    product_name_index = idx
                    log(f"  ✓ 找到 Product Name 欄位，索引: {idx}")
                elif hl in ("result", "結果"):
                    result_index = idx
                    log(f"  ✓ 找到 Result 欄位，索引: {idx}")

            if priority_index is None or product_name_index is None:
                log(f"  ⚠️ 警告：未找到 Priority 或 Product Name 欄位！")
                log(f"     找到的欄位: {', '.join(headers)}")
                return [], []
            if result_index is not None:
                log(f"  ℹ️ Result 欄位已啟用")
        except Exception as e:
            log(f"  ! 讀取表頭時發生錯誤: {str(e)[:50]}")
            return [], []

        data_rows = table.find_elements(
            By.XPATH, './/tbody//tr[td] | .//tr[td][position()>1]')
        log(f"  ✓ 找到 {len(data_rows)} 筆資料")

        all_data = []
        gear_selectors = [
            './/td[last()]//button[2]',
            './/button//i[contains(@class, "fa-cog")]/ancestor::button',
            './/button//i[contains(@class, "fa-gear")]/ancestor::button',
            './/button[contains(@class, "btn")]//i[contains(@class, "cog")]/parent::button',
            './/button[@title="修改" or @title="編輯"]',
            './/button[contains(@onclick, "edit")]',
        ]

        for row_idx, row in enumerate(data_rows, 1):
            try:
                cells        = row.find_elements(By.XPATH, './/td')
                priority     = cells[priority_index].text.strip()     if priority_index     < len(cells) else ""
                product_name = cells[product_name_index].text.strip() if product_name_index < len(cells) else ""
                result       = ""
                if result_index is not None and result_index < len(cells):
                    result = cells[result_index].text.strip()

                if not priority and not product_name:
                    continue

                row_data = {
                    'Priority':     priority,
                    'Product Name': product_name,
                    'Result':       result if result else 'N/A',
                }

                try:
                    gear_button = None
                    for idx, selector in enumerate(gear_selectors):
                        try:
                            buttons = row.find_elements(By.XPATH, selector)
                            if buttons:
                                button       = buttons[0]
                                button_html  = button.get_attribute('outerHTML')
                                button_title = button.get_attribute('title') or ''
                                if 'fa-eye' not in button_html and '匯出' not in button_title:
                                    gear_button = button
                                    if row_idx == 1:
                                        log(f"  🔧 找到齒輪按鈕 (選擇器 #{idx+1}: {selector[:50]})")
                                    break
                        except Exception as e:
                            if row_idx == 1:
                                log(f"  ! 選擇器 #{idx+1} 失敗: {str(e)[:30]}")
                            continue

                    if gear_button:
                        button_info = {'is_edit_button': True, 'row_index': row_idx}
                        try:
                            location = gear_button.location
                            size     = gear_button.size
                            button_info['position'] = {
                                'x': location['x'], 'y': location['y'],
                                'width': size['width'], 'height': size['height'],
                            }
                        except Exception:
                            pass
                        row_data['齒輪按鈕位置'] = {
                            'priority':     priority,
                            'product_name': product_name,
                            'row_index':    row_idx,
                            'button_info':  button_info,
                        }
                        if row_idx <= 3:
                            log(f"  ✓ 第 {row_idx} 筆 - Priority: {priority}, Product: {product_name[:50]}")
                    else:
                        if row_idx <= 3:
                            log(f"  ⚠️ 第 {row_idx} 筆 - Priority: {priority}, Product: {product_name[:50]} (未找到齒輪按鈕)")
                except Exception as e:
                    if row_idx <= 3:
                        log(f"  ! 第 {row_idx} 筆尋找齒輪按鈕時發生錯誤: {str(e)[:50]}")

                all_data.append(row_data)
            except Exception as e:
                log(f"  ✗ 讀取第 {row_idx} 筆資料失敗: {str(e)[:50]}")
                continue

        log(f"✅ 成功讀取 {len(all_data)} 筆資料")
        if all_data:
            log(f"\n📋 設備資訊摘要（前5筆）:")
            for idx, row in enumerate(all_data[:5], 1):
                has_gear = '齒輪按鈕位置' in row
                status   = "✓ 有齒輪按鈕" if has_gear else "⚠️ 無齒輪按鈕"
                log(f"  [{idx}] Priority: {row.get('Priority','N/A')} | "
                    f"Product: {row.get('Product Name','N/A')[:50]} | "
                    f"Result: {row.get('Result','N/A')} | {status}")
            if len(all_data) > 5:
                log(f"  ... 還有 {len(all_data) - 5} 筆資料")

        return all_data, headers
    except Exception as e:
        log(f"✗ 讀取表格資料失敗: {str(e)}")
        return [], []


def fetch_device_list(driver, wait, tab_name):
    """從當前 Tab 頁面（Modal）讀取設備列表"""
    try:
        log(f"  正在查找 {tab_name} Tab的表格...")
        time.sleep(3)

        tables = []
        try:
            log(f"  使用方法3: 在模態對話框中尋找包含 Priority 和 Product Name 的表格...")
            modal = driver.find_element(
                By.CSS_SELECTOR, '.modal.show, .modal.fade.show, #testCaseModal')
            if modal and modal.is_displayed():
                log(f"  ✓ 找到模態對話框")
                all_tables_in_modal = modal.find_elements(By.TAG_NAME, 'table')
                log(f"  找到 {len(all_tables_in_modal)} 個表格")
                for table in all_tables_in_modal:
                    try:
                        if not table.is_displayed():
                            continue
                        header_text = table.text.upper()
                        if 'PRIORITY' in header_text and 'PRODUCT NAME' in header_text:
                            tables.append(table)
                            log(f"  ✓ 找到包含 Priority 和 Product Name 的表格")
                    except Exception:
                        continue
                log(f"  ✓ 共找到 {len(tables)} 個符合條件的表格")
        except Exception as e:
            log(f"  ! 方法3失敗: {e}")

        if not tables:
            log(f"  ⊗ 未找到符合條件的表格（此Tab可能沒有設備數據）")
            app_state.all_devices[tab_name] = []
            return

        all_data = []
        for table_idx, table in enumerate(tables, 1):
            log(f"\n  分析第 {table_idx} 個表格...")
            try:
                rows = table.find_elements(By.XPATH, './/tbody//tr[td]')
                if not rows:
                    log(f"  ! 第 {table_idx} 個表格沒有數據行，跳過")
                    continue
                log(f"  ✓ 第 {table_idx} 個表格有 {len(rows)} 行數據")
                data, headers = extract_table_data(driver, table, f"{tab_name}_表格{table_idx}")
                if data:
                    log(f"  ✓ 第 {table_idx} 個表格成功提取 {len(data)} 筆數據")
                    all_data.extend(data)
                else:
                    log(f"  ! 第 {table_idx} 個表格提取失敗")
            except Exception as e:
                log(f"  ✗ 處理第 {table_idx} 個表格時發生錯誤: {e}")
                continue

        app_state.all_devices[tab_name] = all_data
        if all_data:
            log(f"✅ {tab_name} Tab 共讀取到 {len(all_data)} 個設備")
        else:
            log(f"⚠️ {tab_name} Tab 沒有找到設備數據（這是正常的，可能此案件不支援此類型設備）")

    except Exception as e:
        import traceback
        log(f"✗ 讀取 {tab_name} 設備列表失敗: {e}")
        log(f"詳細錯誤: {traceback.format_exc()}")
        app_state.all_devices[tab_name] = []
