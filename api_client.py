"""api_client.py - HTTP API 模式（原版完整移植）"""
import re
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config import Config, app_state
from log_utils import log

try:
    from bs4 import BeautifulSoup
    HAS_BS4 = True
except ImportError:
    HAS_BS4 = False


def create_api_session():
    """建立 requests.Session（含 retry、SSL skip、headers）"""
    session = requests.Session()
    retry_strategy = Retry(
        total=3, backoff_factor=1, status_forcelist=[429, 502, 503, 504])
    adapter = HTTPAdapter(max_retries=retry_strategy)
    session.mount("http://",  adapter)
    session.mount("https://", adapter)
    session.verify = False
    session.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) '
                       'Chrome/131.0.0.0 Safari/537.36'),
        'Accept':          'application/json, text/html, */*',
        'Accept-Language': 'zh-TW,zh;q=0.9,en;q=0.8',
    })
    return session


def api_login(session, account, password):
    """透過 HTTP POST 登入 QVL 系統，回傳 True/False"""
    login_url = Config.LOGIN_URL
    base      = Config.BASE_URL
    try:
        log("  [API] 載入登入頁面...")
        get_resp = session.get(login_url, timeout=30)
        log(f"  [API] 登入頁 status={get_resp.status_code}, url={get_resp.url}")

        login_data = {"account": account, "password": password}

        if HAS_BS4:
            soup = BeautifulSoup(get_resp.text, 'html.parser')
            token_input = soup.find('input', {'name': '__RequestVerificationToken'})
            if token_input and token_input.get('value'):
                login_data['__RequestVerificationToken'] = token_input['value']
                log("  [API] 已取得 anti-forgery token")
            else:
                log("  [API] 未找到 anti-forgery token（可能不需要）")
            for hidden in soup.find_all('input', {'type': 'hidden'}):
                name = hidden.get('name')
                val  = hidden.get('value', '')
                if name and name not in login_data:
                    login_data[name] = val

        log(f"  [API] 送出登入請求 (欄位: {list(login_data.keys())})...")
        resp = session.post(login_url, data=login_data, timeout=30, allow_redirects=True)
        log(f"  [API] 登入回應: status={resp.status_code}, url={resp.url}")
        log(f"  [API] Cookies: {list(session.cookies.keys())}")

        if resp.status_code == 200 and '/Sign/Login' not in resp.url:
            log("  [API] 登入成功（已導向離開登入頁）")
            return True

        log("  [API] 嘗試訪問受保護頁面驗證登入狀態...")
        check_urls = [f"{base}/Case/Testing", f"{base}/Case/Index", f"{base}/Case"]
        for check_url in check_urls:
            try:
                r = session.get(check_url, timeout=30, allow_redirects=True)
                log(f"  [API] 驗證 {check_url} → status={r.status_code}, url={r.url}")
                if r.status_code == 200 and '/Sign/Login' not in r.url:
                    log("  [API] 登入驗證成功！")
                    return True
            except Exception:
                continue

        log("  [API] 登入驗證失敗 — 所有受保護頁面都被導回登入頁")
        return False
    except Exception as e:
        log(f"  [API] 登入錯誤: {e}")
        return False


def _api_post_json(session, url, payload, referer=None):
    """用 JSON Content-Type 發 POST（模擬 ajaxLib.post）"""
    headers = {
        'X-Requested-With': 'XMLHttpRequest',
        'Content-Type':     'application/json',
        'Origin':           'https://gcweb22.gigacomputing.com',
    }
    if referer:
        headers['Referer'] = referer
    return session.post(url, json=payload, headers=headers, timeout=30)


def api_setup_context(session):
    """建立 session context：GET Case/Index 頁面 + 呼叫 Initial API"""
    base           = Config.BASE_URL
    case_index_url = f"{base}/Case/Index?actionType=search"
    log("  [API] 建立 session context...")
    idx_resp  = session.get(case_index_url, timeout=30)
    log(f"  [API] GET /Case/Index?actionType=search -> status={idx_resp.status_code}")
    init_resp = _api_post_json(session, f"{base}/Case/Initial", {}, referer=case_index_url)
    log(f"  [API] POST /Case/Initial -> status={init_resp.status_code}")
    return case_index_url


