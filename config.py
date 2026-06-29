"""config.py - 配置、常數、資料類、狀態管理"""
import os
os.environ['WDM_SSL_VERIFY'] = '0'

import warnings
warnings.filterwarnings('ignore', message='Unverified HTTPS request')
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

import logging
import logging.handlers
import threading
import time
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium import webdriver
from webdriver_manager.chrome import ChromeDriverManager

logging.getLogger('selenium').setLevel(logging.WARNING)
logging.getLogger('urllib3').setLevel(logging.WARNING)
logging.getLogger('webdriver_manager').setLevel(logging.WARNING)


def _app_dir():
    """程式資料夾：一般執行用原始碼目錄；打包成 EXE 時用 exe 實際所在目錄。
    （PyInstaller one-file 的 __file__ 指向會被刪除的暫存解壓夾，不能用來存設定檔）"""
    import sys
    if getattr(sys, 'frozen', False):
        return Path(sys.executable).parent
    return Path(__file__).parent


class Config:
    class Delays:
        SHORT      = 0.5
        MEDIUM     = 1.0
        STANDARD   = 2.0
        LONG       = 3.0
        EXTRA_LONG = 5.0
        PAGE_LOAD  = 5.0

    ELEMENT_WAIT_TIMEOUT = 30
    PAGE_LOAD_TIMEOUT    = 60
    BASE_URL   = "https://gcweb22.gigacomputing.com/QVL"
    LOGIN_URL  = f"{BASE_URL}/Sign/Login"
    SETTINGS_FILE = _app_dir() / "qvl_settings.json"
    LOGS_DIR      = _app_dir() / "logs"
    TAB_NAMES     = ["CPU", "Memory", "Storage", "Card", "USB3.0", "DVD", "Power", "TPM"]
    _cached_driver_path = None


class LogManager:
    def __init__(self):
        self.logger  = None
        self.handler = None

    def setup(self, file_path):
        try:
            logger = logging.getLogger('QVL')
            logger.setLevel(logging.INFO)
            for h in list(logger.handlers):
                logger.removeHandler(h)
            handler = logging.handlers.RotatingFileHandler(
                filename=str(file_path), encoding='utf-8',
                maxBytes=10*1024*1024, backupCount=5)
            fmt = logging.Formatter('[%(asctime)s] %(levelname)s: %(message)s', datefmt='%H:%M:%S')
            handler.setFormatter(fmt)
            logger.addHandler(handler)
            sh = logging.StreamHandler()
            sh.setFormatter(fmt)
            logger.addHandler(sh)
            self.logger  = logger
            self.handler = handler
            return logger
        except Exception:
            return None

    def close(self):
        if self.logger and self.handler:
            try:
                self.logger.removeHandler(self.handler)
                self.handler.close()
            except Exception:
                pass


class Selectors:
    class Login:
        ACCOUNT_INPUT  = (By.NAME, "account")
        PASSWORD_INPUT = (By.NAME, "password")
        LOGIN_BUTTON   = [
            (By.CSS_SELECTOR, "button[type='submit']"),
            (By.XPATH, "//button[contains(text(), '登入') or contains(text(), 'Login')]"),
            (By.ID, "btnLogin"),
        ]

    class Edit:
        BUTTON = [
            (By.XPATH, ".//button[@title='修改']"),
            (By.XPATH, ".//button[contains(@title, '修改')]"),
            (By.XPATH, ".//button[@name='edit']"),
            (By.XPATH, ".//button[contains(@class, 'fa-pencil')]"),
            (By.XPATH, ".//i[contains(@class, 'fa-pencil')]/ancestor::button"),
            (By.XPATH, ".//td[last()]//button[2]"),
            (By.XPATH, ".//button//i[contains(@class, 'fa-edit')]/ancestor::button"),
        ]

    class Modal:
        SAVE_BUTTON = [
            (By.ID, "save"),
            (By.XPATH, "//button[@id='save' and contains(@class, 'btn')]"),
            (By.XPATH, "//button[contains(@class, 'mainBtn') and contains(text(), '儲存')]"),
            (By.XPATH, "//button[contains(text(), '儲存')]"),
            (By.XPATH, "//button[contains(text(), '保存')]"),
        ]
        CONFIRM_BUTTON = [
            (By.XPATH, "//button[contains(@class, 'swal2-confirm') and contains(text(), '確定')]"),
            (By.XPATH, "//button[contains(@class, 'swal2-confirm')]"),
            (By.XPATH, "//button[contains(text(), '確定') and contains(@class, 'swal2')]"),
        ]
        CLOSE_BUTTON = (By.XPATH, "//button[@data-bs-dismiss='modal']")


