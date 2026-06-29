"""form_filler.py - find_and_fill_field 完整 7 種方法（原版完整移植）"""
import time
from selenium.webdriver.common.by import By
from config import Config
from log_utils import log


def find_and_fill_field(driver, field_name, value):
    """嘗試多種方式找到並填寫欄位（7 種方法）"""
    if not value:
        return False

    log(f"  🔍 開始填寫 {field_name}...")

    # 先捲動到 modal（若存在）
    try:
        modals = driver.find_elements(
            By.XPATH,
            '//div[contains(@class, "modal") and contains(@class, "show")] | '
            '//div[contains(@class, "modal") and @style[contains(., "display: block")]]')
        if modals:
            modal = modals[-1]
            driver.execute_script(
                "arguments[0].scrollIntoView({block: 'center'});", modal)
            time.sleep(0.5)
    except Exception:
        pass

    # 建立可能的 ID/NAME 候選清單
    possible_ids = [
        field_name.lower(),
        field_name.replace(" ", "").lower(),
        field_name.replace(" ", "_").lower(),
        field_name.replace(" ", "-").lower(),
        f"txt{field_name}",
        f"input{field_name}",
        f"txt{field_name.replace(' ', '')}",
        f"input{field_name.replace(' ', '')}",
        field_name,
        field_name.replace("版本", ""),
        field_name.replace("版本", "").lower(),
        "biosversion"    if "BIOS版本"  in field_name else None,
        "osversion"      if "OS版本"    in field_name else None,
        "bmcversion"     if "BMC版本"   in field_name else None,
        "testtool"       if "測試工具"   in field_name else None,
        "testtool"       if "測試工具"   in field_name else None,
        "test_tool"      if "測試工具"   in field_name else None,
        "testTool"       if "測試工具"   in field_name else None,
        "firmware"       if ("韌體FW" in field_name or "韌體" in field_name
                             or "設備FW" in field_name) else None,
        "fw"             if ("設備FW" in field_name or "韌體FW" in field_name) else None,
        "devicefw"       if "設備FW"    in field_name else None,
        "device_fw"      if "設備FW"    in field_name else None,
        "driverversion"  if ("Driver version" in field_name
                             or "driver" in field_name.lower()) else None,
        "driver_version" if "Driver version" in field_name else None,
        "driverVersion"  if "Driver version" in field_name else None,
    ]
    possible_ids = [x for x in possible_ids if x]

    label_texts = [
        field_name,
        field_name.replace("版本", ""),
        field_name.replace(" ", ""),
    ]

    # ── 方法1: By ID ──
    for pid in possible_ids:
        try:
            field = driver.find_element(By.ID, pid)
            if field.is_displayed():
                field.clear()
                time.sleep(0.3)
                field.send_keys(value)
                log(f"    ✓ 已填寫 {field_name}: {value} (ID: {pid})")
                time.sleep(0.3)
                return True
        except Exception:
            pass

    # ── 方法2: By NAME ──
    for pid in possible_ids:
        try:
            field = driver.find_element(By.NAME, pid)
            if field.is_displayed():
                field.clear()
                time.sleep(0.3)
                field.send_keys(value)
                log(f"    ✓ 已填寫 {field_name}: {value} (NAME: {pid})")
                time.sleep(0.3)
                return True
        except Exception:
            pass

    # ── 方法3: By label 文字 → for 屬性 or 下一個 input ──
    for lt in label_texts:
        try:
            label = driver.find_element(
                By.XPATH,
                f'//label[contains(text(), "{lt}")] | //label[contains(., "{lt}")]')
            label_for = label.get_attribute('for')
            if label_for:
                field = driver.find_element(By.ID, label_for)
                if field.is_displayed():
                    field.clear()
                    time.sleep(0.3)
                    field.send_keys(value)
                    log(f"      ✓ 已填寫 {field_name}: {value} (透過 label: {lt})")
                    time.sleep(Config.Delays.STANDARD)
                    return True
            try:
                field = label.find_element(
                    By.XPATH,
                    './following-sibling::input[1] | ./following::input[1]')
                if field.is_displayed():
                    field.clear()
                    time.sleep(0.3)
                    field.send_keys(value)
                    log(f"    ✓ 已填寫 {field_name}: {value} (透過 label 的下一個 input)")
                    time.sleep(0.3)
                    return True
            except Exception:
                pass
        except Exception:
            pass

    # ── 方法4: By placeholder ──
    for pid in possible_ids:
        try:
            field = driver.find_element(
                By.XPATH,
                f'//input[@placeholder="{pid}" or contains(@placeholder, "{field_name}")]')
            if field.is_displayed():
                field.clear()
                time.sleep(0.3)
                field.send_keys(value)
                log(f"    ✓ 已填寫 {field_name}: {value} (透過 placeholder)")
                time.sleep(0.3)
                return True
        except Exception:
            pass

    # ── 方法5: 在所有 modal 中以 ID / NAME / label 尋找 ──
    try:
        modals = driver.find_elements(By.XPATH, '//div[contains(@class, "modal")]')
        for modal in modals:
            for pid in possible_ids:
                try:
                    field = modal.find_element(By.ID, pid)
                    if field.is_displayed():
                        field.clear()
                        time.sleep(0.3)
                        field.send_keys(value)
                        log(f"    ✓ 已填寫 {field_name}: {value} (在 modal 中，ID: {pid})")
                        time.sleep(0.3)
                        return True
                except Exception:
                    pass
            for pid in possible_ids:
                try:
                    field = modal.find_element(By.NAME, pid)
                    if field.is_displayed():
                        field.clear()
                        time.sleep(0.3)
                        field.send_keys(value)
                        log(f"    ✓ 已填寫 {field_name}: {value} (在 modal 中，NAME: {pid})")
                        time.sleep(0.3)
                        return True
                except Exception:
                    pass
            for lt in label_texts:
                try:
                    label = modal.find_element(
                        By.XPATH,
                        f'.//label[contains(text(), "{lt}")] | .//label[contains(., "{lt}")]')
                    label_for = label.get_attribute('for')
                    if label_for:
                        field = modal.find_element(By.ID, label_for)
                        if field.is_displayed():
                            field.clear()
                            time.sleep(0.3)
                            field.send_keys(value)
                            log(f"    ✓ 已填寫 {field_name}: {value} (在 modal 中，透過 label: {lt})")
                            time.sleep(0.3)
                            return True
                    try:
                        field = label.find_element(
                            By.XPATH,
                            './following-sibling::input[1] | ./following::input[1]')
                        if field.is_displayed():
                            field.clear()
                            time.sleep(0.3)
                            field.send_keys(value)
                            log(f"    ✓ 已填寫 {field_name}: {value} (在 modal 中，透過 label 的下一個 input)")
                            time.sleep(0.3)
                            return True
                    except Exception:
                        pass
                except Exception:
                    pass
    except Exception:
        pass

    # ── 方法6: 廣泛 XPath（全頁）──
    try:
        field_selectors = [
            f'//label[contains(text(), "{field_name}")]/following::input[1]',
            f'//label[contains(., "{field_name}")]/following::input[1]',
            f'//td[contains(text(), "{field_name}")]/following::input[1]',
            f'//th[contains(text(), "{field_name}")]/following::input[1]',
            f'//div[contains(text(), "{field_name}")]/following::input[1]',
            f'//span[contains(text(), "{field_name}")]/following::input[1]',
        ]
        for selector in field_selectors:
            try:
                field = driver.find_element(By.XPATH, selector)
                if field.is_displayed() and field.tag_name == 'input':
                    field.clear()
                    time.sleep(0.3)
                    field.send_keys(value)
                    log(f"    ✓ 已填寫 {field_name}: {value} (透過 XPath: {selector[:50]}...)")
                    time.sleep(0.3)
                    return True
            except Exception:
                pass
    except Exception:
        pass

    # ── 方法7: 廣泛 XPath（在所有 modal 中）──
    try:
        modals = driver.find_elements(By.XPATH, '//div[contains(@class, "modal")]')
        for modal in modals:
            field_selectors = [
                f'.//label[contains(text(), "{field_name}")]/following::input[1]',
                f'.//label[contains(., "{field_name}")]/following::input[1]',
                f'.//td[contains(text(), "{field_name}")]/following::input[1]',
                f'.//th[contains(text(), "{field_name}")]/following::input[1]',
                f'.//div[contains(text(), "{field_name}")]/following::input[1]',
                f'.//span[contains(text(), "{field_name}")]/following::input[1]',
            ]
            for selector in field_selectors:
                try:
                    field = modal.find_element(By.XPATH, selector)
                    if field.is_displayed() and field.tag_name == 'input':
                        field.clear()
                        time.sleep(0.3)
                        field.send_keys(value)
                        log(f"    ✓ 已填寫 {field_name}: {value} (在 modal 中，透過 XPath: {selector[:50]}...)")
                        time.sleep(0.3)
                        return True
                except Exception:
                    pass
    except Exception:
        pass

    log(f"    ✗ 找不到 {field_name} 欄位")
    return False
