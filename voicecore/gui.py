import os, tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from . import core, __version__
BG="#f4f7fb"; ACC="#3b82f6"; FG="#1f2937"
def run():
    root=tk.Tk(); root.title(f"小狗配音 v{__version__}"); root.geometry("920x760"); root.configure(bg=BG)
    q=core.VoiceQueue()
    tk.Label(root,text="小狗配音",font=("",18,"bold"),bg=BG,fg=FG).pack(anchor="w",padx=14,pady=8)
    # 分组1：声音与参数（深浅一致：统一 BG 底 + 白色输入）
    g1=tk.LabelFrame(root,text="声音与参数",bg=BG,fg=FG); g1.pack(fill="x",padx=14,pady=4)
    tk.Label(g1,text="声音",bg=BG,fg=FG).pack(side="left",padx=6,pady=6)
    voice=ttk.Combobox(g1,values=[p["name"] for p in core.PRESETS],state="readonly",width=22)
    voice.current(0); voice.pack(side="left",padx=4)
    tk.Label(g1,text="语速",bg=BG,fg=FG).pack(side="left",padx=(10,2))
    speed=tk.Spinbox(g1,from_=0.5,to=2.0,increment=0.05,width=6); speed.delete(0,"end"); speed.insert(0,"1.00"); speed.pack(side="left")
    tk.Label(g1,text="音调",bg=BG,fg=FG).pack(side="left",padx=(10,2))
    pitch=tk.Spinbox(g1,from_=0.5,to=1.8,increment=0.05,width=6); pitch.delete(0,"end"); pitch.insert(0,"1.00"); pitch.pack(side="left")
    tk.Label(g1,text="情感",bg=BG,fg=FG).pack(side="left",padx=(10,2))
    emotion=ttk.Combobox(g1,values=[e["name"] for e in core.EMOTION_PRESETS],state="readonly",width=10)
    emotion.current(0); emotion.pack(side="left")
    status=tk.Label(g1,text="",bg=BG,fg="#555"); status.pack(side="left",padx=10)
    # 分组2：文本
    g2=tk.LabelFrame(root,text="配音文本（长文本可分段加入队列 / 批量导入）",bg=BG,fg=FG)
    g2.pack(fill="both",expand=True,padx=14,pady=4)
    txt=tk.Text(g2,height=8,font=("",12),bg="white",fg=FG); txt.pack(fill="both",expand=True,padx=8,pady=8)
    txt.insert("1.0","欢迎使用小狗配音。这是第一句。这是第二句，字幕会自动分段。")
    # 分组3：队列
    g3=tk.LabelFrame(root,text="配音队列",bg=BG,fg=FG); g3.pack(fill="x",padx=14,pady=4)
    lst=tk.Listbox(g3,height=6,bg="white",fg=FG); lst.pack(fill="x",padx=8,pady=8)
    def vid(): return core.PRESETS[voice.current()]["id"]
    def params():
        try: raw_s,raw_p=float(speed.get()),float(pitch.get())
        except ValueError: raise ValueError("语速/音调必须是数字")
        eff=core.apply_emotion(core.EMOTION_PRESETS[emotion.current()]["id"],raw_s,raw_p)
        return eff["speed"],eff["pitch"]
    def refresh():
        lst.delete(0,"end")
        for j in q.jobs: lst.insert("end",f"[{j.voice} 速{j.speed} 调{j.pitch}] {j.text[:50]} · {j.status}")
    def guard(fn):
        def wrap():
            try: fn()
            except Exception as e: messagebox.showwarning("提示",str(e))
        return wrap
    @guard
    def add():
        s,p=params(); q.add(txt.get("1.0","end"),vid(),s,p); refresh(); status.config(text="已加入队列")
    @guard
    def add_segs():
        s,p=params(); plan=q.add_segments(txt.get("1.0","end"),vid(),s,p); refresh()
        status.config(text=f"已分 {len(plan)} 段加入队列")
    @guard
    def batch():
        path=filedialog.askopenfilename(filetypes=[("文本/CSV","*.txt *.csv"),("全部","*.*")])
        if not path: return
        with open(path,encoding="utf-8") as f: content=f.read()
        fmt=os.path.splitext(path)[1].lstrip(".").lower() or None
        r=core.import_batch(q,content,fmt=fmt,default_voice=vid()); refresh()
        status.config(text=f"批量导入 {r['added']} 条，坏行 {len(r['errors'])}")
    @guard
    def synth():
        s,p=params(); path=filedialog.asksaveasfilename(defaultextension=".wav",filetypes=[("WAV","*.wav")])
        if not path: return
        r=core.synthesize(txt.get("1.0","end").strip(),vid(),path,speed=s,pitch=p)
        note=("；"+r["unsupported"][0]) if r.get("unsupported") else ""
        status.config(text=f"合成完成({r['engine']}): {path}{note}")
    @guard
    def synth_segs():
        s,p=params(); folder=filedialog.askdirectory(title="选择分段输出目录")
        if not folder: return
        m=core.synthesize_segments(txt.get("1.0","end"),vid(),folder,speed=s,pitch=p)
        status.config(text=f"分段合成 {len(m['segments'])} 段，清单 manifest.csv 已写 {folder}")
    @guard
    def srt():
        s,_p=params(); path=filedialog.asksaveasfilename(defaultextension=".srt",filetypes=[("SRT","*.srt")])
        if path:
            with open(path,"w",encoding="utf-8") as f: f.write(core.make_srt(txt.get("1.0","end"),speed=s))
            status.config(text="字幕已生成（估时）"+path)
    @guard
    def library_export():
        folder=filedialog.askdirectory(title="选择音频库目录")
        if not folder: return
        items=core.scan_library(folder)
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV 清单","*.csv"),("JSON 清单","*.json")])
        if path:
            r=core.export_library_manifest(items,path)
            status.config(text=f"音频库 {r['count']} 个，总时长 {r['total_duration']}s，清单已导出")
    def engines():
        e=core.detect_engines(); status.config(text="引擎: "+", ".join(f"{k}={'有' if v else '无'}" for k,v in e.items()))
    # 分组4：参考音频角色库 + 外部克隆引擎（无内置克隆模型，诚实标注）
    g4=tk.LabelFrame(root,text="参考音频角色库 / 克隆（无内置克隆模型，需自备 GPT-SoVITS 等外部引擎端点）",bg=BG,fg=FG)
    g4.pack(fill="x",padx=14,pady=4)
    lib=core.ReferenceLibrary(os.path.join(os.getcwd(),"characters.json"))
    row=tk.Frame(g4,bg=BG); row.pack(fill="x",padx=8,pady=6)
    tk.Label(row,text="角色",bg=BG,fg=FG).pack(side="left")
    charbox=ttk.Combobox(row,values=sorted(lib.characters),state="readonly",width=18); charbox.pack(side="left",padx=4)
    if lib.characters: charbox.current(0)
    tk.Label(row,text="克隆端点",bg=BG,fg=FG).pack(side="left",padx=(10,2))
    endpoint=tk.Entry(row,width=30,bg="white",fg=FG)
    endpoint.insert(0,os.environ.get("PUPPY_CLONE_ENDPOINT","http://127.0.0.1:9880")); endpoint.pack(side="left")
    @guard
    def ref_import():
        path=filedialog.askopenfilename(filetypes=[("WAV 参考音频","*.wav"),("全部","*.*")])
        if not path: return
        info=core.analyze_wav(path)
        name=simpledialog.askstring("角色名",f"时长{info['duration']}s 采样率{info['sample_rate']}Hz\n"+"; ".join(info["hints"])+"\n输入角色名：")
        if not name: return
        prompt=simpledialog.askstring("逐字标注","输入参考音频里说的原话（prompt_text，必填）：")
        if not prompt: raise ValueError("必须填写逐字标注")
        rec=lib.add(name,path,prompt,overwrite=True); lib.save()
        charbox.config(values=sorted(lib.characters)); charbox.set(name)
        status.config(text=f"角色 {name} 已入库，就绪={rec['analysis']['clone_ready']}")
    @guard
    def clone_synth():
        if not charbox.get(): raise ValueError("先导入参考音频建角色")
        s_,p_=params(); job=core.CloneJob(txt.get("1.0","end").strip(),charbox.get(),
            core.EMOTION_PRESETS[emotion.current()]["id"],s_,p_)
        out=filedialog.asksaveasfilename(defaultextension=".wav",filetypes=[("WAV","*.wav")])
        if not out: return
        r=core.run_clone_job(job,lib,out,endpoint=endpoint.get().strip())
        status.config(text=f"克隆合成完成({r['engine']}): {out}")
    tk.Button(row,text="导入参考音频",command=ref_import,bg=ACC,fg="white",padx=8,pady=4).pack(side="left",padx=6)
    tk.Button(row,text="克隆合成",command=clone_synth,bg=ACC,fg="white",padx=8,pady=4).pack(side="left",padx=2)
    bar=tk.Frame(root,bg=BG); bar.pack(pady=10)
    for label,fn in [("加入队列",add),("分段加入队列",add_segs),("批量导入",batch),("合成配音",synth),
                     ("分段合成+清单",synth_segs),("生成SRT字幕",srt),("音频库清单",library_export),("检测引擎",engines)]:
        tk.Button(bar,text=label,command=fn,bg=ACC,fg="white",padx=10,pady=5).pack(side="left",padx=4)
    tk.Label(root,text="无模型时诚实提示：装 piper/espeak-ng 或设 PUPPY_TTS_ENDPOINT；edge-tts 在线默认关。无广告无会员。",
             bg=BG,fg="#888").pack()
    refresh(); root.mainloop()