def api_search_cases_json(session, mb_name=None, system_name=None, page=1):
    """呼叫 /Case/SearchTestCase (JSON POST) 搜尋案件"""
    base    = Config.BASE_URL
    referer = f"{base}/Case/Index?actionType=search"
    payload = {
        "platform": "", "mb": mb_name or "", "system": system_name or "",
        "sku": "", "testDept": "", "currentPage": str(page),
    }
    log(f"  [API] POST /Case/SearchTestCase  payload={payload}")
    resp = _api_post_json(session, f"{base}/Case/SearchTestCase", payload, referer=referer)
    log(f"  [API]   -> status={resp.status_code}, size={len(resp.text)}")

    if resp.status_code != 200:
        log(f"  [API]   HTTP {resp.status_code}")
        return None, 0
    try:
        data = resp.json()
    except Exception as e:
        log(f"  [API]   JSON 解析失敗: {e}")
        return None, 0

    if not data.get('Success', True):
        log(f"  [API]   API 錯誤: {data.get('Message','')}  Data={data.get('Data','')}")
        return None, 0

    search_data = data.get('Data', {})
    if not isinstance(search_data, dict):
        log(f"  [API]   Data 不是 dict: {search_data}")
        return None, 0

    test_cases  = search_data.get('TestCase', [])
    total_count = search_data.get('PageData', {}).get('TotalData', len(test_cases))
    return test_cases, int(total_count)


def api_get_sku_detail(session, sku_id):
    """呼叫 /Case/GetSkuDetail (JSON POST) 取得 SKU 設備詳情"""
    base    = Config.BASE_URL
    referer = f"{base}/Case/Index?actionType=search"
    payload = {"ID": str(sku_id)}
    log(f"  [API] POST /Case/GetSkuDetail  payload={payload}")
    resp = _api_post_json(session, f"{base}/Case/GetSkuDetail", payload, referer=referer)
    log(f"  [API]   -> status={resp.status_code}, size={len(resp.text)}")

    if resp.status_code != 200:
        log(f"  [API]   HTTP {resp.status_code}")
        return None
    try:
        data = resp.json()
    except Exception as e:
        log(f"  [API]   JSON 解析失敗: {e}")
        return None

    if data.get('Success') is False:
        log(f"  [API]   API 錯誤: {data.get('Message','')}")
        return None

    detail_data = data.get('Data', {})
    if not isinstance(detail_data, dict):
        log(f"  [API]   Data 不是 dict: {detail_data}")
        return None
    return detail_data


def extract_devices_from_product_list(product_list):
    """從 GetSkuDetail 回傳的 ProductList 解析各 Tab 的設備"""
    result = {}
    for tab_item in product_list:
        tab_type = tab_item.get('Type', '?')
        devices  = []
        for type_group in tab_item.get('TypeGroup', []):
            for cat_group in type_group.get('CategoryGroup', []):
                # GroupName 可能在 CategoryGroup 層
                group_name = (cat_group.get('GroupName', '')
                              or cat_group.get('Name', '')
                              or cat_group.get('CategoryName', '')
                              or '').strip()
                for product in cat_group.get('Product', []):
                    # 也嘗試從 product 本身取 GroupName（部分 API 在此層）
                    prod_group = (product.get('GroupName', '')
                                  or product.get('Group', '')
                                  or group_name).strip()
                    devices.append({
                        'Priority':        product.get('Priority', ''),
                        'Product Name':    product.get('Product Name', '') or product.get('ProductName', ''),
                        'Result':          product.get('Result', '') or 'N/A',
                        'SkuTestResultID': product.get('SkuTestResultID', ''),
                        'GroupName':       prod_group,
                    })
        result[tab_type] = devices
    return result


