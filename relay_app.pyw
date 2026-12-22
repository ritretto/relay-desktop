"""Relay desktop app. Local credentials only; never put the data folder in Git."""
from __future__ import annotations
import asyncio, json, logging, os, queue, re, sys, threading, tomllib, webbrowser
import subprocess
from ui_helpers import friendly_error, startup_command, make_icon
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
        raise ValueError("Введите корректные Telegram API ID и API Hash.")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{20,}", token) or not re.fullmatch(r"[0-9]{16,22}",user_id):
        raise ValueError("Введите токен Discord-бота и свой Discord User ID.")
    return "[telegram]\napi_id = "+str(int(api_id))+"\napi_hash = "+json.dumps(api_hash)+"\nskip_chats = []\n\n[discord]\nbot_token = "+json.dumps(token)+"\nuser_id = "+json.dumps(user_id)+"\n"

class LogHandler(logging.Handler):
    def __init__(self, events):
        super().__init__(); self.events=events
    def emit(self, record):
        # The bridge logs delivery status and exception class, not message bodies.
        self.events.put(("log",self.format(record)))

class App:
    def __init__(self, root):
        self.root=root; self.events=queue.Queue(); self.thread=None; self.loop=None; self.task=None
        self.kind=None; self.active=None; self.chosen=set(); self.rows=[]; self.dirty=False; self.ready=False; self.closing=False; self.stop_requested=threading.Event()
        self.mode=tk.StringVar(value="only"); self.search=tk.StringVar(); self.state=tk.StringVar(value="Остановлен")
        self.onboarding=tk.StringVar(value=""); self.show_secrets=tk.BooleanVar(value=False); self.startup=tk.BooleanVar(value=False)
        self.vars={k:tk.StringVar() for k in ("api_id","api_hash","token","user_id")}
        DATA.mkdir(parents=True, exist_ok=True); bridge.ROOT=DATA
        self.load_config()
        root.title("Relay · Telegram × Discord · v0.2"); root.geometry("1040x770"); root.minsize(820,650); root.configure(bg=BG)
        self.icon=make_icon(root); root.iconphoto(True,self.icon)
        style=ttk.Style(); style.theme_use("clam")
        style.configure("TNotebook",background=BG,borderwidth=0); style.configure("TNotebook.Tab",background=PANEL,foreground=MUTED,padding=(22,12),font=("Segoe UI",11,"bold"))
        style.map("TNotebook.Tab",background=[("selected","#2b3956")],foreground=[("selected",INK)])
        style.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=INK,rowheight=36,borderwidth=0,font=("Segoe UI",10))
        style.configure("Treeview.Heading",background="#253047",foreground=MUTED,relief="flat",font=("Segoe UI",10,"bold"))
        style.map("Treeview",background=[("selected","#344c7a")],foreground=[("selected",INK)])
        log=logging.getLogger("bridge"); log.setLevel(logging.INFO); log.addHandler(LogHandler(self.events))
        for name in ("telethon","discord","httpx","httpcore"): logging.getLogger(name).setLevel(logging.CRITICAL)
        self.render_ui(); self.refresh(); self.update_controls()
        self.root.after(100,self.poll); root.protocol("WM_DELETE_WINDOW",self.close)
    def label(self, p, text=None, **kw):
        return tk.Label(p,text=text,bg=kw.pop("bg",PANEL),fg=kw.pop("fg",INK),font=kw.pop("font",("Segoe UI",11)),**kw)
    def button(self,p,text,cmd,primary=False):
        return tk.Button(p,text=text,command=cmd,bg=BLUE if primary else "#27344d",fg="#101827" if primary else INK,activebackground="#9ab0ff",activeforeground=BG,disabledforeground="#75819b",relief="flat",bd=0,padx=15,pady=9,cursor="hand2",font=("Segoe UI",10,"bold"))
    def frame(self,p,bg=PANEL,**kw): return tk.Frame(p,bg=bg,**kw)
    def load_config(self):
        try:
            cfg=tomllib.loads((DATA/"config.toml").read_text(encoding="utf-8")); tg=cfg["telegram"]; ds=cfg["discord"]
            for k,v in (("api_id",tg["api_id"]),("api_hash",tg["api_hash"]),("token",ds["bot_token"]),("user_id",ds["user_id"])): self.vars[k].set(str(v))
        except (OSError,ValueError,KeyError,TypeError): pass
    def render_ui(self):
        head=self.frame(self.root,BG); head.pack(fill="x",padx=26,pady=(22,16))
        self.label(head,"⇄  relay.",bg=BG,font=("Segoe UI",26,"bold"),fg=BLUE).pack(side="left")
        self.label(head,"TELEGRAM × DISCORD",bg=BG,fg=MUTED,font=("Segoe UI",10,"bold")).pack(side="left",padx=16)
        self.label(head,textvariable=self.state,bg=BG,fg=GREEN,font=("Segoe UI",11,"bold")).pack(side="right")
        hero=self.frame(self.root); hero.pack(fill="x",padx=26,pady=(0,16))
        self.label(hero,"Telegram   •   личные сообщения     ⇄     Discord   •   личка с ботом",font=("Segoe UI",14,"bold")).pack(anchor="w",padx=20,pady=(17,5))
        self.label(hero,"Только входящие лички. Ответы через Reply в Discord возвращаются к исходному сообщению.",fg=MUTED,wraplength=730,justify="left").pack(anchor="w",padx=20)
        self.label(hero,textvariable=self.onboarding,fg=BLUE,font=("Segoe UI",10,"bold"),wraplength=730,justify="left").pack(anchor="w",padx=20,pady=(6,0))
        bar=self.frame(hero); bar.pack(fill="x",padx=20,pady=13)
        self.start_btn=self.button(bar,"▶  Запустить",self.start,True); self.start_btn.pack(side="left",padx=(0,8))
        self.stop_btn=self.button(bar,"■  Остановить",self.stop); self.stop_btn.pack(side="left",padx=8)
        self.test_btn=self.button(bar,"Тест Discord",self.test); self.test_btn.pack(side="right")
        self.tabs=ttk.Notebook(self.root); self.tabs.pack(fill="both",expand=True,padx=26,pady=(0,24))
        prefs=self.frame(self.tabs); chats=self.frame(self.tabs); logs=self.frame(self.tabs); settings=self.frame(self.tabs)
        self.tabs.add(prefs,text="Подключение"); self.tabs.add(chats,text="Личные чаты"); self.tabs.add(logs,text="Журнал"); self.tabs.add(settings,text="Настройки")
        self.label(prefs,"Настройка аккаунтов",font=("Segoe UI",16,"bold")).pack(anchor="w",padx=22,pady=(15,3))
        self.label(prefs,"Шаг 1: внеси собственные ключи. Они сохраняются только на этом ПК.",fg=MUTED).pack(anchor="w",padx=22)
        fields=self.frame(prefs); fields.pack(fill="x",padx=22,pady=12); fields.grid_columnconfigure(1,weight=1)
        self.entries=[]
        for i,(name,key,secret) in enumerate([("Telegram API ID","api_id",False),("Telegram API Hash","api_hash",True),("Discord Bot Token","token",True),("Discord User ID","user_id",False)]):
            self.label(fields,name,fg=MUTED).grid(row=i,column=0,sticky="w",pady=5,padx=(0,15))
            ent=tk.Entry(fields,textvariable=self.vars[key],show="•" if secret else "",bg=BG,fg=INK,insertbackground=INK,relief="flat",font=("Consolas",11),highlightthickness=1,highlightbackground=BORDER)
            ent.grid(row=i,column=1,sticky="ew",ipady=8,pady=4); self.entries.append(ent)
        links=self.frame(prefs); links.pack(fill="x",padx=22)
        self.button(links,"Telegram API",lambda:webbrowser.open("https://my.telegram.org/apps")).pack(side="left",padx=(0,8))
        self.button(links,"Discord Developer Portal",lambda:webbrowser.open("https://discord.com/developers/applications")).pack(side="left")
        self.save_btn=self.button(links,"Сохранить ключи",self.save); self.save_btn.pack(side="right")
        self.login_btn=self.button(prefs,"Шаг 2: Войти в Telegram и загрузить чаты",self.login,True); self.login_btn.pack(anchor="w",padx=22,pady=(9,5))
        tk.Checkbutton(prefs,text="Показать секретные ключи",variable=self.show_secrets,command=self.toggle_secrets,bg=PANEL,fg=MUTED,selectcolor=BG,activebackground=PANEL,activeforeground=INK,font=("Segoe UI",10)).pack(anchor="w",padx=22,pady=2)
        self.label(prefs,"Код входа и пароль 2FA вводятся только в окне Relay. Не передавай никому папку данных.",fg=MUTED,font=("Segoe UI",9),wraplength=740,justify="left").pack(anchor="w",padx=22)
        self.label(chats,"Какие чаты пересылать?",font=("Segoe UI",16,"bold")).pack(anchor="w",padx=22,pady=(15,4))
        line=self.frame(chats); line.pack(fill="x",padx=22)
        for value,text in [("only","Только выбранные"),("all","Все лички")]:
            tk.Radiobutton(line,text=text,value=value,variable=self.mode,command=self.changed,bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,activeforeground=BLUE,font=("Segoe UI",10)).pack(side="left",padx=(0,15))
        self.button(line,"Обновить",self.refresh).pack(side="right")
        search=tk.Entry(chats,textvariable=self.search,bg=BG,fg=INK,insertbackground=INK,relief="flat",font=("Segoe UI",11)); search.pack(fill="x",padx=22,pady=8,ipady=7); self.search.trace_add("write",lambda *_:self.render_rows())
        body=self.frame(chats); body.pack(fill="both",expand=True,padx=22)
        self.tree=ttk.Treeview(body,columns=("check","name","handle"),show="headings",selectmode="browse")
        for col,name,width in [("check","Вкл.",65),("name","Контакт",260),("handle","Имя / ID",175)]: self.tree.heading(col,text=name); self.tree.column(col,width=width,anchor="center" if col=="check" else "w",stretch=col!="check")
        sb=ttk.Scrollbar(body,orient="vertical",command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set); self.tree.pack(side="left",fill="both",expand=True); sb.pack(side="right",fill="y")
        self.tree.bind("<ButtonRelease-1>",self.click); self.tree.bind("<space>",lambda _:self.toggle(self.tree.selection()[0]) if self.tree.selection() else None)
        foot=self.frame(chats); foot.pack(fill="x",padx=22,pady=12); self.chat_status=tk.StringVar(); self.label(foot,textvariable=self.chat_status,fg=MUTED).pack(side="left"); self.apply_btn=self.button(foot,"Сохранить фильтр",self.apply,True); self.apply_btn.pack(side="right")
        log_head=self.frame(logs); log_head.pack(fill="x",padx=22,pady=15); self.label(log_head,"События приложения",font=("Segoe UI",16,"bold")).pack(side="left"); self.button(log_head,"Очистить",self.clear_log).pack(side="right")
        self.logbox=tk.Text(logs,bg=BG,fg="#b9c7e2",font=("Consolas",11),wrap="word",relief="flat",state="disabled"); self.logbox.pack(fill="both",expand=True,padx=22,pady=(0,16))
        self.label(settings,"Параметры приложения",font=("Segoe UI",16,"bold")).pack(anchor="w",padx=22,pady=(15,7))
        tk.Checkbutton(settings,text="Открывать Relay при входе в Windows",variable=self.startup,command=self.save_startup,bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,activeforeground=BLUE,font=("Segoe UI",11)).pack(anchor="w",padx=22,pady=6)
        self.label(settings,"Автозапуск открывает окно; пересылку нужно включить отдельно.",fg=MUTED,wraplength=700,justify="left").pack(anchor="w",padx=22)
        self.button(settings,"Открыть папку данных",lambda:os.startfile(str(DATA))).pack(anchor="w",padx=22,pady=15)
        self.label(settings,"Конфигурация и Telegram-сессия хранятся локально, без шифрования. Не добавляй их в GitHub и не передавай другим.",fg=MUTED,wraplength=700,justify="left").pack(anchor="w",padx=22)
        self.label(settings,"Relay v0.2 · предварительная версия",fg=BLUE,font=("Segoe UI",12,"bold")).pack(anchor="w",padx=22,pady=(20,4))
        self.button(settings,"GitHub / обновления",lambda:webbrowser.open("https://github.com/ritretto/relay-desktop/releases")).pack(anchor="w",padx=22)
        self.read_startup()
    def toggle_secrets(self):
        for i in (1,2):self.entries[i].configure(show="" if self.show_secrets.get() else "•")
    def clear_log(self):
        self.logbox.configure(state="normal");self.logbox.delete("1.0","end");self.logbox.configure(state="disabled")
    def read_startup(self):
        if sys.platform!="win32":return
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Run") as k:
                self.startup.set(bool(winreg.QueryValueEx(k,"RelayDesktop")[0]))
        except OSError:self.startup.set(False)
    def save_startup(self):
        if sys.platform!="win32":self.startup.set(False);return
        import winreg
        desired=self.startup.get()
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Run",0,winreg.KEY_SET_VALUE) as k:
                if desired:
                    winreg.SetValueEx(k,"RelayDesktop",0,winreg.REG_SZ,startup_command(sys.executable,Path(__file__),getattr(sys,"frozen",False)))
                else:
                    try:winreg.DeleteValue(k,"RelayDesktop")
                    except FileNotFoundError:pass
        except OSError:messagebox.showerror("Relay","Windows не разрешила изменить автозапуск.")
        self.read_startup()
    def append(self,msg):
        import time
        self.logbox.configure(state="normal"); self.logbox.insert("end",time.strftime("%H:%M:%S")+"  "+str(msg)+"\n");
        if int(self.logbox.index("end-1c").split(".")[0])>500:self.logbox.delete("1.0","101.0")
        self.logbox.see("end"); self.logbox.configure(state="disabled")
    def save(self, quiet=False):
        try:
            val=config_text(*[self.vars[k].get().strip() for k in ("api_id","api_hash","token","user_id")]); temp=DATA/"config.tmp";temp.write_text(val,encoding="utf-8");temp.replace(DATA/"config.toml")
            if not quiet: messagebox.showinfo("Relay","Ключи сохранены локально.")
            return True
        except (ValueError,OSError) as exc: messagebox.showerror("Relay",str(exc) if isinstance(exc,ValueError) else "Не удалось сохранить локальные настройки.");return False
    def update_controls(self):
        busy=self.thread is not None
        for w in [self.start_btn,self.test_btn,self.login_btn,self.save_btn,*self.entries]: w.configure(state="disabled" if busy else "normal")
        self.stop_btn.configure(state="normal" if busy and self.kind=="bridge" else "disabled")
        self.apply_btn.configure(state="normal" if self.active is not None else "disabled")
        self.start_btn.configure(state="normal" if not busy and self.active is not None else "disabled")
        if self.active is None:self.onboarding.set("1. Сохрани ключи  ·  2. Войди в Telegram  ·  3. Выбери чаты")
        elif self.dirty:self.onboarding.set("3. Сохрани изменения фильтра перед запуском")
        else:self.onboarding.set("Готово к запуску · "+("все лички" if self.mode.get()=="all" else str(len(self.chosen))+" выбранных чатов"))
    def run(self,kind,func):
        if self.thread is not None:return
        self.kind=kind; self.ready=False; self.stop_requested.clear(); self.state.set({"bridge":"Подключение...","login":"Вход в Telegram...","test":"Проверка Discord..."}[kind])
        def worker():
            loop=asyncio.new_event_loop(); asyncio.set_event_loop(loop); self.loop=loop
            error=None
            try:
                self.task=loop.create_task(func())
                if self.stop_requested.is_set():self.task.cancel()
                loop.run_until_complete(self.task)
            except asyncio.CancelledError:pass
            except Exception as exc:error=friendly_error(exc)
            finally:
                pending=asyncio.all_tasks(loop)
                for task in pending:task.cancel()
                if pending:loop.run_until_complete(asyncio.gather(*pending,return_exceptions=True))
                loop.close();self.task=None;self.loop=None
                self.events.put(("done",kind,error))
        self.thread=threading.Thread(target=worker,daemon=True);self.thread.start();self.update_controls()
    async def prompt(self,title,text,secret=False):
        event=threading.Event();result=[]
        self.events.put(("prompt",title,text,secret,event,result))
        await asyncio.to_thread(event.wait)
        if not result or result[0] is None:raise asyncio.CancelledError
        return result[0].strip()
    async def login_flow(self):
        _,_,tg=bridge.parse_config(False)
        client=TelegramClient(str(DATA/"telegram"),tg["api_id"],tg["api_hash"])
        rules=None
        try:
            await client.connect()
            if not await client.is_user_authorized():
                phone=await self.prompt("Telegram","Номер телефона в международном формате")
                challenge=await client.send_code_request(phone)
                code=await self.prompt("Telegram","Код из Telegram. Не отправляй его никому.",True)
                try:await client.sign_in(phone=phone,code=code,phone_code_hash=challenge.phone_code_hash)
                except errors.SessionPasswordNeededError:
                    password=await self.prompt("Telegram","Пароль двухэтапной проверки",True)
                    await client.sign_in(password=password)
            me=await client.get_me()
            if me is None:raise RuntimeError("Not authorized")
            account=me.id; rules=ChatRules(DATA/"chat-selection.sqlite3")
            rules.bind(account)
            # Newly connected account starts with zero selected contacts.
            if not rules.db.execute("SELECT 1 FROM modes WHERE account=?",(account,)).fetchone():rules.save(account,"only",set())
            rows=[]
            async for d in client.iter_dialogs(ignore_migrated=True):
                if d.is_user and type(d.id) is int and d.id>0 and d.id!=account and d.id not in bridge.SERVICE_CHATS and not getattr(d.entity,"deleted",False):
                    rows.append((d.id,bridge.label(d.entity,"Chat"),bridge.compact(getattr(d.entity,"username",None))))
            rules.catalog(account,rows);self.events.put(("log","Telegram: список личек обновлён."))
        finally:
            if rules:rules.close()
            await client.disconnect()
    def login(self):
        if self.save(True):self.run("login",self.login_flow)
    def start(self):
        if not self.save(True):return
        if not (DATA/"telegram.session").exists() or self.active is None:
            messagebox.showinfo("Relay","Сначала войди в Telegram и выбери чаты.");return
        if self.dirty:
            messagebox.showinfo("Relay","Сначала сохрани изменения фильтра.");return
        if self.mode.get()=="all" and not messagebox.askyesno("Relay","Разрешить пересылку всех личных чатов в указанный Discord DM?"):return
        if self.mode.get()=="only" and not self.chosen:
            self.tabs.select(1);messagebox.showinfo("Relay","Выбери хотя бы одну личку и сохрани фильтр.");return
        bridge.READY_HOOK=lambda:self.events.put(("ready",))
        self.run("bridge",lambda:bridge.main(False))
    def stop(self):
        self.stop_requested.set();self.state.set("Остановка...")
        if self.loop and self.task:
            try:self.loop.call_soon_threadsafe(self.task.cancel)
            except RuntimeError:pass
    def test(self):
        if self.save(True) and messagebox.askyesno("Relay","Отправить тестовое сообщение в указанный личный Discord DM?"):self.run("test",lambda:bridge.main(True))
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
        except Exception:self.append("Не удалось обновить каталог.")
        self.render_rows();self.update_controls()
    def render_rows(self):
        self.tree.delete(*self.tree.get_children()); q=self.search.get().casefold().strip().lstrip("@")
        for peer,name,handle in self.rows:
            if q and q not in f"{name} {handle} {peer}".casefold():continue
            self.tree.insert("", "end",iid=str(peer),values=("✓" if self.mode.get()=="all" or peer in self.chosen else "○",name,"@"+handle if handle else peer))
        self.chat_status.set(str(len(self.chosen))+" выбрано"+(" • не сохранено" if self.dirty else "") if self.active else "Сначала войди в Telegram.")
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
        if self.mode.get()=="all" and not messagebox.askyesno("Relay","Разрешить пересылку всех личек?"):return
        if self.mode.get()=="only" and not self.chosen and not messagebox.askyesno("Relay","Отключить пересылку всех личек?"):return
        try:
            rules=ChatRules(DATA/"chat-selection.sqlite3")
            try:rules.save(self.active,self.mode.get(),self.chosen)
            finally:rules.close()
            self.dirty=False;self.render_rows();self.update_controls();self.append("Фильтр сохранён.")
        except Exception:messagebox.showerror("Relay","Не удалось сохранить фильтр. Обнови список.")
    def poll(self):
        try:
            while True:
                kind,*data=self.events.get_nowait()
                if kind=="prompt":
                    title,text,secret,event,result=data
                    try:result.append(simpledialog.askstring(title,text,show="*" if secret else None,parent=self.root))
                    finally:event.set()
                elif kind=="log":self.append(data[0])
                elif kind=="ready":self.ready=True;self.state.set("Мост работает")
                elif kind=="done":
                    name,error=data
                    self.thread=None;self.kind=None;self.ready=False;self.state.set("Ошибка" if error else "Остановлен");self.update_controls()
                    if error:self.append("Операция не выполнена: "+error);messagebox.showerror("Relay",error)
                    if name=="login" and not error:self.refresh();self.tabs.select(1)
                    if name=="test" and not error:messagebox.showinfo("Relay","Тестовое сообщение отправлено. Проверь личку Discord.")
                    if self.closing:self.root.destroy();return
        except queue.Empty:pass
        self.root.after(100,self.poll)
    def close(self):
        if self.thread:
            if self.kind=="bridge":
                if messagebox.askyesno("Relay","Остановить мост и закрыть Relay?"):self.closing=True;self.stop()
            else:messagebox.showinfo("Relay","Дождись завершения текущей операции.")
            return
        if self.dirty and not messagebox.askyesno("Relay","Закрыть без сохранения фильтра?"):return
        self.root.destroy()

def main():
    if "--self-test" in sys.argv:
        import tempfile
        global DATA
        with tempfile.TemporaryDirectory() as tmp:
            DATA=Path(tmp)
            root=tk.Tk();root.withdraw()
            app=App(root);root.update_idletasks()
            assert app.active is None and app.mode.get()=="only"
            root.destroy()
        return
    import msvcrt
    DATA.mkdir(parents=True, exist_ok=True)
    with open(DATA/"instance.lock","a+b") as lock:
        lock.seek(0,2)
        if lock.tell()==0:lock.write(b"0");lock.flush()
        lock.seek(0)
        try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            root=tk.Tk();root.withdraw()
            messagebox.showinfo("Relay","Приложение уже запущено.")
            root.destroy();return
        try:
            root=tk.Tk();App(root);root.mainloop()
        finally:
            lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
if __name__=="__main__": main()

