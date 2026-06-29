"""settings_manager.py - 設定儲存、載入、自動載入（完整原版）"""
import json
from tkinter import messagebox
from config import Config, AppSettings, app_state
from log_utils import log
from password_utils import encode_password, decode_password


def save_settings():
    """儲存所有設定到 JSON 檔案（含驗證）"""
    try:
        w = app_state.widgets
        settings = AppSettings()
        settings.account        = w['entry_account'].get()
        settings.password       = encode_password(w['entry_password'].get())
        settings.mb_name        = w['entry_mb_name'].get()
        settings.system_name    = w['entry_system_name'].get()
        settings.bios_version   = w['entry_bios'].get()
        settings.os_version     = w['entry_os'].get()
        settings.bmc_version    = w['entry_bmc'].get()
        settings.test_tool      = w['entry_test_tool'].get()
        settings.firmware       = w['entry_firmware'].get()
        settings.driver_version = w['entry_driver'].get()
        settings.stage          = w['combo_stage'].get()
        settings.result         = w['combo_result'].get()
        settings.burn_items = {
            "stress":      w['var_stress'].get(),
            "bios_info":   w['var_bios_info'].get(),
            "post_info":   w['var_post_info'].get(),
            "webui_info":  w['var_webui_info'].get(),
            "system_info": w['var_system_info'].get(),
            "hdd_led":     w['var_hdd_led'].get(),
        }
        # 每分頁測試資訊：先把目前分頁的值存回記憶，再寫入設定
        try:
            if hasattr(app_state, 'save_current_tab_fields'):
                app_state.save_current_tab_fields()
        except Exception:
            pass
        tab_vals = getattr(app_state, 'tab_field_values', {}) or {}
        ts = {}
        for tab, v in tab_vals.items():
            b = v.get('burn', {})
            ts[tab] = {
                "os_version": v.get('os_version', ''),
                "test_tool":  v.get('test_tool', ''),
                "burn_items": {
                    "stress":      b.get('stress',      False),
                    "bios_info":   b.get('bios_info',   False),
                    "post_info":   b.get('post_info',   False),
                    "webui_info":  b.get('webui_info',  False),
                    "system_info": b.get('system_info', False),
                    "hdd_led":     b.get('hdd_led',     False),
                },
            }
        settings.tab_settings = ts
        with open(Config.SETTINGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(settings.to_dict(), f, ensure_ascii=False, indent=2)
        messagebox.showinfo("成功", f"設定已儲存至:\n{Config.SETTINGS_FILE}")
        log(f"✓ 設定已儲存至: {Config.SETTINGS_FILE.name}")
    except Exception as e:
        error_msg = f"儲存設定失敗: {str(e)}"
        log(f"✗ {error_msg}")
        messagebox.showerror("錯誤", error_msg)


def load_settings():
    """從 JSON 檔案載入設定（含驗證）"""
    try:
        if not Config.SETTINGS_FILE.exists():
            messagebox.showinfo("提示", "找不到設定檔案，請先儲存設定")
            return
        with open(Config.SETTINGS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        settings = AppSettings.from_dict(data)
        w = app_state.widgets
        _apply_settings(w, settings)
        messagebox.showinfo("成功", "設定已載入")
        log(f"✓ 設定已從 {Config.SETTINGS_FILE.name} 載入")
    except json.JSONDecodeError as e:
        error_msg = f"設定檔案格式錯誤: {str(e)}"
        log(f"✗ {error_msg}")
        messagebox.showerror("錯誤", error_msg)
    except Exception as e:
        error_msg = f"載入設定失敗: {str(e)}"
        log(f"✗ {error_msg}")
        messagebox.showerror("錯誤", error_msg)


def auto_load_settings():
    """程式啟動時自動載入設定（如果存在）"""
    try:
        if Config.SETTINGS_FILE.exists():
            with open(Config.SETTINGS_FILE, 'r', encoding='utf-8') as f:
                data = json.load(f)
            settings = AppSettings.from_dict(data)
            w = app_state.widgets
            _apply_settings(w, settings, decode_pw=True)
    except Exception:
        pass


def _apply_settings(w, settings, decode_pw=True):
    """把 AppSettings 套用到 widgets"""
    import tkinter as tk

    def _set(entry, value):
        entry.delete(0, tk.END)
        entry.insert(0, value)

    _set(w['entry_account'],     settings.account)
    _set(w['entry_password'],    decode_password(settings.password) if decode_pw else settings.password)
    _set(w['entry_mb_name'],     settings.mb_name)
    _set(w['entry_system_name'], settings.system_name)
    _set(w['entry_bios'],        settings.bios_version)
    _set(w['entry_os'],          settings.os_version)
    _set(w['entry_bmc'],         settings.bmc_version)
    _set(w['entry_test_tool'],   settings.test_tool)
    _set(w['entry_firmware'],    settings.firmware)
    _set(w['entry_driver'],      settings.driver_version)
    w['combo_stage'].set(settings.stage)
    w['combo_result'].set(settings.result)
    bi = settings.burn_items
    w['var_stress'].set(bi.get("stress",      False))
    w['var_bios_info'].set(bi.get("bios_info",   False))
    w['var_post_info'].set(bi.get("post_info",   False))
    w['var_webui_info'].set(bi.get("webui_info",  False))
    w['var_system_info'].set(bi.get("system_info", False))
    w['var_hdd_led'].set(bi.get("hdd_led",     False))

    # ── 還原每分頁測試資訊（OS版本/測試工具/燒錄項目）──
    # 把存檔的 tab_settings 灌回 app_state.tab_field_values（記憶體格式）
    ts = getattr(settings, 'tab_settings', {}) or {}
    tab_vals = {}
    for tab, cfg in ts.items():
        b = cfg.get('burn_items', {}) if isinstance(cfg, dict) else {}
        tab_vals[tab] = {
            "os_version": cfg.get('os_version', '') if isinstance(cfg, dict) else '',
            "test_tool":  cfg.get('test_tool',  '') if isinstance(cfg, dict) else '',
            "burn": {
                "stress":      b.get('stress',      False),
                "bios_info":   b.get('bios_info',   False),
                "post_info":   b.get('post_info',   False),
                "webui_info":  b.get('webui_info',  False),
                "system_info": b.get('system_info', False),
                "hdd_led":     b.get('hdd_led',     False),
            },
        }
    app_state.tab_field_values = tab_vals

    # 若目前所在分頁有自己的記憶值，套用到左側欄位（讓畫面與記憶一致）
    try:
        cur = None
        if getattr(app_state, '_current_field_tab', None):
            cur = app_state._current_field_tab[0]
        if cur and cur in tab_vals:
            v = tab_vals[cur]
            _set(w['entry_os'],        v.get('os_version', ''))
            _set(w['entry_test_tool'], v.get('test_tool', ''))
            vb = v.get('burn', {})
            w['var_stress'].set(vb.get('stress',      False))
            w['var_bios_info'].set(vb.get('bios_info',   False))
            w['var_post_info'].set(vb.get('post_info',   False))
            w['var_webui_info'].set(vb.get('webui_info',  False))
            w['var_system_info'].set(vb.get('system_info', False))
            w['var_hdd_led'].set(vb.get('hdd_led',     False))
    except Exception:
        pass