class AppSettings:
    def __init__(self):
        self.account        = ""
        self.password       = ""
        self.mb_name        = ""
        self.system_name    = ""
        self.bios_version   = ""
        self.os_version     = ""
        self.bmc_version    = ""
        self.test_tool      = ""
        self.firmware       = ""
        self.driver_version = ""
        self.stage          = ""
        self.result         = ""
        self.burn_items     = {
            "stress": False, "bios_info": False, "post_info": False,
            "webui_info": False, "system_info": False, "hdd_led": False,
        }
        # 每分頁各自的測試資訊（OS版本/測試工具/燒錄項目）
        # 結構: { "CPU": {"os_version": "", "test_tool": "", "burn_items": {...}}, ... }
        # 空 dict 代表沿用上方的單一全域值（向下相容）
        self.tab_settings   = {}

    @staticmethod
    def from_dict(data):
        try:
            s = AppSettings()
            s.account        = str(data.get("account",        "")).strip()
            s.password       = str(data.get("password",       "")).strip()
            s.mb_name        = str(data.get("mb_name",        "")).strip()
            s.system_name    = str(data.get("system_name",    "")).strip()
            s.bios_version   = str(data.get("bios_version",   "")).strip()
            s.os_version     = str(data.get("os_version",     "")).strip()
            s.bmc_version    = str(data.get("bmc_version",    "")).strip()
            s.test_tool      = str(data.get("test_tool",      "")).strip()
            s.firmware       = str(data.get("firmware",       "")).strip()
            s.driver_version = str(data.get("driver_version", "")).strip()
            s.stage          = str(data.get("stage",          "")).strip()
            s.result         = str(data.get("result",         "")).strip()
            bi = data.get("burn_items", {})
            if isinstance(bi, dict):
                s.burn_items = {
                    "stress":      bool(bi.get("stress",      False)),
                    "bios_info":   bool(bi.get("bios_info",   False)),
                    "post_info":   bool(bi.get("post_info",   False)),
                    "webui_info":  bool(bi.get("webui_info",  False)),
                    "system_info": bool(bi.get("system_info", False)),
                    "hdd_led":     bool(bi.get("hdd_led",     False)),
                }
            ts = data.get("tab_settings", {})
            if isinstance(ts, dict):
                clean_ts = {}
                for tab, cfg in ts.items():
                    if not isinstance(cfg, dict):
                        continue
                    cfg_bi = cfg.get("burn_items", {})
                    clean_ts[tab] = {
                        "os_version": str(cfg.get("os_version", "")).strip(),
                        "test_tool":  str(cfg.get("test_tool",  "")).strip(),
                        "burn_items": {
                            "stress":      bool(cfg_bi.get("stress",      False)),
                            "bios_info":   bool(cfg_bi.get("bios_info",   False)),
                            "post_info":   bool(cfg_bi.get("post_info",   False)),
                            "webui_info":  bool(cfg_bi.get("webui_info",  False)),
                            "system_info": bool(cfg_bi.get("system_info", False)),
                            "hdd_led":     bool(cfg_bi.get("hdd_led",     False)),
                        },
                    } if isinstance(cfg_bi, dict) else {
                        "os_version": str(cfg.get("os_version", "")).strip(),
                        "test_tool":  str(cfg.get("test_tool",  "")).strip(),
                        "burn_items": {},
                    }
                s.tab_settings = clean_ts
            return s
        except Exception:
            return AppSettings()

    def to_dict(self):
        return {
            "account": self.account, "password": self.password,
            "mb_name": self.mb_name, "system_name": self.system_name,
            "bios_version": self.bios_version, "os_version": self.os_version,
            "bmc_version": self.bmc_version, "test_tool": self.test_tool,
            "firmware": self.firmware, "driver_version": self.driver_version,
            "stage": self.stage, "result": self.result,
            "burn_items": self.burn_items,
            "tab_settings": self.tab_settings,
        }


