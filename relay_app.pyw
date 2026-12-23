"""Relay desktop app. Local credentials only; never put the data folder in Git."""
from __future__ import annotations
from localization import tr as _, load_language, set_language, save_language
import asyncio, json, logging, os, queue, re, sys, threading, tomllib, webbrowser
import subprocess
from ui_helpers import friendly_error, startup_command, make_icon
from keyboard_shortcuts import install_windows_shortcuts, handle_edit_shortcut
from credential_store import load_text, save_text, CredentialError, NAME as CREDENTIAL_FILE
from resilience import supervise
from pathlib import Path
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox
import bridge
from chat_rules import ChatRules
from telethon import TelegramClient, errors

DATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "RelayBridge"
BG="#10141e"; PANEL="#192131"; INK="#eef3ff"; MUTED="#a5b1c8"; BLUE="#809bff"; GREEN="#55d5ad"; BORDER="#2c374d"
def config_text(api_id, api_hash, token, user_id):
    if not api_id.isdecimal() or int(api_id)<=0 or not re.fullmatch(r"[0-9a-fA-F]{32}",api_hash):
        raise ValueError(_("Введите корректные Telegram API ID и API Hash."))
    if not re.fullmatch(r"[A-Za-z0-9_.-]{20,}", token) or not re.fullmatch(r"[0-9]{16,22}",user_id):
        raise ValueError(_("Введите токен Discord-бота и свой Discord User ID."))
    return "[telegram]\napi_id = "+str(int(api_id))+"\napi_hash = "+json.dumps(api_hash)+"\nskip_chats = []\n\n[discord]\nbot_token = "+json.dumps(token)+"\nuser_id = "+json.dumps(user_id)+"\n"

class LogHandler(logging.Handler):
    def __init__(self, events):
        super().__init__(); self.events=events
    def emit(self, record):
        # The bridge logs delivery status and exception class, not message bodies.
        self.events.put(("log",self.format(record)))

