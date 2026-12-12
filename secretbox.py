"""Keep a secret so that only this user account on this computer can read it. Used for the Meta connection.

    seal(name, text)  -> text that is safe to write in a file
    unseal(sealed)    -> the secret again (SecretError when this computer or user cannot read it)
    forget(sealed)    -> remove it (macOS Keychain; on Windows the sealed text itself is all there is)

Windows: DPAPI, the sealed text holds the encrypted secret. macOS: the secret is in the login Keychain and the sealed
text only names it. Other systems: refused, except in test mode (CLIENT_STUDIO_TEST=1), where nothing is encrypted.
"""
import base64
import binascii
import os
import re
import subprocess
import sys

SERVICE = "Client Studio"
ENTROPY = b"client-studio/meta/v1"


class SecretError(Exception):
    pass


def _dpapi(data, protect):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    def blob(raw):
        return Blob(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char)))

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    call = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    call.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                     wintypes.DWORD, ctypes.POINTER(Blob)]
    call.restype = wintypes.BOOL
    source, entropy, out = blob(data), blob(ENTROPY), Blob()
    if not call(ctypes.byref(source), None, ctypes.byref(entropy), None, None, 1, ctypes.byref(out)):    # 1 = never ask
        raise SecretError("Windows could not read or protect the saved connection.")
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        kernel32.LocalFree(out.data)


def _keychain(command):
    """`security -i` reads the command from stdin, so the secret never shows in the list of running programs."""
    r = subprocess.run(["/usr/bin/security", "-i"], input=command + "\n", capture_output=True, text=True, timeout=30)
    if r.returncode or "SecKeychain" in r.stderr:
        raise SecretError("The macOS Keychain did not answer as expected.")
    return r.stdout.strip()


def _where():
    if sys.platform == "win32":
        return "dpapi"
    if sys.platform == "darwin":
        return "keychain"
    if os.environ.get("CLIENT_STUDIO_TEST") == "1":
        return "test"
    raise SecretError("Saving a connection works only on Windows and macOS.")


def seal(name, text):
    if not re.fullmatch(r"[\w.-]+", name):
        raise ValueError("bad name")
    where, raw = _where(), text.encode("utf-8")
    if where == "keychain":
        _keychain(f'add-generic-password -U -s "{SERVICE}" -a "{name}" -w "{base64.b64encode(raw).decode()}"')
        return f"keychain:{name}"
    return f"{where}:" + base64.b64encode(_dpapi(raw, True) if where == "dpapi" else raw[::-1]).decode()


def unseal(sealed):
    where, _, value = str(sealed or "").partition(":")
    if not value or where != _where():
        raise SecretError("The saved connection cannot be read on this computer.")
    try:
        if where == "keychain":
            if not re.fullmatch(r"[\w.-]+", value):
                raise SecretError("The saved connection is damaged.")
            return base64.b64decode(_keychain(f'find-generic-password -s "{SERVICE}" -a "{value}" -w')).decode("utf-8")
        raw = base64.b64decode(value, validate=True)
        return (_dpapi(raw, False) if where == "dpapi" else raw[::-1]).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        raise SecretError("The saved connection is damaged.") from None


def forget(sealed):
    where, _, value = str(sealed or "").partition(":")
    if where == "keychain" and sys.platform == "darwin" and re.fullmatch(r"[\w.-]+", value):
        try:
            _keychain(f'delete-generic-password -s "{SERVICE}" -a "{value}"')
        except (SecretError, OSError, subprocess.SubprocessError):
            pass                       # already gone
