"""Local desktop control panel. No web server or background scheduler."""
import threading, queue, tkinter as tk
from tkinter import ttk
import academy2 as engine, author
from learner import TOPICS

def dashboard(root,home):
    root.title("Slash Academy 2.2   /   MST Services")
    root.minsize(770,490)
    outer=ttk.Frame(root,padding=18)
    outer.pack(fill="both",expand=True)
    ttk.Label(outer,text="Slash Academy    /    Engineering lab",font=("Segoe UI",18,"bold")).pack(anchor="w")
    live=tk.StringVar()
    ttk.Label(outer,textvariable=live,font=("Segoe UI",11,"bold"),foreground="#145a52").pack(anchor="w")
    ttk.Label(outer,text="Start original work in Claude with /slash-academy train all. The controls below run separate benchmarks.").pack(anchor="w",pady=(0,12))
    ttk.Separator(outer).pack(fill="x")
    ttk.Label(outer,text="Offline benchmark   ·   WSL2   ·   Synthetic exercises   ·   No model calls").pack(anchor="w",pady=(0,12))
    state=tk.StringVar()
    ttk.Label(outer,textvariable=state,font=("Segoe UI",11,"bold")).pack(anchor="w")
    bar=ttk.Progressbar(outer,maximum=len(TOPICS)*40)
    bar.pack(fill="x",pady=8)
    grid=ttk.Treeview(outer,columns=("name","start","score","change","version"),show="headings",height=len(TOPICS))
    for k,title,width in zip(grid["columns"],["Skill","Initial","Latest","Gain","Program"],[225,100,100,90,130]):
        grid.heading(k,text=title,anchor="w")
        grid.column(k,width=width)
    grid.pack(fill="both",expand=True)
    grid.tag_configure("pass",foreground="#13664d")
    grid.tag_configure("locked",foreground="#797979")
    grid.tag_configure("weak",foreground="#9a461c")
    info=tk.StringVar()
    ttk.Label(outer,textvariable=info,wraplength=730).pack(anchor="w",pady=(8,0))
    graph=tk.Canvas(outer,height=46,highlightthickness=0,background="#172d40")
    graph.pack(fill="x",pady=(5,0))
    buttons={}
    messages=queue.SimpleQueue()
    note=tk.StringVar(value="Each skill has 40 checks. Autonomous training stops early when no weaknesses remain.")
    def call(command):
        try:
            result=engine.run(command.split(),home)
            messages.put("WSL2 checks passed" if command=="lab" else command+"  /  "+result["job"]["status"])
        except Exception as e:
            messages.put(str(e)[:110])
    workers=[]
    def close():
        if any(t.is_alive() for t in workers):
            note.set("This panel is running a job. Stop it or wait for completion before closing.")
            return
        root.destroy()
    root.protocol("WM_DELETE_WINDOW",close)
    def start(command):
        note.set(command+" ...")
        workers[:]=[t for t in workers if t.is_alive()]
        thread=threading.Thread(target=call,args=(command,),daemon=False)
        workers.append(thread)
        thread.start()
    for row in ([("Evaluate","evaluate"),("Train all","train all"),("Improve weakest","improve"),("Autonomous · up to 2h","train autonomous 2h")],
                [("Check lab","lab"),("Pause","pause"),("Resume","resume"),("Stop","stop"),("Undo last promotion","rollback")]):
        frame=ttk.Frame(outer)
        frame.pack(fill="x",pady=(9,0))
        for title,cmd in row:
            b=ttk.Button(frame,text=title,command=lambda c=cmd:start(c))
            b.pack(side="left",expand=True,fill="x",padx=2)
            buttons[cmd]=b
    ttk.Label(outer,textvariable=note,wraplength=730).pack(anchor="w",pady=(10,0))
    def refresh():
        try:
            while not messages.empty():
                note.set(messages.get())
            progress=author.run(["progress"],home)
            active=progress["job"]
            values_live=[key+" "+(str(progress["scores"][key]["passed"])+"/40" if key in progress["scores"] else "—") for key in progress["topics"]]
            live.set("Slash originals  /  "+active["status"]+" "+active.get("key","")+"     |     "+"    ·    ".join(values_live))
            s=engine.store(home,engine.summary)
            j=s["job"]
            status=j["status"]
            current=(j.get("current") or {}).get("key","")
            state.set(f"{status.title()}   {current}     |     {s['passed']} / {s['tested']} passed     |     {j.get('done',0)} rounds this session")
            bar["value"]=s["passed"]
            graph.delete("all")
            width=max(730,graph.winfo_width())/3
            for index,(key,level) in enumerate(s["project_levels"].items()):
                color="#63e2ac" if level["mastered"] else "#ffc363" if level["unlocked"] else "#b1bdc9"
                label="Passed" if level["mastered"] else "Open" if level["unlocked"] else "Locked"
                x=index*width
                graph.create_text(x+12,16,anchor="w",fill=color,text=TOPICS[key]+"  /  "+label)
                graph.create_rectangle(x+12,31,x+width-12,36,fill="#445969",outline="")
                passed=s["skills"].get(key,{}).get("score",0)
                graph.create_rectangle(x+12,31,x+12+(width-24)*passed/40,36,fill=color,outline="")
            recent=s["recent_repairs"]
            if recent:
                r=recent[-1]
                info.set("Last repair trial  /  "+r["key"]+"  /  "+("accepted" if r["promoted"] else "rejected")+"  /  "+
                         ", ".join(t["failure"]+(" (reused)" if t["reused"] else "") for t in r["trace"]))
            else:
                info.set("Project repairs   /   SQLite event ledger and paginated mock API")
            for k,name in TOPICS.items():
                v=s["skills"].get(k)
                values=[name,"—","—","—","Untested"] if not v else [
                    name,v["initial"],str(v["score"])+" / 40",f"{v['score']-v['initial']:+d}","Baseline" if not v["id"] else v["sha256"][:10]]
                tag="locked" if not s["project_levels"].get(k,{}).get("unlocked",True) else (
                    "pass" if v and v["score"]==40 else "weak" if v else "")
                if grid.exists(k):
                    grid.item(k,values=values,tags=(tag,))
                else:
                    grid.insert("","end",iid=k,values=values,tags=(tag,))
            for cmd,b in buttons.items():
                ok={"pause":status=="running","resume":status=="paused","stop":status in engine.ACTIVE,
                    "rollback":status not in engine.ACTIVE and s["rollback_depth"]>0}.get(cmd,status not in engine.ACTIVE)
                b.configure(state="normal" if ok else "disabled")
        except Exception as e:
            note.set("Storage unavailable. "+str(e)[:80])
        root.after(450,refresh)
    refresh()
    return buttons

def open_panel(home):
    root=tk.Tk()
    dashboard(root,home)
    root.mainloop()
    return engine.store(home,engine.summary)
