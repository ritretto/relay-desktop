"""Pure UI helpers: no credentials, network, or account access."""
from localization import tr as _
from pathlib import Path
import subprocess

def friendly_error(exc):
    """User-facing messages never include raw exception data (which may be sensitive)."""
    name=type(exc).__name__
    status=getattr(exc,"status",None)
    if status == 401:
        return _("Discord отклонил токен бота. Проверь токен в Developer Portal.")
    if getattr(exc,"code",None)==50007:
        return _("Discord не может отправить тебе личное сообщение. Проверь общий сервер с ботом и настройки приватности.")
    if status == 403:
        return _("Discord запретил доступ. Проверь общий сервер, разрешения и возможность отправлять личные сообщения.")
    if status == 429:
        return _("Лимит запросов Discord. Подожди и попробуй ещё раз.")
    if name in {"PhoneNumberInvalidError","PhoneNumberBannedError"}:
        return _("Telegram не принял номер телефона. Проверь номер и код страны.")
    if name in {"PhoneCodeInvalidError","PhoneCodeExpiredError","PhoneCodeEmptyError"}:
        return _("Код Telegram неверный или просрочен. Запусти вход заново.")
    if name in {"PasswordHashInvalidError","SessionPasswordNeededError"}:
        return _("Telegram не принял пароль двухэтапной проверки. Попробуй войти заново.")
    if name in {"ApiIdInvalidError","ApiIdPublishedFloodError"}:
        return _("Telegram не принял API ID или API Hash. Проверь ключи своего приложения.")
    if name in {"FloodWaitError","FloodError"}:
        return _("Telegram ограничил частоту запросов. Не повторяй вход сразу; попробуй позже.")
    if name in {"AuthKeyDuplicatedError","AuthKeyUnregisteredError","SessionRevokedError","UnauthorizedError"}:
        return _("Сессия Telegram больше не действительна. Войди повторно и проверь устройства.")
    if name in {"TimeoutError","ConnectTimeout","ReadTimeout","ConnectError","ConnectionError","OSError"}:
        return _("Не удалось подключиться. Проверь интернет, доступ к Telegram и Discord и попробуй ещё раз.")
    if name=="OperationalError":
        return _("Локальная база недоступна. Закрой другие копии Relay и попробуй ещё раз.")
    if name=="TelegramAccountMismatch":
        return _("Сеанс Telegram не совпадает с выбранной учётной записью. Войди в Telegram заново в Relay.")
    if name=="TelegramNotAuthorized":
        return _("Сессия Telegram не авторизована. Нажми «Войти в Telegram» и синхронизируй чаты.")
    if name=="BridgeError":
        return _("Не удалось запустить мост. Проверь сохранённые ключи, вход Telegram и личку Discord.")
    return _("Операция не выполнена. Проверь параметры подключения и попробуй снова. Код: ")+name

def startup_command(executable,script,frozen,auto=False):
    if frozen:args=[str(executable)]
    else:args=[str(Path(executable).with_name('pythonw.exe')),str(script)]
    if auto:args.append('--autostart')
    return subprocess.list2cmdline(args)

def pixels(size=32):
    """Small branded icon, generated without external assets."""
    out=[]
    for y in range(size):
        row=[]
        for x in range(size):
            a=(x-15.5)**2+(y-15.5)**2<15.5**2
            if not a: row.append((16,20,30,0));continue
            t=(x+y)/62
            base=(int(48+83*t),int(159-16*t),int(230+24*t),255)
            upper=(7<=x<=24 and 10<=y<=12) or (20<=x<=25 and abs(y-11)<=25-x and x>=22)
            upper=upper or (20<=x<=24 and abs(y-11)<=x-19)
            lower=(7<=x<=24 and 20<=y<=22) or (7<=x<=12 and abs(y-21)<=12-x)
            row.append((242,247,255,255) if upper or lower else base)
        out.append(row)
    return out

def make_icon(root):
    import tkinter as tk
    p=pixels()
    image=tk.PhotoImage(master=root,width=32,height=32)
    for y,row in enumerate(p):
        for x,(r,g,b,a) in enumerate(row):
            if a:image.put("#%02x%02x%02x"%(r,g,b),(x,y))
    return image
