"""log_utils.py - 日誌管理、狀態欄更新、進度條更新"""
import sys
import subprocess
import time
from config import Config, app_state


def init_log_file():
    """初始化 log 檔案"""
    try:
        Config.LOGS_DIR.mkdir(exist_ok=True)
        timestamp = time.strftime('%Y%m%d_%H%M%S')
        app_state.log_file_path = Config.LOGS_DIR / f"qvl_log_{timestamp}.txt"
        app_state.log_file = open(app_state.log_file_path, 'w', encoding='utf-8-sig')
        ts = time.strftime('[%H:%M:%S]')
        app_state.log_file.write(f"{ts} {'='*80}\n")
        app_state.log_file.write(f"{ts} 🔧 QVL 自動填寫工具 - 順序填寫版 - 執行日誌\n")
        app_state.log_file.write(f"{ts} {'='*80}\n")
        app_state.log_file.write(f"{ts}\n")
        app_state.log_file.flush()
        return app_state.log_file_path
    except Exception as e:
        pass  # 靜默失敗，不在 GUI 模式中輸出
        return None


def close_log_file():
    app_state.close_log_file()


def start_log_console():
    """啟動獨立的 PowerShell 日誌視窗（Windows）"""
    if app_state.log_file is not None:
        return str(app_state.log_file_path) if app_state.log_file_path else None

    def _open_log(path):
        app_state.log_file_path = path
        app_state.log_file = open(path, 'w', encoding='utf-8-sig')
        ts = time.strftime('[%H:%M:%S]')
        app_state.log_file.write(f"{ts} {'='*80}\n")
        app_state.log_file.write(f"{ts} 🔧 QVL 自動填寫工具 - 順序填寫版 - 執行日誌\n")
        app_state.log_file.write(f"{ts} {'='*80}\n")
        app_state.log_file.write(f"{ts}\n")
        app_state.log_file.flush()

    if sys.platform == 'win32':
        try:
            Config.LOGS_DIR.mkdir(exist_ok=True)
            timestamp = time.strftime('%Y%m%d_%H%M%S')
            log_path = Config.LOGS_DIR / f"qvl_log_{timestamp}.txt"
            _open_log(log_path)

            log_path_str = str(log_path).replace('/', '\\')
            ps_cmd = (
                f'$Host.UI.RawUI.WindowTitle = "執行日誌 - QVL 自動填寫工具 (順序填寫版)"\n'
                f'$Host.UI.RawUI.BackgroundColor = "Black"\n'
                f'$Host.UI.RawUI.ForegroundColor = "Green"\n'
                f'Clear-Host\n'
                f'Get-Content "{log_path_str}" -Encoding UTF8 -Wait\n'
            )
            ps_script_path = Config.LOGS_DIR / f"monitor_log_{timestamp}.ps1"
            with open(ps_script_path, 'w', encoding='utf-8-sig') as pf:
                pf.write(ps_cmd)
            subprocess.Popen(
                ['powershell', '-NoExit', '-ExecutionPolicy', 'Bypass',
                 '-File', str(ps_script_path)],
                creationflags=subprocess.CREATE_NEW_CONSOLE)
            time.sleep(1)
            return str(log_path)
        except Exception as e:
            pass  # 靜默失敗
            try:
                if app_state.log_file is None:
                    Config.LOGS_DIR.mkdir(exist_ok=True)
                    timestamp = time.strftime('%Y%m%d_%H%M%S')
                    log_path = Config.LOGS_DIR / f"qvl_log_{timestamp}.txt"
                    _open_log(log_path)
                return str(app_state.log_file_path) if app_state.log_file_path else None
            except Exception:
                return None
    else:
        pass  # 非 Windows 平台，靜默處理
        try:
            Config.LOGS_DIR.mkdir(exist_ok=True)
            timestamp = time.strftime('%Y%m%d_%H%M%S')
            log_path = Config.LOGS_DIR / f"qvl_log_{timestamp}.txt"
            _open_log(log_path)
            return str(log_path)
        except Exception as e:
            pass  # 靜默失敗
            return None


def log(message):
    """寫入日誌（自動加時間戳）"""
    try:
        if hasattr(app_state, 'logger') and app_state.logger:
            app_state.logger.info(message)
            return
    except Exception:
        pass
    if app_state.log_file:
        try:
            ts = time.strftime('[%H:%M:%S]')
            app_state.log_file.write(f"{ts} {message}\n")
            app_state.log_file.flush()
        except Exception:
            pass


def update_status(message):
    """更新狀態標籤（執行緒安全）"""
    def _update():
        if app_state.status_label:
            try:
                app_state.status_label.config(text=message)
            except Exception:
                pass
    try:
        app_state.root.after(0, _update)
    except Exception:
        pass


def update_progress(current, total):
    """更新進度條（執行緒安全）"""
    def _update():
        if app_state.progress_bar and total > 0:
            app_state.progress_bar['value'] = (current / total) * 100
    try:
        app_state.root.after(0, _update)
    except Exception:
        pass