def api_fetch_case_detail(session, case_id):
    """取得案件詳情頁面 HTML（包含設備 Tab 表格），回傳 HTML 字串或 None"""
    base = Config.BASE_URL
    detail_endpoints = [
        (f"{base}/Case/Edit/{case_id}",         'GET'),
        (f"{base}/Case/Detail/{case_id}",       'GET'),
        (f"{base}/Case/GetDetail/{case_id}",    'GET'),
        (f"{base}/Case/GetDetail",              'POST'),
        (f"{base}/Case/GetEditData",            'POST'),
        (f"{base}/Case/Edit",                   'POST'),
        (f"{base}/TestCase/Edit/{case_id}",     'GET'),
        (f"{base}/TestCase/Detail/{case_id}",   'GET'),
    ]
    for url, method in detail_endpoints:
        try:
            if method == 'GET':
                resp = session.get(url, timeout=30)
            else:
                resp = session.post(url, data={'id': case_id}, timeout=30)
            if resp.status_code == 200:
                text = resp.text
                has_device_table = ('Priority' in text and 'Product Name' in text)
                has_tabs = any(tab in text for tab in Config.TAB_NAMES[:4])
                if has_device_table or has_tabs:
                    log(f"  [API] 案件詳情取得成功: {method} {url}")
                    log(f"  [API] 回應大小: {len(text)} 字元")
                    return text
        except Exception as e:
            log(f"  [API] {method} {url} 失敗: {str(e)[:50]}")
            continue
    log("  [API] 無法取得案件詳情")
    return None


def parse_devices_from_html(html_content, tab_name):
    """從案件詳情 HTML 中解析指定 Tab 的設備列表"""
    if not HAS_BS4 or not html_content:
        return []
    soup    = BeautifulSoup(html_content, 'html.parser')
    devices = []
    tab_pane = _find_tab_pane(soup, tab_name)
    if tab_pane:
        log(f"    [API] 找到 {tab_name} 的 tab-pane")
        tables = tab_pane.find_all('table')
    else:
        log(f"    [API] 未找到 {tab_name} 專屬 tab-pane，搜尋全部表格")
        tables = soup.find_all('table')
    for table in tables:
        devices.extend(_parse_device_table(table))
    return devices


def _find_tab_pane(soup, tab_name):
    for btn in soup.find_all(['button', 'a']):
        btn_text = btn.get_text(strip=True)
        if btn_text == tab_name or tab_name.lower() in btn_text.lower():
            target = btn.get('data-bs-target') or btn.get('href')
            if target and target.startswith('#'):
                pane = soup.find(id=target[1:])
                if pane:
                    return pane
    tab_lower = tab_name.lower().replace('.', '').replace(' ', '')
    for pane in soup.find_all('div', class_=re.compile(r'tab-pane')):
        pane_id = (pane.get('id') or '').lower().replace('-', '').replace('_', '')
        if tab_lower in pane_id:
            return pane
        aria = (pane.get('aria-labelledby') or '').lower().replace('-', '').replace('_', '')
        if tab_lower in aria:
            return pane
    return None


def _parse_device_table(table):
    devices = []
    thead = table.find('thead')
    header_row = thead.find('tr') if thead else table.find('tr')
    if not header_row:
        return devices
    header_cells = header_row.find_all(['th', 'td'])
    headers      = [c.get_text(strip=True) for c in header_cells]
    priority_idx = product_name_idx = result_idx = None
    for idx, h in enumerate(headers):
        h_norm = h.lower().replace(' ', '').replace('_', '')
        if h_norm == 'priority':
            priority_idx = idx
        elif 'product' in h_norm and 'name' in h_norm:
            product_name_idx = idx
        elif h_norm in ('result', '結果'):
            result_idx = idx
    if priority_idx is None or product_name_idx is None:
        return devices
    tbody     = table.find('tbody')
    data_rows = tbody.find_all('tr') if tbody else table.find_all('tr')[1:]
    for row in data_rows:
        cells = row.find_all('td')
        if not cells:
            continue
        priority     = cells[priority_idx].get_text(strip=True)     if priority_idx     < len(cells) else ''
        product_name = cells[product_name_idx].get_text(strip=True) if product_name_idx < len(cells) else ''
        result       = ''
        if result_idx is not None and result_idx < len(cells):
            result = cells[result_idx].get_text(strip=True)
        if not priority and not product_name:
            continue
        devices.append({
            'Priority':     priority,
            'Product Name': product_name,
            'Result':       result if result else 'N/A',
        })
    return devices