class App:
    def __init__(self, root, demo=False, language='ru'):
        self.demo=demo; self.demo_running=False; self.language=language
        self.root=root; install_windows_shortcuts(root); self.events=queue.Queue(); self.thread=None; self.loop=None; self.task=None
        self.kind=None; self.active=None; self.chosen=set(); self.rows=[]; self.dirty=False; self.ready=False; self.closing=False; self.stop_requested=threading.Event()
        self.mode=tk.StringVar(value="only"); self.search=tk.StringVar(); self.state=tk.StringVar(value=_("Остановлен"))
        self.onboarding=tk.StringVar(value=""); self.show_secrets=tk.BooleanVar(value=False); self.startup=tk.BooleanVar(value=False); self.auto_forward=tk.BooleanVar(value=False); self.startup_hint=tk.StringVar(value="")
        self.vars={k:tk.StringVar() for k in ("api_id","api_hash","token","user_id")}
        DATA.mkdir(parents=True, exist_ok=True); bridge.ROOT=DATA
        bridge.CONFIG_LOADER=lambda:load_text(DATA)
        self.load_problem=None
        if not self.demo:self.load_config()
        root.title("Relay · Telegram × Discord · v0.4.2" + (" · DEMO" if demo else "")); root.geometry("1040x770"); root.minsize(820,620); root.configure(bg=BG)
        self.icon=make_icon(root); root.iconphoto(True,self.icon)
        style=ttk.Style(); style.theme_use("clam")
        style.configure("TNotebook",background=BG,borderwidth=0); style.configure("TNotebook.Tab",background=PANEL,foreground=MUTED,padding=(22,12),font=("Segoe UI",11,"bold"))
        style.map("TNotebook.Tab",background=[("selected","#2b3956")],foreground=[("selected",INK)])
        style.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=INK,rowheight=36,borderwidth=0,font=("Segoe UI",10))
        style.configure("Treeview.Heading",background="#253047",foreground=MUTED,relief="flat",font=("Segoe UI",10,"bold"))
        style.map("Treeview",background=[("selected","#344c7a")],foreground=[("selected",INK)])
        log=logging.getLogger("bridge"); log.setLevel(logging.INFO); log.addHandler(LogHandler(self.events))
        for name in ("telethon","discord","httpx","httpcore"): logging.getLogger(name).setLevel(logging.CRITICAL)
        self.render_ui()
        if self.demo:self.seed_demo()
        self.refresh(); self.update_controls()
        if self.demo:
            self.tabs.select(1);self.tabs.tab(0,state="disabled");self.tabs.tab(3,state="disabled")
            self.append(_("Демо: события имитируются, подключения нет."))
        self.root.after(100,self.poll); root.protocol("WM_DELETE_WINDOW",self.close)
        if self.load_problem:self.append(self.load_problem)
        if not self.demo and '--autostart' in sys.argv and self.auto_forward.get():root.after(400,self.start_automatically)
    def label(self, p, text=None, **kw):
        return tk.Label(p,text=text,bg=kw.pop("bg",PANEL),fg=kw.pop("fg",INK),font=kw.pop("font",("Segoe UI",11)),**kw)
    def button(self,p,text,cmd,primary=False):
        return tk.Button(p,text=text,command=cmd,bg=BLUE if primary else "#27344d",fg="#101827" if primary else INK,activebackground="#9ab0ff",activeforeground=BG,disabledforeground="#75819b",relief="flat",bd=0,padx=15,pady=9,cursor="hand2",font=("Segoe UI",10,"bold"))
    def frame(self,p,bg=PANEL,**kw): return tk.Frame(p,bg=bg,**kw)
    def load_config(self):
        try:
            cfg=tomllib.loads(load_text(DATA)); tg=cfg["telegram"]; ds=cfg["discord"]
            for k,v in (("api_id",tg["api_id"]),("api_hash",tg["api_hash"]),("token",ds["bot_token"]),("user_id",ds["user_id"])): self.vars[k].set(str(v))
        except FileNotFoundError:pass
        except (CredentialError,OSError,ValueError,KeyError,TypeError):self.load_problem=_("Не удалось открыть сохранённые настройки. Введи ключи заново и сохрани их.")
    def scroll_panel(self, outer):
        canvas=tk.Canvas(outer,bg=PANEL,highlightthickness=0)
        bar=ttk.Scrollbar(outer,orient="vertical",command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right",fill="y");canvas.pack(side="left",fill="both",expand=True)
        inner=self.frame(canvas)
        item=canvas.create_window((0,0),window=inner,anchor="nw")
        inner.bind("<Configure>",lambda e:canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>",lambda e:canvas.itemconfigure(item,width=e.width))
        # Wheel events on child widgets bubble to the root; scope the handler to this tab.
        def wheel(event):
            widget=event.widget
            while widget is not None:
                if widget==outer:
                    canvas.yview_scroll(-int(event.delta/120),"units")
                    return
                widget=getattr(widget,"master",None)
        self.root.bind("<MouseWheel>",wheel,add="+")
        return inner
    def render_ui(self):
        head=self.frame(self.root,BG); head.pack(fill="x",padx=26,pady=(22,16))
        self.label(head,"⇄  relay.",bg=BG,font=("Segoe UI",26,"bold"),fg=BLUE).pack(side="left")
        self.label(head,"TELEGRAM × DISCORD",bg=BG,fg=MUTED,font=("Segoe UI",9,"bold")).pack(side="left",padx=8)
        self.label(head,textvariable=self.state,bg=BG,fg=GREEN,font=("Segoe UI",10,"bold"),wraplength=260,justify="right").pack(side="right")
        if not self.demo:self.button(head,_("Демо без аккаунтов"),self.open_demo).pack(side="right",padx=12)
        else:self.label(head,_("ДЕМО · вымышленные данные"),fg=BLUE,bg=BG,font=("Segoe UI",10,"bold")).pack(side="right",padx=12)
        hero=self.frame(self.root); hero.pack(fill="x",padx=26,pady=(0,16))
        self.label(hero,_("Telegram   •   личные сообщения     ⇄     Discord   •   личка с ботом"),font=("Segoe UI",14,"bold")).pack(anchor="w",padx=20,pady=(17,5))
        self.label(hero,_("Демо: ничего не отправляется в Telegram или Discord.") if self.demo else _("Только входящие лички. Ответы через Reply в Discord возвращаются к исходному сообщению."),fg=MUTED,wraplength=730,justify="left").pack(anchor="w",padx=20)
        self.label(hero,textvariable=self.onboarding,fg=BLUE,font=("Segoe UI",10,"bold"),wraplength=730,justify="left").pack(anchor="w",padx=20,pady=(6,0))
        bar=self.frame(hero); bar.pack(fill="x",padx=20,pady=13)
        self.start_btn=self.button(bar,_("▶  Запустить"),self.start,True); self.start_btn.pack(side="left",padx=(0,8))
        self.stop_btn=self.button(bar,_("■  Остановить"),self.stop); self.stop_btn.pack(side="left",padx=8)
        self.test_btn=self.button(bar,_("Тест Discord"),self.test); self.test_btn.pack(side="right")
        self.tabs=ttk.Notebook(self.root); self.tabs.pack(fill="both",expand=True,padx=26,pady=(0,24))
        prefs=self.frame(self.tabs); chats=self.frame(self.tabs); logs=self.frame(self.tabs); settings=self.frame(self.tabs)
        self.tabs.add(prefs,text=_("Подключение")); self.tabs.add(chats,text=_("Личные чаты")); self.tabs.add(logs,text=_("Журнал")); self.tabs.add(settings,text=_("Настройки"))
        prefs=self.scroll_panel(prefs);settings=self.scroll_panel(settings)
        self.label(prefs,_("Настройка аккаунтов"),font=("Segoe UI",16,"bold")).pack(anchor="w",padx=22,pady=(15,3))
        self.label(prefs,_("Шаг 1: внеси собственные ключи. Windows шифрует сохранённые ключи."),fg=MUTED).pack(anchor="w",padx=22)
        fields=self.frame(prefs); fields.pack(fill="x",padx=22,pady=12); fields.grid_columnconfigure(1,weight=1)
        self.entries=[]
        for i,(name,key,secret) in enumerate([("Telegram API ID","api_id",False),("Telegram API Hash","api_hash",True),("Discord Bot Token","token",True),("Discord User ID","user_id",False)]):
            self.label(fields,name,fg=MUTED).grid(row=i,column=0,sticky="w",pady=5,padx=(0,15))
            ent=tk.Entry(fields,textvariable=self.vars[key],show="•" if secret else "",bg=BG,fg=INK,insertbackground=INK,relief="flat",font=("Consolas",11),highlightthickness=1,highlightbackground=BORDER)
            ent.grid(row=i,column=1,sticky="ew",ipady=8,pady=4); self.entries.append(ent)
        links=self.frame(prefs); links.pack(fill="x",padx=22)
        self.button(links,"Telegram API",lambda:webbrowser.open("https://my.telegram.org/apps")).pack(side="left",padx=(0,8))
        self.button(links,"Discord Developer Portal",lambda:webbrowser.open("https://discord.com/developers/applications")).pack(side="left")
        self.save_btn=self.button(links,_("Сохранить ключи"),self.save); self.save_btn.pack(side="right")
        authbar=self.frame(prefs);authbar.pack(fill="x",padx=22,pady=(9,5))
        self.login_btn=self.button(authbar,_("Шаг 2: Войти в Telegram и загрузить чаты"),self.login,True); self.login_btn.pack(side="left")
        self.logout_btn=self.button(authbar,_("Выйти из Telegram"),self.logout);self.logout_btn.pack(side="right")
        tk.Checkbutton(prefs,text=_("Показать секретные ключи"),variable=self.show_secrets,command=self.toggle_secrets,bg=PANEL,fg=MUTED,selectcolor=BG,activebackground=PANEL,activeforeground=INK,font=("Segoe UI",10)).pack(anchor="w",padx=22,pady=2)
        self.label(prefs,_("Код входа и пароль 2FA вводятся только в окне Relay. Не передавай никому папку данных."),fg=MUTED,font=("Segoe UI",9),wraplength=740,justify="left").pack(anchor="w",padx=22)
        self.label(chats,_("Какие чаты пересылать?"),font=("Segoe UI",16,"bold")).pack(anchor="w",padx=22,pady=(15,4))
        line=self.frame(chats); line.pack(fill="x",padx=22)
        for value,text in [("only",_("Только выбранные")),("all",_("Все лички"))]:
            tk.Radiobutton(line,text=text,value=value,variable=self.mode,command=self.changed,bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,activeforeground=BLUE,font=("Segoe UI",10)).pack(side="left",padx=(0,15))
        self.apply_btn=self.button(line,_("Сохранить фильтр"),self.apply,True);self.apply_btn.pack(side="right")
        self.reload_btn=self.button(line,_("Синхронизация"),self.sync_action);self.reload_btn.pack(side="right",padx=(0,8))
        self.label(chats,_("Поиск по имени, @username или ID"),fg=MUTED,font=("Segoe UI",9)).pack(anchor="w",padx=22,pady=(7,0))
        search=tk.Entry(chats,textvariable=self.search,bg=BG,fg=INK,insertbackground=INK,relief="flat",font=("Segoe UI",11)); search.pack(fill="x",padx=22,pady=(3,8),ipady=7); self.search.trace_add("write",lambda *_:self.render_rows())
        self.chat_status=tk.StringVar()
        self.label(chats,textvariable=self.chat_status,fg=MUTED,font=("Segoe UI",10)).pack(anchor="w",padx=22,pady=(0,7))
        body=self.frame(chats); body.pack(fill="both",expand=True,padx=22,pady=(0,12))
        self.tree=ttk.Treeview(body,columns=("check","name","handle"),show="headings",selectmode="browse")
        for col,name,width in [("check",_("Вкл."),65),("name",_("Контакт"),260),("handle",_("Имя / ID"),175)]: self.tree.heading(col,text=name); self.tree.column(col,width=width,anchor="center" if col=="check" else "w",stretch=col!="check")
        sb=ttk.Scrollbar(body,orient="vertical",command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set); self.tree.pack(side="left",fill="both",expand=True); sb.pack(side="right",fill="y")
        self.tree.bind("<ButtonRelease-1>",self.click); self.tree.bind("<space>",lambda _:self.toggle(self.tree.selection()[0]) if self.tree.selection() else None)
        log_head=self.frame(logs); log_head.pack(fill="x",padx=22,pady=15); self.label(log_head,_("События приложения"),font=("Segoe UI",16,"bold")).pack(side="left"); self.button(log_head,_("Очистить"),self.clear_log).pack(side="right")
        self.logbox=tk.Text(logs,bg=BG,fg="#b9c7e2",font=("Consolas",11),wrap="word",relief="flat",state="disabled"); self.logbox.pack(fill="both",expand=True,padx=22,pady=(0,16))
        self.label(settings,_("Параметры приложения"),font=("Segoe UI",16,"bold")).pack(anchor="w",padx=22,pady=(15,7))
        tk.Checkbutton(settings,text=_("Открывать Relay при входе в Windows"),variable=self.startup,command=self.save_startup,bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,activeforeground=BLUE,font=("Segoe UI",11)).pack(anchor="w",padx=22,pady=6)
        tk.Checkbutton(settings,text=_("Также автоматически включать выбранные чаты"),variable=self.auto_forward,command=self.save_auto_forward,bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,activeforeground=BLUE,font=("Segoe UI",11)).pack(anchor="w",padx=22,pady=(0,6))
        self.label(settings,_("Автоматическая пересылка действует только для сохранённых выбранных чатов; режим «Все лички» всегда запускается вручную."),fg=MUTED,wraplength=700,justify="left").pack(anchor="w",padx=22)
        self.label(settings,textvariable=self.startup_hint,fg=BLUE,wraplength=700,justify="left").pack(anchor="w",padx=22)
        storage=self.frame(settings);storage.pack(fill="x",padx=22,pady=15)
        self.button(storage,_("Открыть папку данных"),lambda:os.startfile(str(DATA))).pack(side="left")
        self.button(storage,_("Очистить сохранённые ключи"),self.clear_credentials).pack(side="left",padx=8)
        self.button(storage,_("Сбросить локальную сессию"),self.forget_local).pack(side="left")
        self.label(settings,_("Ключи шифруются Windows DPAPI; файл Telegram-сессии и база чатов локальны, но не зашифрованы Relay. Не передавай папку данных другим."),fg=MUTED,wraplength=700,justify="left").pack(anchor="w",padx=22)
        self.label(settings,_("Relay v0.4.2 · предварительная версия"),fg=BLUE,font=("Segoe UI",12,"bold")).pack(anchor="w",padx=22,pady=(20,4))
        links=self.frame(settings);links.pack(fill="x",padx=22)
        self.button(links,_("GitHub / обновления"),lambda:webbrowser.open("https://github.com/ritretto/relay-desktop/releases")).pack(side="left")
        self.button(links,_("Инструкция"),lambda:webbrowser.open("https://github.com/ritretto/relay-desktop/blob/main/"+("README.md" if self.language=="en" else "README.ru.md"))).pack(side="left",padx=9)
        langs=self.frame(settings);langs.pack(fill="x",padx=22,pady=10)
        self.label(langs,_("Язык интерфейса / Language"),fg=MUTED).pack(side="left",padx=(0,8))
        self.button(langs,"Русский",lambda:self.change_language("ru")).pack(side="left",padx=4)
        self.button(langs,"English",lambda:self.change_language("en")).pack(side="left",padx=4)
        if not self.demo:self.read_startup()
    def change_language(self, language):
        if self.demo or language==self.language:return
        try:
            save_language(DATA,language)
            messagebox.showinfo("Relay",_("Язык сохранён. Перезапусти Relay, чтобы применить изменения."))
        except OSError:messagebox.showerror("Relay",_("Не удалось сохранить язык."))
    def open_demo(self):
        if self.demo:return
        args=[sys.executable] if getattr(sys,"frozen",False) else [sys.executable,str(Path(__file__))]
        try:subprocess.Popen(args+["--demo","--lang="+self.language],env={**os.environ,"PYINSTALLER_RESET_ENVIRONMENT":"1"})
        except OSError:messagebox.showerror("Relay",_("Не удалось открыть демо."))
    def seed_demo(self):
        rules=ChatRules(DATA/"chat-selection.sqlite3")
        try:
            rules.bind(100)
            rules.catalog(100,[(101,"Alex Morgan","alex_demo"),(102,"Nina Park","nina_demo"),(103,"Sam Rivera","sam_demo"),(104,"Maya Chen","maya_demo"),(105,"Robin Blake","robin_demo"),(106,"Jordan Lee","jordan_demo")])
            rules.save(100,"only",{101,103})
        finally:rules.close()
    def toggle_secrets(self):
        for i in (1,2):self.entries[i].configure(show="" if self.show_secrets.get() else "•")
    def clear_log(self):
        self.logbox.configure(state="normal");self.logbox.delete("1.0","end");self.logbox.configure(state="disabled")
    def clear_credentials(self):
        if self.demo:return
        if self.thread or self.active is not None:
            messagebox.showinfo("Relay",_("Сначала останови мост и выйди из Telegram."));return
        if not messagebox.askyesno("Relay",_("Удалить сохранённые ключи этого приложения? Для следующего запуска их нужно будет ввести заново.")):return
        try:
            for fname in (CREDENTIAL_FILE,"config.toml"):(DATA/fname).unlink(missing_ok=True)
            for var in self.vars.values():var.set("")
            self.auto_forward.set(False);self.save_startup();self.append(_("Сохранённые ключи удалены."))
        except OSError:messagebox.showerror("Relay",_("Не удалось полностью удалить настройки."))
    def read_startup(self):
        if sys.platform!="win32":return
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                command=winreg.QueryValueEx(k,"RelayDesktop")[0]
                self.startup.set(bool(command));self.auto_forward.set("--autostart" in command)
                expected=startup_command(sys.executable,Path(__file__),getattr(sys,"frozen",False),self.auto_forward.get())
                self.startup_hint.set(_("Автозапуск связан с другой копией Relay. Выключи и включи его заново после обновления.") if command and command!=expected else "")
        except OSError:self.startup.set(False);self.auto_forward.set(False);self.startup_hint.set("")
    def save_startup(self):
        if self.demo:return
        if sys.platform!="win32":self.startup.set(False);return
        import winreg
        desired=self.startup.get()
        if not desired:self.auto_forward.set(False)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Run",0,winreg.KEY_SET_VALUE) as k:
                if desired:
                    winreg.SetValueEx(k,"RelayDesktop",0,winreg.REG_SZ,startup_command(sys.executable,Path(__file__),getattr(sys,"frozen",False),self.auto_forward.get()))
                else:
                    try:winreg.DeleteValue(k,"RelayDesktop")
                    except FileNotFoundError:pass
        except OSError:messagebox.showerror("Relay",_("Windows не разрешила изменить автозапуск."))
        self.read_startup()
    def save_auto_forward(self):
        if self.auto_forward.get():
            if self.thread or self.active is None or self.dirty or self.mode.get()!='only' or not self.chosen or not (DATA/CREDENTIAL_FILE).exists():
                self.auto_forward.set(False);messagebox.showinfo('Relay',_("Останови мост, войди в Telegram и сохрани хотя бы один выбранный чат."));return
            if not messagebox.askyesno('Relay',_("При входе в Windows Relay автоматически начнёт пересылку сохранённых выбранных чатов. Включить?")):
                self.auto_forward.set(False);return
            self.startup.set(True)
        self.save_startup()
    def append(self,msg):
        import time
        self.logbox.configure(state="normal"); self.logbox.insert("end",time.strftime("%H:%M:%S")+"  "+str(msg)+"\n");
        if int(self.logbox.index("end-1c").split(".")[0])>500:self.logbox.delete("1.0","101.0")
        self.logbox.see("end"); self.logbox.configure(state="disabled")
    def save(self, quiet=False):
        if self.demo:return False
        try:
            val=config_text(*[self.vars[k].get().strip() for k in ("api_id","api_hash","token","user_id")]); legacy=save_text(DATA,val)
            if legacy:messagebox.showwarning("Relay",_("Ключи зашифрованы, но старый открытый config.toml не удалось удалить из папки данных."))
            if not quiet: messagebox.showinfo("Relay",_("Ключи сохранены и зашифрованы Windows."))
            return True
        except (ValueError,OSError,CredentialError) as exc: messagebox.showerror("Relay",str(exc) if isinstance(exc,ValueError) else _("Не удалось зашифровать и сохранить настройки Windows."));return False
    def update_controls(self):
        if self.demo:
            for w in [self.test_btn,self.login_btn,self.logout_btn,self.save_btn,*self.entries]:w.configure(state="disabled")
            self.start_btn.configure(state="normal" if not self.demo_running and not self.dirty and (self.mode.get()=="all" or bool(self.chosen)) else "disabled")
            self.stop_btn.configure(state="normal" if self.demo_running else "disabled",text=_("■  Остановить"))
            self.apply_btn.configure(state="normal")
            self.reload_btn.configure(state="normal")
            self.onboarding.set(_("Демо: ничего не отправляется в Telegram или Discord."))
            return
        busy=self.thread is not None
        for w in [self.start_btn,self.test_btn,self.login_btn,self.logout_btn,self.save_btn,*self.entries]: w.configure(state="disabled" if busy else "normal")
        self.stop_btn.configure(state="normal" if busy and self.kind in ("bridge","login","test") else "disabled")
        self.stop_btn.configure(text=_("■  Остановить") if self.kind=="bridge" else _("■  Отменить"))
        self.logout_btn.configure(state="normal" if not busy and self.active is not None else "disabled")
        self.apply_btn.configure(state="normal" if self.active is not None and (not busy or self.kind=="bridge") else "disabled")
        self.reload_btn.configure(state="normal" if not busy or self.kind=="bridge" else "disabled")
        self.start_btn.configure(state="normal" if not busy and self.active is not None and not self.dirty and (self.mode.get()=="all" or bool(self.chosen)) else "disabled")
        if self.active is None:self.onboarding.set(_("1. Сохрани ключи  ·  2. Войди в Telegram  ·  3. Выбери чаты"))
        elif self.dirty:self.onboarding.set(_("3. Сохрани изменения фильтра перед запуском"))
        elif self.mode.get()=="only" and not self.chosen:self.onboarding.set(_("3. Выбери хотя бы одну личку и сохрани фильтр"))
        else:self.onboarding.set(_("Готово к запуску · ")+(_("все лички") if self.mode.get()=="all" else str(len(self.chosen))+_(" выбранных чатов")))
    def run(self,kind,func):
        if self.demo or self.thread is not None:return
        self.kind=kind; self.ready=False; self.stop_requested.clear(); self.state.set({"bridge":_("Подключение..."),"login":_("Вход в Telegram..."),"test":_("Проверка Discord..."),"logout":_("Выход из Telegram...")}[kind])
        def worker():
            loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop); self.loop=loop
            error=None;cancelled=False
            try:
                self.task=loop.create_task(func())
                if self.stop_requested.is_set():self.task.cancel()
                loop.run_until_complete(self.task)
            except asyncio.CancelledError:cancelled=True
            except Exception as exc:error=friendly_error(exc)
            finally:
                pending=asyncio.all_tasks(loop)
                for task in pending:task.cancel()
                if pending:loop.run_until_complete(asyncio.gather(*pending,return_exceptions=True))
                loop.close();self.task=None;self.loop=None
                self.events.put(("done",kind,error,cancelled))
        self.thread=threading.Thread(target=worker,daemon=True);self.thread.start();self.update_controls()
    async def prompt(self,title,text,secret=False):
        event=threading.Event();result=[]
        self.events.put(("prompt",title,text,secret,event,result))
        while not event.is_set():await asyncio.sleep(.08)
        if not result or result[0] is None:raise asyncio.CancelledError
        return result[0].strip()
    async def login_flow(self):
        _token,_user,tg=bridge.parse_config(False)
        client=TelegramClient(str(DATA/"telegram"),tg["api_id"],tg["api_hash"],timeout=15,connection_retries=2,request_retries=2,flood_sleep_threshold=0)
        rules=None
        try:
            await asyncio.wait_for(client.connect(),timeout=45)
            if not await asyncio.wait_for(client.is_user_authorized(),timeout=30):
                phone=await self.prompt("Telegram",_("Номер телефона в международном формате"))
                challenge=await asyncio.wait_for(client.send_code_request(phone),timeout=40)
                code=await self.prompt("Telegram",_("Код из Telegram. Не отправляй его никому."),True)
                try:await asyncio.wait_for(client.sign_in(phone=phone,code=code,phone_code_hash=challenge.phone_code_hash),timeout=40)
                except errors.SessionPasswordNeededError:
                    password=await self.prompt("Telegram",_("Пароль двухэтапной проверки"),True)
                    await asyncio.wait_for(client.sign_in(password=password),timeout=40)
            me=await asyncio.wait_for(client.get_me(),timeout=30)
            if me is None:raise RuntimeError("Not authorized")
            account=me.id; rules=ChatRules(DATA/"chat-selection.sqlite3")
            rules.bind(account)
            # Newly connected account starts with zero selected contacts.
            if not rules.db.execute("SELECT 1 FROM modes WHERE account=?",(account,)).fetchone():rules.save(account,"only",set())
            rows=[]
            async with asyncio.timeout(120):
                async for d in client.iter_dialogs(ignore_migrated=True):
                    if d.is_user and type(d.id) is int and d.id>0 and d.id!=account and d.id not in bridge.SERVICE_CHATS and not getattr(d.entity,"deleted",False):
                        rows.append((d.id,bridge.label(d.entity,"Chat"),bridge.compact(getattr(d.entity,"username",None))))
                    if len(rows)>=50:rules.catalog(account,rows);rows.clear()
            rules.catalog(account,rows);self.events.put(("log",_("Telegram: список личек обновлён.")))
        finally:
            if rules:rules.close()
            await client.disconnect()
    def login(self):
        if self.save(True):self.run("login",self.login_flow)
    def sync_action(self):
        if self.demo:self.refresh();return
        if self.thread:self.refresh()
        elif self.active is not None:self.login()
        else:messagebox.showinfo("Relay",_("Сначала войди в Telegram на вкладке «Подключение»."))
    def logout(self):
        if not messagebox.askyesno("Relay",_("Завершить сеанс Telegram только у этого приложения и очистить локальный список чатов?")):return
        self.run("logout",self.logout_flow)
    async def logout_flow(self):
        _token,_user,tg=bridge.parse_config(False)
        client=TelegramClient(str(DATA/"telegram"),tg["api_id"],tg["api_hash"],timeout=15,connection_retries=1,flood_sleep_threshold=0)
        try:
            await asyncio.wait_for(client.connect(),timeout=40)
            if await client.is_user_authorized() and not await asyncio.wait_for(client.log_out(),timeout=40):
                raise RuntimeError("Logout not confirmed")
        finally:await client.disconnect()
        self.delete_session_files()
        self.events.put(("log",_("Локальная сессия и список чатов очищены.")))
    @staticmethod
    def delete_session_files():
        for name in ("telegram.session","chat-selection.sqlite3","reply-routes.sqlite3"):
            for suffix in ("","-journal","-wal","-shm"):(DATA/(name+suffix)).unlink(missing_ok=True)
    def forget_local(self):
        if self.demo:return
        if self.thread:
            messagebox.showinfo("Relay",_("Сначала останови мост."));return
        if not messagebox.askyesno("Relay",_("Удалить локальную Telegram-сессию и список чатов? Это не отзывает сеанс в Telegram: если выйти через Relay не получилось, отзови его вручную в Telegram → Устройства.")):return
        try:
            self.delete_session_files();self.dirty=False;self.refresh();self.auto_forward.set(False);self.save_startup();self.append(_("Локальная сессия удалена. Теперь можно войти заново."))
        except OSError:messagebox.showerror("Relay",_("Не удалось удалить сессию. Закрой другие копии Relay."))
    def start_automatically(self):
        if self.active is None or self.mode.get()!="only" or not self.chosen or not (DATA/CREDENTIAL_FILE).exists():
            self.append(_("Автозапуск пропущен: нет сохранённых выбранных чатов или защищённых ключей."));return
        self.start(auto=True)
    def start(self,auto=False):
        if self.demo:
            if self.dirty or (self.mode.get()=="only" and not self.chosen):return
            self.demo_running=True;self.state.set(_("Мост работает")+" · DEMO")
            self.append(_("Демо: имитация запущена."))
            self.append(_("Демо: входящее сообщение условно доставлено."))
            if self.mode.get()=="only" and len(self.chosen)<len(self.rows):self.append(_("Демо: выбранный чат не пересылается."))
            self.update_controls();return
        if not auto and not self.save(True):return
        if not (DATA/"telegram.session").exists() or self.active is None:
            messagebox.showinfo("Relay",_("Сначала войди в Telegram и выбери чаты."));return
        if self.dirty:
            messagebox.showinfo("Relay",_("Сначала сохрани изменения фильтра."));return
        if self.mode.get()=="all" and not messagebox.askyesno("Relay",_("Разрешить пересылку всех личных чатов в указанный Discord DM?")):return
        if self.mode.get()=="only" and not self.chosen:
            self.tabs.select(1);messagebox.showinfo("Relay",_("Выбери хотя бы одну личку и сохрани фильтр."));return
        bridge.READY_HOOK=lambda:self.events.put(("ready",))
        bridge.REPLY_HOOK=lambda connected:self.events.put(("reply_ready", connected))
        self.run("bridge",lambda:supervise(lambda:bridge.main(False),self.stop_requested.is_set,lambda delay:self.events.put(("reconnect",delay))))
    def stop(self):
        if self.demo:
            self.demo_running=False;self.state.set(_("Остановлен")+" · DEMO");self.append(_("Демо: имитация остановлена."));self.update_controls();return
        self.stop_requested.set();self.state.set(_("Остановка..."))
        if self.loop and self.task:
            try:self.loop.call_soon_threadsafe(self.task.cancel)
            except RuntimeError:pass
    def test(self):
        if self.save(True) and messagebox.askyesno("Relay",_("Отправить тестовое сообщение в указанный личный Discord DM?")):self.run("test",lambda:bridge.main(True))
    def refresh(self):
        try:
            rules=ChatRules(DATA/"chat-selection.sqlite3")
            try:
                account=rules.active()
                if account is not None:
                    mode,chosen,rows=rules.snapshot(account)
                    if not self.dirty or account!=self.active:self.mode.set(mode);self.chosen=chosen;self.dirty=False
                    self.rows=rows
                else:self.rows=[];self.chosen=set();self.mode.set("only")
                self.active=account
            finally:rules.close()
        except Exception:self.append(_("Не удалось обновить каталог."))
        self.render_rows();self.update_controls()
    def render_rows(self):
        self.tree.delete(*self.tree.get_children()); q=self.search.get().casefold().strip().lstrip("@")
        for peer,name,handle in self.rows:
            if q and q not in f"{name} {handle} {peer}".casefold():continue
            self.tree.insert("", "end",iid=str(peer),values=("✓" if self.mode.get()=="all" or peer in self.chosen else "○",name,"@"+handle if handle else peer))
        if self.active is None:caption=_("Сначала войди в Telegram.")
        elif not self.rows:caption=_("Список пуст. Нажми «Синхронизация».")
        elif self.mode.get()=="all":caption=_("Все лички, включая новые")
        else:caption=_("{chosen} из {total} выбрано").format(chosen=len(self.chosen), total=len(self.rows))
        self.chat_status.set(caption+(_(" • не сохранено") if self.dirty else ""))
    def changed(self):self.dirty=True;self.render_rows();self.update_controls()
    def click(self,event):
        if self.tree.identify_column(event.x)=="#1":self.toggle(self.tree.identify_row(event.y))
    def toggle(self,iid):
        if not iid:return
        peer=int(iid);self.mode.set("only")
        if peer in self.chosen:self.chosen.remove(peer)
        else:self.chosen.add(peer)
        self.changed()
    def apply(self):
        if self.active is None:return
        if self.mode.get()=="all" and not messagebox.askyesno("Relay",_("Разрешить пересылку всех личек?")):return
        if self.mode.get()=="only" and not self.chosen and not messagebox.askyesno("Relay",_("Отключить пересылку всех личек?")):return
        try:
            rules=ChatRules(DATA/"chat-selection.sqlite3")
            try:rules.save(self.active,self.mode.get(),self.chosen)
            finally:rules.close()
            self.dirty=False;self.render_rows();self.update_controls();self.append(_("Фильтр сохранён."))
        except Exception:messagebox.showerror("Relay",_("Не удалось сохранить фильтр. Обнови список."))
    def poll(self):
        try:
            while True:
                kind,*data=self.events.get_nowait()
                if kind=="prompt":
                    title,text,secret,event,result=data
                    try:result.append(None if self.stop_requested.is_set() else simpledialog.askstring(title,text,show="*" if secret else None,parent=self.root))
                    finally:event.set()
                elif kind=="log":self.append(data[0])
                elif kind=="ready":self.ready=True;self.state.set(_("Пересылка работает · ответы подключаются"))
                elif kind=="reply_ready" and self.kind=="bridge" and self.ready:
                    self.state.set(_("Пересылка и ответы работают") if data[0] else _("Пересылка работает · ответы недоступны"))
                elif kind=="reconnect":self.ready=False;self.state.set(_("Переподключение"));self.append(_("Связь прервана. Повторное подключение через ")+str(data[0])+_(" сек."))
                elif kind=="done":
                    name,error,cancelled=data
                    self.thread=None;self.kind=None;self.ready=False;self.state.set(_("Ошибка") if error else _("Остановлен"));self.update_controls()
                    if error:self.append(_("Операция не выполнена: ")+error);messagebox.showerror("Relay",error)
                    if name in ("login","logout"):
                        self.refresh();self.tabs.select(1 if name=="login" and not error else 0)
                    if name=="logout" and not error and not cancelled:
                        self.auto_forward.set(False);self.save_startup()
                    if name=="test" and not error and not cancelled:messagebox.showinfo("Relay",_("Тестовое сообщение отправлено. Проверь личку Discord."))
                    if self.closing:self.root.destroy();return
        except queue.Empty:pass
        self.root.after(100,self.poll)
    def close(self):
        if self.thread:
            if self.kind=="bridge":
                if messagebox.askyesno("Relay",_("Остановить мост и закрыть Relay?")+(_(" Несохранённый фильтр будет потерян.") if self.dirty else "")):self.closing=True;self.stop()
            else:messagebox.showinfo("Relay",_("Дождись завершения текущей операции."))
            return
        if self.dirty and not messagebox.askyesno("Relay",_("Закрыть без сохранения фильтра?")):return
        self.root.destroy()

def check_filter_button_visible(root, app):
    """Regression: the filter action must remain visible at minimum window size."""
    root.geometry("820x620")
    app.tabs.select(1)
    root.deiconify()
    root.update_idletasks()
    root.update()
    btn=app.apply_btn
    assert btn.winfo_ismapped(), "Save filter is not mapped"
    x=btn.winfo_rootx()-root.winfo_rootx()
    y=btn.winfo_rooty()-root.winfo_rooty()
    assert x>=0 and y>=0
    assert x+btn.winfo_width()<=root.winfo_width()
    assert y+btn.winfo_height()<=root.winfo_height()
    assert btn.winfo_rooty()+btn.winfo_height()<=app.tree.winfo_rooty()
    root.withdraw()


def main():
    global DATA
    if "--demo" in sys.argv:
        import tempfile
        language="en" if "--lang=en" in sys.argv else "ru"
        set_language(language)
        with tempfile.TemporaryDirectory(prefix="relay-demo-") as tmp:
            DATA=Path(tmp)
            root=tk.Tk();App(root,demo=True,language=language);root.mainloop()
        return
    if "--self-test" in sys.argv:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            DATA=Path(tmp)
            root=tk.Tk();root.withdraw()
            app=App(root);root.update_idletasks()
            assert app.active is None and app.mode.get()=="only"
            mock_cfg=config_text("123","a"*32,"x"*30,"123456789012345678")
            assert not save_text(DATA,mock_cfg)
            assert load_text(DATA)==mock_cfg and not (DATA/"config.toml").exists()
            token,account,tg=bridge.parse_config(False)
            assert token=="x"*30 and tg["api_id"]==123
            rules=ChatRules(DATA/"chat-selection.sqlite3")
            try:
                rules.bind(100);rules.catalog(100,[(101,"Demo A","demo_a"),(102,"Demo B","demo_b")]);assert not rules.permissions(100,101)
                app.refresh();assert str(app.start_btn["state"])=="disabled"
                app.toggle("101");assert str(app.start_btn["state"])=="disabled"
                app.apply();assert str(app.start_btn["state"])=="normal"
                assert rules.permissions(100,101) and not rules.permissions(100,102)
                check_filter_button_visible(root,app)
            finally:rules.close()
            root.destroy()
        with tempfile.TemporaryDirectory() as tmp:
            DATA=Path(tmp)
            set_language("en")
            root=tk.Tk();root.withdraw()
            demo=App(root,demo=True,language="en");root.update_idletasks()
            assert demo.active==100 and demo.chosen=={101,103}
            assert str(demo.test_btn["state"])=="disabled"
            assert not demo.save(True) and not (DATA/CREDENTIAL_FILE).exists()
            demo.start();assert demo.demo_running and "DEMO" in demo.state.get()
            demo.stop();assert not demo.demo_running
            assert str(demo.start_btn["text"])=="▶  Start"
            check_filter_button_visible(root,demo)
            from types import SimpleNamespace
            probe=tk.Entry(root);probe.insert(0,"example")
            assert root.bind_class("Entry","<Control-KeyPress>")
            assert handle_edit_shortcut(SimpleNamespace(widget=probe,keycode=65,keysym="Cyrillic_ef",state=4))=="break"
            assert probe.selection_present()
            probe.destroy()
            root.destroy()
        return
    import msvcrt
    language=load_language(DATA);set_language(language)
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA/"instance.lock","a+b") as lock:
        lock.seek(0,2)
        if lock.tell()==0:lock.write(b"0");lock.flush()
        lock.seek(0)
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            root=tk.Tk();root.withdraw()
            messagebox.showinfo("Relay",_("Приложение уже запущено."))
            root.destroy();return
        try:
            root=tk.Tk();App(root,language=language);root.mainloop()
        finally:
            lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
if __name__=="__main__": main()

