"""password_utils.py - 密碼 Base64 編解碼"""
import base64


def encode_password(password):
    if not password:
        return ""
    return base64.b64encode(password.encode('utf-8')).decode('utf-8')


def decode_password(encoded):
    if not encoded:
        return ""
    try:
        return base64.b64decode(encoded.encode('utf-8')).decode('utf-8')
    except Exception:
        return encoded  # 向下兼容舊版明文密碼