# ---- 舊版 HTML 解析（fallback）----

def parse_search_results_html(html, mb_name=None, system_name=None):
    """從搜尋結果 HTML 中解析案件列表"""
    if not HAS_BS4:
        return []
    soup  = BeautifulSoup(html, 'html.parser')
    cases = []
    all_tables = soup.find_all('table')
    log(f"    [DEBUG] 找到 {len(all_tables)} 個 table")
    for table_idx, table in enumerate(all_tables):
        rows = table.find_all('tr')
        if len(rows) < 2:
            log(f"    [DEBUG] table[{table_idx}]: 只有 {len(rows)} 行，跳過")
            continue
        headers = [th.get_text(strip=True) for th in rows[0].find_all(['th', 'td'])]
        log(f"    [DEBUG] table[{table_idx}]: {len(rows)} 行, 表頭={headers}")
        data_row_count = 0
        for row in rows[1:]:
            cells = row.find_all('td')
            if not cells:
                continue
            data_row_count += 1
            row_data = {}
            for idx, cell in enumerate(cells):
                if idx < len(headers):
                    row_data[headers[idx]] = cell.get_text(strip=True)
            case_id = extract_case_id_from_row(row)
            if case_id:
                row_data['case_id'] = case_id
            row_text = ' '.join(cell.get_text(strip=True) for cell in cells)
            if data_row_count <= 5:
                log(f"    [DEBUG] row[{data_row_count}]: {row_text[:200]}")
            match = True
            if system_name and system_name.lower() not in row_text.lower():
                match = False
            if mb_name and mb_name.lower() not in row_text.lower():
                match = False
            if match:
                cases.append(row_data)
        log(f"    [DEBUG] table[{table_idx}]: 共 {data_row_count} 筆, 篩選後 {len(cases)} 筆")
    if not cases:
        log(f"    [DEBUG] 篩選條件: mb_name={mb_name!r}, system_name={system_name!r}")
    return cases


def extract_case_id_from_row(row_element):
    """從搜尋結果表格行中提取 case_id"""
    for btn in row_element.find_all('button'):
        for attr in ['data-id', 'data-case-id', 'data-caseid', 'data-key', 'value']:
            val = btn.get(attr, '').strip()
            if val and val.isdigit():
                return val
        onclick = btn.get('onclick', '')
        if onclick:
            m = re.search(r'\((\d+)\)', onclick)
            if m:
                return m.group(1)
    for link in row_element.find_all('a'):
        href = link.get('href', '')
        m = re.search(r'/(Edit|Detail|View|Get)/(\d+)', href)
        if m:
            return m.group(2)
    for inp in row_element.find_all('input', {'type': 'hidden'}):
        val = inp.get('value', '').strip()
        if val.isdigit():
            return val
    for attr in ['data-id', 'data-case-id', 'data-key']:
        val = row_element.get(attr, '').strip()
        if val and val.isdigit():
            return val
    return None


def search_from_backend_api(account, password, mb_name=None, system_name=None):
    """從後端 JSON API 直接獲取搜尋結果（僅用於資料分析/預覽）"""
    try:
        log("\n[API] 嘗試從後端 API 獲取搜尋結果...")
        session = create_api_session()
        if not api_login(session, account, password):
            log("  [x] API 登入失敗")
            return None, None
        api_setup_context(session)
        test_cases, total_count = api_search_cases_json(session, mb_name, system_name)
        if test_cases:
            log(f"  [v] API 搜尋到 {total_count} 筆案件")
            for i, tc in enumerate(test_cases[:5]):
                log(f"    [{i+1}] ID={tc.get('ID')}  System={tc.get('SystemName')}  SKU={tc.get('SkuName')}")
            return test_cases, session
        else:
            log("  [x] API 搜尋無結果")
            return None, session
    except Exception as e:
        log(f"  [x] 後端 API 搜尋失敗: {str(e)}")
        return None, None