class AppState:
    def __init__(self):
        self.driver  = None
        self.wait    = None
        self.session = None
        self.case_id = None
        self.all_devices       = {}
        self.selected_devices  = {}
        self.device_tabs        = {}
        self.device_checkboxes  = {}
        self.device_count_labels = {}
        self.log_file      = None
        self.log_file_path = None
        self.active_threads = []
        self.thread_lock    = threading.Lock()
        # GUI 引用（由 main.py 設定）
        self.root         = None
        self.status_label = None
        self.progress_bar = None
        self.main_notebook = None
        self.btn_submit   = None

    def start_task(self, target, args=(), name=None):
        t = threading.Thread(target=target, args=args, name=name, daemon=False)
        with self.thread_lock:
            self.active_threads.append(t)
        t.start()
        return t

    def wait_all_tasks(self, timeout=300):
        with self.thread_lock:
            active = [t for t in self.active_threads if t.is_alive()]
        for t in active:
            t.join(timeout=timeout)

    def cleanup_threads(self):
        with self.thread_lock:
            self.active_threads = [t for t in self.active_threads if t.is_alive()]

    def init_browser(self):
        try:
            if self.driver:
                self.close_browser()
            opts = Options()
            opts.add_argument("--start-maximized")
            opts.add_argument("--disable-blink-features=AutomationControlled")
            opts.add_experimental_option("excludeSwitches", ["enable-logging"])
            opts.add_argument("--disable-images")
            if Config._cached_driver_path and os.path.exists(Config._cached_driver_path):
                dp = Config._cached_driver_path
            else:
                dp = ChromeDriverManager().install()
                Config._cached_driver_path = dp
            self.driver = webdriver.Chrome(service=Service(dp), options=opts)
            self.wait   = WebDriverWait(self.driver, Config.ELEMENT_WAIT_TIMEOUT)
            return True
        except Exception:
            return False

    def close_browser(self):
        if self.driver:
            try:
                self.driver.quit()
            except Exception:
                pass
            finally:
                self.driver = None
                self.wait   = None

    def close_log_file(self):
        if self.log_file:
            try:
                ts = time.strftime('[%H:%M:%S]')
                self.log_file.write(f"\n{ts} {'='*80}\n{ts} 執行結束\n{ts} {'='*80}\n")
                self.log_file.close()
            except Exception:
                pass
            finally:
                self.log_file = None

    def close_session(self):
        if self.session:
            try:
                self.session.close()
            except Exception:
                pass
            finally:
                self.session = None
                self.case_id = None

    def reset(self):
        self.close_browser()
        self.close_session()
        self.close_log_file()
        self.all_devices      = {}
        self.selected_devices = {}
        self.device_checkboxes = {}


class ElementFinder:
    @staticmethod
    def find_element_safe(driver, selectors, timeout=None):
        if timeout is None:
            timeout = Config.ELEMENT_WAIT_TIMEOUT
        if not isinstance(selectors, list):
            selectors = [selectors]
        for selector in selectors:
            try:
                by, value = selector
                el = WebDriverWait(driver, timeout).until(
                    EC.presence_of_element_located((by, value)))
                if el:
                    return el
            except Exception:
                continue
        return None

    @staticmethod
    def find_clickable_element(driver, selectors, timeout=None):
        if timeout is None:
            timeout = Config.ELEMENT_WAIT_TIMEOUT
        if not isinstance(selectors, list):
            selectors = [selectors]
        for selector in selectors:
            try:
                by, value = selector
                el = WebDriverWait(driver, timeout).until(
                    EC.element_to_be_clickable((by, value)))
                if el:
                    return el
            except Exception:
                continue
        return None

    @staticmethod
    def safe_click(driver, element, scroll=True):
        try:
            if scroll:
                driver.execute_script(
                    "arguments[0].scrollIntoView({block: 'center'});", element)
                time.sleep(Config.Delays.SHORT)
            try:
                element.click()
            except Exception:
                driver.execute_script("arguments[0].click();", element)
            return True
        except Exception:
            return False

    @staticmethod
    def safe_fill(driver, element, value, delay=None):
        if delay is None:
            delay = Config.Delays.LONG
        try:
            element.clear()
            time.sleep(Config.Delays.SHORT)
            element.send_keys(value)
            time.sleep(delay)
            return True
        except Exception:
            return False

    @staticmethod
    def find_input_field(driver, label_text=None, name=None, placeholder=None, timeout=3):
        from selenium.common.exceptions import NoSuchElementException, TimeoutException
        try:
            if name:
                try:
                    el = WebDriverWait(driver, timeout).until(
                        EC.presence_of_element_located((By.NAME, name)))
                    if el:
                        return el
                except TimeoutException:
                    pass
            if placeholder:
                try:
                    return driver.find_element(
                        By.XPATH, f"//input[@placeholder='{placeholder}']")
                except NoSuchElementException:
                    pass
            if label_text:
                try:
                    lab = driver.find_element(
                        By.XPATH, f"//label[contains(., '{label_text}')]")
                    for_attr = lab.get_attribute('for')
                    if for_attr:
                        try:
                            return driver.find_element(By.ID, for_attr)
                        except NoSuchElementException:
                            pass
                    try:
                        return lab.find_element(By.XPATH, ".//following::input[1]")
                    except NoSuchElementException:
                        pass
                except NoSuchElementException:
                    pass
        except Exception:
            return None
        return None


# 全域單例
app_state  = AppState()
log_manager = LogManager()
