"""Current Windows user DPAPI storage. Never emits keys or raw decryption errors."""
from __future__ import annotations
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import tempfile

MAGIC=b"RELAY-DPAPI-1\x00"
NAME="credentials.dpapi"
LEGACY="config.toml"

class CredentialError(Exception):
    pass

class _Blob(ctypes.Structure):
    _fields_=[("cbData",wintypes.DWORD),("pbData",ctypes.POINTER(ctypes.c_ubyte))]

def _crypt(data:bytes, protect:bool)->bytes:
    if os.name!="nt":
        raise CredentialError("Windows DPAPI is unavailable.")
    if not data:
        raise CredentialError("Empty configuration.")
    from ctypes import WinDLL
    api=WinDLL("crypt32",use_last_error=True)
    kernel=WinDLL("kernel32",use_last_error=True)
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    buf=ctypes.create_string_buffer(data)
    source=_Blob(len(data),ctypes.cast(buf,ctypes.POINTER(ctypes.c_ubyte)))
    target=_Blob()
    if protect:
        fn=api.CryptProtectData
        fn.argtypes=[ctypes.POINTER(_Blob),wintypes.LPCWSTR,ctypes.POINTER(_Blob),ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(_Blob)]
        args=(ctypes.byref(source),"Relay credentials",None,None,None,1,ctypes.byref(target))
    else:
        fn=api.CryptUnprotectData
        fn.argtypes=[ctypes.POINTER(_Blob),ctypes.c_void_p,ctypes.POINTER(_Blob),ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(_Blob)]
        args=(ctypes.byref(source),None,None,None,None,1,ctypes.byref(target))
    fn.restype=wintypes.BOOL
    if not fn(*args):
        raise CredentialError("Windows could not protect or unlock credentials for this account.")
    try:
        return ctypes.string_at(target.pbData,target.cbData)
    finally:
        if target.pbData:kernel.LocalFree(ctypes.cast(target.pbData,ctypes.c_void_p))

def load_text(root:Path)->str:
    root=Path(root); path=root/NAME
    try:
        if path.exists():
            raw=path.read_bytes()
            if not raw.startswith(MAGIC):raise CredentialError("Unknown credential format.")
            return _crypt(raw[len(MAGIC):],False).decode("utf-8")
        return (root/LEGACY).read_text(encoding="utf-8-sig")
    except FileNotFoundError:raise
    except (OSError,UnicodeError):
        raise CredentialError("Credential file could not be read.") from None

def save_text(root:Path,text:str)->bool:
    """Atomic encrypted replacement; remove a previous plaintext file only after verification.
    Returns True if an old plaintext file remains and needs user attention."""
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    raw=text.encode("utf-8")
    encrypted=_crypt(raw,True)
    if _crypt(encrypted,False)!=raw:
        raise CredentialError("Credential verification failed.")
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=root,prefix=".relay-credentials-",delete=False) as f:
            temp=Path(f.name);f.write(MAGIC+encrypted);f.flush();os.fsync(f.fileno())
        temp.replace(root/NAME);temp=None
    finally:
        if temp is not None:
            try:temp.unlink()
            except OSError:pass
    if load_text(root)!=text:
        raise CredentialError("Credential round-trip verification failed.")
    try:(root/LEGACY).unlink(missing_ok=True)
    except OSError:return True
    return False
