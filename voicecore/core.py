import base64, csv, io, json, os, re, shutil, subprocess, urllib.request, wave
from dataclasses import dataclass, asdict
PRESETS=[
 {"id":"zh-female","name":"中文女声·清亮","lang":"zh","speed":1.0,"pitch":1.05,"desc":"日常讲解"},
 {"id":"zh-male","name":"中文男声·沉稳","lang":"zh","speed":0.95,"pitch":0.9,"desc":"纪录片旁白"},
 {"id":"zh-news","name":"中文新闻腔","lang":"zh","speed":1.05,"pitch":1.0,"desc":"播报"},
 {"id":"zh-child","name":"童声·活泼","lang":"zh","speed":1.1,"pitch":1.35,"desc":"儿童内容"},
 {"id":"en-female","name":"English Female","lang":"en","speed":1.0,"pitch":1.0,"desc":"英文旁白"},
 {"id":"en-male","name":"English Male","lang":"en","speed":0.95,"pitch":0.9,"desc":"英文解说"},
]
def preset(pid):
    for p in PRESETS:
        if p["id"]==pid: return dict(p)
    raise ValueError(f"未知声音预设: {pid}")
def clamp_speed(v): return max(0.5,min(2.0,float(v)))
def clamp_pitch(v): return max(0.5,min(1.8,float(v)))
def split_sentences(text):
    text=re.sub(r"\s+"," ",(text or "").strip())
    if not text: return []
    parts=re.findall(r"[^。！？!?；;…]+[。！？!?；;…]*",text)
    out=[]
    for p in parts:
        p=p.strip()
        while len(p)>42:  # 长句按逗号再切，字幕更易读
            cut=max(p.rfind(c,0,42) for c in "，,、")
            if cut<10: break
            out.append(p[:cut+1].strip()); p=p[cut+1:].strip()
        if p: out.append(p)
    return out
def estimate_seconds(sentence,speed=1.0):
    cjk=len(re.findall(r"[\u4e00-\u9fff]",sentence)); other=len(sentence)-cjk
    return max(0.8,(cjk/4.2+other/14.0)/max(0.3,speed))
def _ts(sec):
    ms=int(round(sec*1000)); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
# ---- 长文本智能分段（v1.1）----
def plan_segments(text,max_chars=120,min_chars=12,speed=1.0):
    """段落→句子→合并短句/拆长句，产出配音分段计划（不合成）。每段含估时与来源标注。"""
    if max_chars<20: raise ValueError("max_chars 至少 20")
    segs=[]
    for para in re.split(r"\n\s*\n|\r?\n",(text or "").strip()):
        para=para.strip()
        if not para: continue
        # 句级切分但保留较长粒度：先按句末标点，再对超长句用 split_sentences 细切
        raw=[s.strip() for s in re.findall(r"[^。！？!?；;…]+[。！？!?；;…]*",re.sub(r"\s+"," ",para)) if s.strip()]
        units=[]
        for s in raw:
            if len(s)<=max_chars: units.append(s)
            else:
                buf=""
                for piece in split_sentences(s):
                    if buf and len(buf)+len(piece)>max_chars: units.append(buf); buf=piece
                    else: buf+=piece
                if buf: units.append(buf)
        buf=""
        for u in units:
            if buf and len(buf)+len(u)>max_chars: segs.append(buf); buf=u
            elif buf and len(buf)<min_chars: buf+=u
            elif buf: segs.append(buf); buf=u
            else: buf=u
        if buf: segs.append(buf)
    return [{"index":i+1,"text":s,"chars":len(s),
             "est_seconds":round(estimate_seconds(s,speed),2),
             "duration":None,"duration_source":"estimated"} for i,s in enumerate(segs)]
def wav_duration(path):
    try:
        with wave.open(path) as w: return round(w.getnframes()/w.getframerate(),3)
    except Exception: return None
def concat_wavs(paths,out_path,gap_seconds=0.2):
    """同参数 WAV 真拼接（段间静音）；参数不一致/非 WAV 诚实报错，不假装拼接。"""
    if not paths: raise ValueError("没有可拼接的音频")
    params=None; frames=[]
    for p in paths:
        try:
            with wave.open(p) as w:
                cur=(w.getnchannels(),w.getsampwidth(),w.getframerate())
                if params is None: params=cur
                elif cur!=params: raise ValueError(f"WAV 参数不一致无法直接拼接: {p} {cur} != {params}")
                frames.append(w.readframes(w.getnframes()))
        except wave.Error as e: raise ValueError(f"不是有效 WAV，无法拼接: {p}（{e}）")
    ch,sw,rate=params; silence=b"\x00"*(int(rate*gap_seconds)*ch*sw)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)),exist_ok=True)
    with wave.open(out_path,"wb") as w:
        w.setnchannels(ch); w.setsampwidth(sw); w.setframerate(rate)
        for i,f in enumerate(frames):
            if i: w.writeframes(silence)
            w.writeframes(f)
    return {"path":out_path,"duration":wav_duration(out_path),"segments":len(paths),"gap_seconds":gap_seconds}
def synthesize_segments(text,voice,out_dir,endpoint=None,speed=1.0,pitch=1.0,max_chars=120,gap=0.2,timeout=120,concat=True):
    """逐段合成→编号文件+manifest.json/csv 清单；全为 WAV 时真拼接 merged.wav。
    无引擎时第一段即诚实报错（不产出假清单充数，manifest 仍记录失败原因）。"""
    os.makedirs(out_dir,exist_ok=True)
    plan=plan_segments(text,max_chars=max_chars,speed=speed)
    if not plan: raise ValueError("文本不能为空")
    manifest={"voice":voice,"speed":clamp_speed(speed),"pitch":clamp_pitch(pitch),"segments":[],"merged":None}
    try:
        for seg in plan:
            out=os.path.join(out_dir,f"{seg['index']:03d}.wav")
            r=synthesize(seg["text"],voice,out,endpoint=endpoint,speed=speed,pitch=pitch,timeout=timeout)
            dur=wav_duration(out)
            seg.update({"file":os.path.basename(out),"engine":r["engine"],
                        "duration":dur,"duration_source":"real" if dur is not None else "estimated",
                        "unsupported":r.get("unsupported",[])})
            manifest["segments"].append(seg)
    except Exception as e:
        manifest["error"]=str(e); _write_manifest(manifest,out_dir); raise
    if concat:
        try: manifest["merged"]=concat_wavs([os.path.join(out_dir,s["file"]) for s in manifest["segments"]],
                                              os.path.join(out_dir,"merged.wav"),gap)
        except ValueError as e: manifest["merged"]=None; manifest["concat_note"]=str(e)+"；已保留逐段文件与清单"
    # 分段对齐 SRT：有真实时长用真实，否则估算（清单里已标注来源）
    srt=srt_from_segments(manifest["segments"],gap=gap)
    with open(os.path.join(out_dir,"segments.srt"),"w",encoding="utf-8") as f: f.write(srt)
    _write_manifest(manifest,out_dir)
    return manifest
def _write_manifest(manifest,out_dir):
    with open(os.path.join(out_dir,"manifest.json"),"w",encoding="utf-8") as f:
        json.dump(manifest,f,ensure_ascii=False,indent=2)
    with open(os.path.join(out_dir,"manifest.csv"),"w",encoding="utf-8",newline="") as f:
        w=csv.writer(f); w.writerow(["index","file","chars","duration","duration_source","engine","text"])
        for s in manifest["segments"]:
            w.writerow([s["index"],s.get("file",""),s["chars"],
                        s["duration"] if s.get("duration") is not None else s["est_seconds"],
                        s["duration_source"],s.get("engine",""),s["text"]])
# ---- SRT 与时长对齐（v1.1）----
def srt_from_segments(segments,gap=0.15):
    """segments: [{text,duration|est_seconds}]。真实时长优先，缺失用估时。"""
    lines=[]; t=0.0
    for i,s in enumerate(segments,1):
        d=s.get("duration") or s.get("est_seconds") or estimate_seconds(s["text"])
        lines.append(f"{i}\n{_ts(t)} --> {_ts(t+d)}\n{s['text']}\n"); t+=d+gap
    return "\n".join(lines)
def make_srt(text,speed=1.0,gap=0.15,total_duration=None):
    """total_duration 给定（真实音频总时长）时按估时比例缩放对齐到真实总长；
    未给定时纯估时（README/清单标注 estimated）。"""
    sents=split_sentences(text)
    if not sents: return ""
    est=[estimate_seconds(s,speed) for s in sents]
    if total_duration:
        avail=max(0.5,float(total_duration)-gap*(len(sents)-1))
        scale=avail/sum(est); durs=[max(0.3,e*scale) for e in est]
    else: durs=est
    return srt_from_segments([{"text":s,"duration":d} for s,d in zip(sents,durs)],gap=gap)
def parse_srt(content):
    cues=[]
    for block in re.split(r"\n\s*\n",content.strip()):
        m=re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)",block)
        if not m: continue
        g=[int(x) for x in m.groups()]
        start=g[0]*3600+g[1]*60+g[2]+g[3]/1000; end=g[4]*3600+g[5]*60+g[6]+g[7]/1000
        text="\n".join(block[m.end():].strip().splitlines()).strip()
        cues.append({"start":start,"end":end,"text":text})
    return cues
def shift_srt(content,offset):
    cues=parse_srt(content); out=[]
    for i,c in enumerate(cues,1):
        out.append(f"{i}\n{_ts(max(0,c['start']+offset))} --> {_ts(max(0.1,c['end']+offset))}\n{c['text']}\n")
    return "\n".join(out)
@dataclass
class Job:
    text:str; voice:str="zh-female"; speed:float=1.0; status:str="待合成"; output:str=""; pitch:float=1.0
class VoiceQueue:
    def __init__(self): self.jobs=[]
    def add(self,text,voice="zh-female",speed=1.0,pitch=1.0):
        if not text.strip(): raise ValueError("文本不能为空")
        preset(voice)
        j=Job(text.strip(),voice,clamp_speed(speed),pitch=clamp_pitch(pitch)); self.jobs.append(j); return j
    def add_segments(self,text,voice="zh-female",speed=1.0,pitch=1.0,max_chars=120):
        plan=plan_segments(text,max_chars=max_chars,speed=speed)
        for s in plan: self.add(s["text"],voice,speed,pitch)
        return plan
    def remove(self,i): return self.jobs.pop(i)
    def move(self,i,delta):
        j=self.jobs.pop(i); k=max(0,min(len(self.jobs),i+delta)); self.jobs.insert(k,j); return k
    def save(self,path):
        with open(path,"w",encoding="utf-8") as f: json.dump([asdict(j) for j in self.jobs],f,ensure_ascii=False,indent=2)
    @classmethod
    def load(cls,path):
        q=cls()
        with open(path,encoding="utf-8") as f: q.jobs=[Job(**d) for d in json.load(f)]
        return q
# ---- 批量导入（v1.1）：txt 多行/段落、CSV(text,voice,speed,pitch) ----
def parse_batch(content,fmt=None,default_voice="zh-female"):
    """返回 (rows, errors)。rows=[{text,voice,speed,pitch}]；坏行进 errors 不中断整批。"""
    fmt=(fmt or "").lower().lstrip(".")
    if not fmt: fmt="csv" if ("," in content.splitlines()[0] if content.splitlines() else False) else "txt"
    rows=[]; errors=[]
    if fmt=="csv":
        reader=csv.DictReader(io.StringIO(content))
        fields=[(f or "").strip().lower() for f in (reader.fieldnames or [])]
        if "text" not in fields:  # 无表头：第一列文本，其余可选 voice,speed,pitch
            reader=csv.reader(io.StringIO(content))
            for n,row in enumerate(reader,1):
                if not row or not row[0].strip(): continue
                try: rows.append(_batch_row(row[0],row[1] if len(row)>1 else default_voice,
                                              row[2] if len(row)>2 else 1.0,row[3] if len(row)>3 else 1.0))
                except Exception as e: errors.append({"line":n,"error":str(e)})
        else:
            for n,row in enumerate(reader,2):
                norm={(k or "").strip().lower():(v or "").strip() for k,v in row.items() if k}
                if not norm.get("text"): continue
                try: rows.append(_batch_row(norm["text"],norm.get("voice") or default_voice,
                                              norm.get("speed") or 1.0,norm.get("pitch") or 1.0))
                except Exception as e: errors.append({"line":n,"error":str(e)})
    else:  # txt：空行分段优先；无空行则一行一条
        paras=[p.strip() for p in re.split(r"\n\s*\n",content) if p.strip()]
        lines=paras if len(paras)>1 else [l.strip() for l in content.splitlines() if l.strip()]
        for n,t in enumerate(lines,1):
            try: rows.append(_batch_row(t.replace("\n"," "),default_voice,1.0,1.0))
            except Exception as e: errors.append({"line":n,"error":str(e)})
    return rows,errors
def _batch_row(text,voice,speed,pitch):
    preset(voice)
    return {"text":text.strip(),"voice":voice,"speed":clamp_speed(speed),"pitch":clamp_pitch(pitch)}
def import_batch(queue,content,fmt=None,default_voice="zh-female"):
    rows,errors=parse_batch(content,fmt,default_voice)
    for r in rows: queue.add(r["text"],r["voice"],r["speed"],r["pitch"])
    return {"added":len(rows),"errors":errors}
def detect_engines():
    return {n:shutil.which(n) for n in ("piper","espeak-ng","espeak","say","edge-tts","whisper","whisper-cli")}
def synthesize(text,voice,out_path,endpoint=None,speed=1.0,pitch=1.0,timeout=120):
    """真合成：端点 > piper(需模型) > espeak-ng/espeak > say > edge-tts(显式启用)。
    语速/音调：端点全传；piper 语速→--length_scale、音调不支持；espeak 两者都支持；
    say 仅语速；edge-tts --rate/--pitch。不支持的在返回 unsupported 里诚实标注。"""
    p=preset(voice); speed=clamp_speed(speed); pitch=clamp_pitch(pitch)
    eff_speed=speed*p["speed"]; eff_pitch=pitch*p["pitch"]
    endpoint=endpoint or os.environ.get("PUPPY_TTS_ENDPOINT","")
    os.makedirs(os.path.dirname(os.path.abspath(out_path)),exist_ok=True)
    if endpoint:
        req=urllib.request.Request(endpoint,data=json.dumps(
            {"text":text,"voice":voice,"speed":eff_speed,"pitch":eff_pitch}).encode(),
            headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req,timeout=timeout) as r: data=r.read()
        if data[:1]==b"{":
            obj=json.loads(data); data=base64.b64decode(obj["audio_base64"])
        with open(out_path,"wb") as f: f.write(data)
        return {"engine":"endpoint","path":out_path,"speed":eff_speed,"pitch":eff_pitch,"unsupported":[]}
    eng=detect_engines(); model=os.environ.get("PUPPY_PIPER_MODEL","")
    if eng["piper"] and model and os.path.exists(model):
        subprocess.run([eng["piper"],"--model",model,"--output_file",out_path,
                        "--length_scale",f"{1.0/max(0.2,eff_speed):.3f}"],
                       input=text.encode(),check=True,timeout=timeout)
        return {"engine":"piper","path":out_path,"speed":eff_speed,"pitch":eff_pitch,
                "unsupported":["pitch（piper 无音调参数，未生效）"]}
    for name in ("espeak-ng","espeak"):
        if eng[name]:
            lang="cmn" if p["lang"]=="zh" else "en"
            subprocess.run([eng[name],"-v",lang,"-s",str(int(175*eff_speed)),
                            "-p",str(max(0,min(99,int(50*eff_pitch)))),"-w",out_path,text],
                           check=True,timeout=timeout)
            return {"engine":name,"path":out_path,"speed":eff_speed,"pitch":eff_pitch,"unsupported":[]}
    if eng["say"]:
        subprocess.run([eng["say"],"-r",str(int(180*eff_speed)),"-o",out_path,text],check=True,timeout=timeout)
        return {"engine":"say","path":out_path,"speed":eff_speed,"pitch":eff_pitch,
                "unsupported":["pitch（say 无音调参数，未生效）"]}
    if eng["edge-tts"] and os.environ.get("PUPPY_ENABLE_EDGE_TTS")=="1":
        # 在线服务（微软 Edge TTS），默认关闭：显式设 PUPPY_ENABLE_EDGE_TTS=1 才用，文本会发往云端
        ev=os.environ.get("PUPPY_EDGE_VOICE","zh-CN-XiaoxiaoNeural" if p["lang"]=="zh" else "en-US-AriaNeural")
        subprocess.run([eng["edge-tts"],"--voice",ev,f"--rate={int((eff_speed-1)*100):+d}%",
                        f"--pitch={int((eff_pitch-1)*50):+d}Hz","--text",text,"--write-media",out_path],
                       check=True,timeout=timeout)
        return {"engine":"edge-tts(在线)","path":out_path,"speed":eff_speed,"pitch":eff_pitch,"unsupported":[]}
    raise RuntimeError("未检测到可用 TTS：请安装 piper(并设 PUPPY_PIPER_MODEL) / espeak-ng，或设 PUPPY_TTS_ENDPOINT 指向本地 TTS 服务（edge-tts 为在线服务，设 PUPPY_ENABLE_EDGE_TTS=1 才启用）。本软件不内置模型，不假装合成。")
# ---- 转写与导出（v1.1）----
def transcribe_result(audio_path,endpoint=None,timeout=300):
    """返回 {text, segments:[{start,end,text}]|None, source}。端点可回 segments；
    whisper 命令同时要 txt+srt 以拿到真实时间轴；都没有诚实报错。"""
    endpoint=endpoint or os.environ.get("PUPPY_ASR_ENDPOINT","")
    if endpoint:
        with open(audio_path,"rb") as f: payload=f.read()
        req=urllib.request.Request(endpoint,data=payload,headers={"Content-Type":"application/octet-stream"})
        with urllib.request.urlopen(req,timeout=timeout) as r: obj=json.loads(r.read())
        segs=obj.get("segments")
        return {"text":obj.get("text",""),"segments":segs,"source":"endpoint",
                "timing":"real" if segs else "none"}
    eng=detect_engines()
    if eng["whisper"]:
        outdir=os.path.dirname(os.path.abspath(audio_path))
        base=os.path.join(outdir,os.path.splitext(os.path.basename(audio_path))[0])
        subprocess.run([eng["whisper"],audio_path,"--output_format","all","--output_dir",outdir],
                       check=True,timeout=timeout)
        text=""
        if os.path.exists(base+".txt"):
            with open(base+".txt",encoding="utf-8") as f: text=f.read().strip()
        segs=None
        if os.path.exists(base+".srt"):
            with open(base+".srt",encoding="utf-8") as f: segs=parse_srt(f.read())
        return {"text":text,"segments":segs,"source":"whisper","timing":"real" if segs else "none"}
    raise RuntimeError("未检测到转写能力：请设 PUPPY_ASR_ENDPOINT 或安装 whisper 命令。本软件不内置模型，不假装转写。")
def transcribe(audio_path,endpoint=None,timeout=300):
    return transcribe_result(audio_path,endpoint,timeout)["text"]
def export_transcript(result,path,fmt=None):
    """result 为 transcribe_result 或纯文本。fmt txt/srt；有真实 segments 用真实时间轴，
    无则按句估时并在返回 note 标注 estimated。"""
    fmt=(fmt or os.path.splitext(path)[1].lstrip(".") or "txt").lower()
    if isinstance(result,str): result={"text":result,"segments":None}
    note=""
    if fmt=="srt":
        if result.get("segments"):
            content=srt_from_segments([{"text":s["text"],"duration":max(0.1,s["end"]-s["start"])}
                                       for s in result["segments"]],gap=0)
            # 上面用 duration+gap0 会丢真实间隔；直接按真实起止重排更准：
            content="\n".join(f"{i}\n{_ts(s['start'])} --> {_ts(s['end'])}\n{s['text']}\n"
                              for i,s in enumerate(result["segments"],1))
            note="真实时间轴（转写 segments）"
        else:
            content=make_srt(result.get("text","")); note="无时间轴，按字数估时（estimated），非真实对齐"
    elif fmt=="txt": content=result.get("text","")
    else: raise ValueError(f"不支持的导出格式: {fmt}（仅 txt/srt）")
    with open(path,"w",encoding="utf-8") as f: f.write(content)
    return {"path":path,"format":fmt,"note":note}
AUDIO_EXT={".wav",".mp3",".m4a",".ogg",".flac",".aiff"}
def scan_library(folder):
    items=[]
    if not os.path.isdir(folder): return items
    for name in sorted(os.listdir(folder)):
        path=os.path.join(folder,name)
        if not os.path.isfile(path) or os.path.splitext(name)[1].lower() not in AUDIO_EXT: continue
        dur=wav_duration(path) if name.lower().endswith(".wav") else None
        items.append({"name":name,"path":path,"size":os.path.getsize(path),
                      "duration":round(dur,2) if dur is not None else None,
                      "ext":os.path.splitext(name)[1].lower()})
    return items
def filter_library(items,query="",ext=None,min_duration=None,max_duration=None,sort="name"):
    out=[i for i in items if (not query or query.lower() in i["name"].lower())
         and (not ext or i.get("ext")==("."+ext.lower().lstrip(".")))
         and (min_duration is None or (i["duration"] is not None and i["duration"]>=min_duration))
         and (max_duration is None or (i["duration"] is not None and i["duration"]<=max_duration))]
    key={"name":lambda i:i["name"].lower(),"size":lambda i:-i["size"],
         "duration":lambda i:-(i["duration"] or 0)}.get(sort)
    if key is None: raise ValueError(f"未知排序: {sort}（name/size/duration）")
    return sorted(out,key=key)
def export_library_manifest(items,path,fmt=None):
    fmt=(fmt or os.path.splitext(path)[1].lstrip(".") or "csv").lower()
    if fmt=="json":
        with open(path,"w",encoding="utf-8") as f: json.dump(items,f,ensure_ascii=False,indent=2)
    elif fmt=="csv":
        with open(path,"w",encoding="utf-8",newline="") as f:
            w=csv.writer(f); w.writerow(["name","path","ext","size_bytes","duration_seconds"])
            for i in items: w.writerow([i["name"],i["path"],i.get("ext",""),i["size"],
                                         i["duration"] if i["duration"] is not None else ""])
    else: raise ValueError(f"不支持的清单格式: {fmt}（仅 csv/json）")
    return {"path":path,"format":fmt,"count":len(items),
            "total_duration":round(sum(i["duration"] or 0 for i in items),2)}
def delete_audio(library,path,confirm=False):
    lib=os.path.realpath(library); target=os.path.realpath(path)
    if os.path.dirname(target)!=lib: raise ValueError("只能删除音频库目录内的文件（防路径穿越）")
    if not confirm: raise ValueError("删除需 confirm=True 确认")
    os.remove(target); return target

# ---- v1.2 参考音频档案 / 角色库 / 克隆任务（对标 GPT-SoVITS / VoiceStudio，只学思路自写）----
# 诚实边界：本软件不内置任何语音克隆模型。克隆合成必须由用户自备并启动外部引擎
# （如 GPT-SoVITS api_v2 服务）并配置端点；无端点时明确报错，绝不假装克隆。
import hashlib, math, struct, time
EMOTION_PRESETS=[
 {"id":"calm","name":"平静","speed":1.0,"pitch":1.0,"desc":"日常对话","prompt_hint":"calm, natural"},
 {"id":"happy","name":"开心","speed":1.08,"pitch":1.12,"desc":"明快上扬","prompt_hint":"happy, cheerful"},
 {"id":"sad","name":"悲伤","speed":0.88,"pitch":0.92,"desc":"放慢压低","prompt_hint":"sad, soft"},
 {"id":"excited","name":"激昂","speed":1.15,"pitch":1.18,"desc":"宣传/解说高潮","prompt_hint":"excited, energetic"},
 {"id":"gentle","name":"温柔","speed":0.94,"pitch":1.06,"desc":"睡前故事/安慰","prompt_hint":"gentle, warm"},
 {"id":"serious","name":"严肃","speed":0.96,"pitch":0.9,"desc":"新闻/正式通知","prompt_hint":"serious, formal"},
 {"id":"narration","name":"旁白慢读","speed":0.9,"pitch":0.97,"desc":"纪录片旁白","prompt_hint":"slow narration"},
 {"id":"whisper","name":"耳语感","speed":0.92,"pitch":1.1,"desc":"仅语速音调近似，非真耳语声学","prompt_hint":"whispering"},
]
def emotion_preset(eid):
    for e in EMOTION_PRESETS:
        if e["id"]==eid or e["name"]==eid: return dict(e)
    raise ValueError(f"未知情感预设: {eid}（可选: {', '.join(e['id'] for e in EMOTION_PRESETS)}）")
def apply_emotion(eid,speed=1.0,pitch=1.0):
    """情感预设与用户语速/音调相乘后 clamp；返回参数+给外部引擎的提示词。
    注意：本地 piper/espeak 只能体现语速/音调变化，情感韵律需外部克隆引擎支持。"""
    e=emotion_preset(eid)
    return {"emotion":e["id"],"emotion_name":e["name"],
            "speed":clamp_speed(float(speed)*e["speed"]),"pitch":clamp_pitch(float(pitch)*e["pitch"]),
            "prompt_hint":e["prompt_hint"],
            "note":"语速/音调为本地可控部分；情感韵律取决于外部引擎是否支持 prompt_hint"}
def analyze_wav(path):
    """参考音频体检：时长/采样率/声道/位深/RMS/峰值/静音比 + 克隆就绪提示。
    判据参考 GPT-SoVITS 零样本常用 3–10 秒参考音频、VoiceStudio 5–15 秒更佳的公开说明。"""
    if not os.path.isfile(path): raise ValueError(f"文件不存在: {path}")
    try:
        with wave.open(path) as w:
            ch,sw,rate,n=w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes()
            raw=w.readframes(n)
    except (wave.Error,EOFError) as e:
        raise ValueError(f"不是可解析的 WAV 文件: {path}（{e}）。请先转成 WAV 再导入。")
    dur=n/rate if rate else 0.0
    # 取第一声道样本算电平（8/16/24/32 位 PCM）
    samples=[]
    if sw==1: samples=[(b-128)/128.0 for b in raw[::ch]]
    elif sw==2: samples=[v/32768.0 for v in struct.unpack("<%dh"%(len(raw)//2),raw[:len(raw)//2*2])[::ch]]
    elif sw==3:
        for i in range(0,len(raw)-2,3*ch):
            v=int.from_bytes(raw[i:i+3],"little",signed=True); samples.append(v/8388608.0)
    elif sw==4: samples=[v/2147483648.0 for v in struct.unpack("<%di"%(len(raw)//4),raw[:len(raw)//4*4])[::ch]]
    peak=max((abs(s) for s in samples),default=0.0)
    rms=math.sqrt(sum(s*s for s in samples)/len(samples)) if samples else 0.0
    silence=sum(1 for s in samples if abs(s)<0.01)/len(samples) if samples else 1.0
    hints=[]
    if dur<3: hints.append("时长<3秒：零样本克隆通常太短，建议 3–10 秒干净人声")
    elif dur>15: hints.append("时长>15秒：多数克隆引擎会截断，建议裁到 3–10 秒最干净一段")
    else: hints.append("时长在 3–10/15 秒参考区间内")
    if rate<16000: hints.append(f"采样率 {rate}Hz 偏低，建议 ≥16000Hz")
    if peak>=0.999: hints.append("峰值接近满幅，可能削波失真")
    if rms<0.02: hints.append("音量很低（RMS<0.02），建议先增益/重录")
    if silence>0.5: hints.append("静音占比>50%，建议裁掉首尾静音")
    if ch>1: hints.append("多声道：克隆引擎通常取单声道，建议转单声道")
    ready=3<=dur<=15 and rate>=16000 and rms>=0.02 and silence<=0.5
    return {"path":os.path.abspath(path),"duration":round(dur,3),"sample_rate":rate,"channels":ch,
            "sampwidth_bits":sw*8,"frames":n,"size_bytes":os.path.getsize(path),
            "peak":round(peak,4),"rms":round(rms,4),"silence_ratio":round(silence,3),
            "clone_ready":ready,"hints":hints}
class ReferenceLibrary:
    """角色库：每个角色 = 参考音频档案 + 逐字文本标注(prompt_text) + 语言/标签。
    prompt_text 必须是参考音频里说的话的逐字稿（GPT-SoVITS 的关键要求）。JSON 持久化。"""
    def __init__(self,path=None):
        self.path=path; self.characters={}
        if path and os.path.isfile(path):
            with open(path,encoding="utf-8") as f: self.characters=json.load(f).get("characters",{})
    def save(self,path=None):
        p=path or self.path
        if not p: raise ValueError("未指定角色库文件路径")
        os.makedirs(os.path.dirname(os.path.abspath(p)),exist_ok=True)
        with open(p,"w",encoding="utf-8") as f:
            json.dump({"characters":self.characters},f,ensure_ascii=False,indent=2)
        self.path=p; return p
    def add(self,name,wav_path,prompt_text,lang="zh",tags=None,notes="",copy_to=None,overwrite=False):
        name=(name or "").strip()
        if not name: raise ValueError("角色名不能为空")
        if name in self.characters and not overwrite: raise ValueError(f"角色已存在: {name}（overwrite=True 可覆盖）")
        if not (prompt_text or "").strip():
            raise ValueError("必须填写参考音频的逐字文本标注 prompt_text（音频里说的原话），克隆引擎靠它对齐韵律")
        info=analyze_wav(wav_path)
        stored=info["path"]
        if copy_to:
            os.makedirs(copy_to,exist_ok=True)
            stored=os.path.join(os.path.abspath(copy_to),name+os.path.splitext(wav_path)[1].lower())
            if os.path.abspath(wav_path)!=stored: shutil.copyfile(wav_path,stored)
            info=analyze_wav(stored)
        with open(stored,"rb") as f: digest=hashlib.sha256(f.read()).hexdigest()[:16]
        rec={"name":name,"ref_audio_path":stored,"prompt_text":prompt_text.strip(),"lang":lang,
             "tags":list(tags or []),"notes":notes,"sha256_16":digest,
             "analysis":{k:info[k] for k in ("duration","sample_rate","channels","sampwidth_bits","peak","rms","silence_ratio","clone_ready","hints")},
             "updated_at":int(time.time())}
        self.characters[name]=rec; return rec
    def get(self,name):
        if name not in self.characters: raise ValueError(f"角色不存在: {name}")
        return self.characters[name]
    def remove(self,name):
        rec=self.get(name); del self.characters[name]; return rec
    def update_annotation(self,name,prompt_text=None,lang=None,tags=None,notes=None):
        rec=self.get(name)
        if prompt_text is not None:
            if not prompt_text.strip(): raise ValueError("prompt_text 不能为空")
            rec["prompt_text"]=prompt_text.strip()
        if lang is not None: rec["lang"]=lang
        if tags is not None: rec["tags"]=list(tags)
        if notes is not None: rec["notes"]=notes
        rec["updated_at"]=int(time.time()); return rec
    def search(self,query="",tag=None,ready_only=False):
        out=[]
        for rec in self.characters.values():
            if query and query.lower() not in (rec["name"]+" "+rec["prompt_text"]+" "+rec["notes"]).lower(): continue
            if tag and tag not in rec["tags"]: continue
            if ready_only and not rec["analysis"]["clone_ready"]: continue
            out.append(rec)
        return sorted(out,key=lambda r:r["name"])
    def verify_files(self):
        """检查参考文件是否还在、哈希是否变了（防档案与文件脱节）。"""
        out=[]
        for rec in self.characters.values():
            p=rec["ref_audio_path"]
            if not os.path.isfile(p): out.append({"name":rec["name"],"status":"missing","path":p}); continue
            with open(p,"rb") as f: d=hashlib.sha256(f.read()).hexdigest()[:16]
            out.append({"name":rec["name"],"status":"ok" if d==rec["sha256_16"] else "changed","path":p})
        return out
    def export_dataset_list(self,path):
        """导出 GPT-SoVITS 训练集 .list 格式：音频路径|说话人|语言|逐字文本（只导出清单，不训练）。"""
        lines=[f"{r['ref_audio_path']}|{r['name']}|{r['lang']}|{r['prompt_text']}"
               for r in sorted(self.characters.values(),key=lambda x:x["name"])]
        with open(path,"w",encoding="utf-8") as f: f.write("\n".join(lines)+("\n" if lines else ""))
        return {"path":path,"count":len(lines)}
# ---- 外部克隆引擎端点配置与任务队列 ----
CLONE_STYLES=("gpt-sovits","generic")
def validate_clone_endpoint(url,style="gpt-sovits"):
    if style not in CLONE_STYLES: raise ValueError(f"未知克隆端点风格: {style}（{CLONE_STYLES}）")
    url=(url or "").strip().rstrip("/")
    if not url: raise ValueError("未配置克隆引擎端点：本软件无内置克隆模型，请自备 GPT-SoVITS 等引擎并填其服务地址（如 http://127.0.0.1:9880）")
    if not re.match(r"^https?://[^/\s]+",url): raise ValueError(f"端点地址不合法: {url}")
    return {"url":url,"style":style,
            "note":"外部引擎负责真正的克隆合成；本软件只组装参考音频档案与参数并发送请求"}
def build_clone_payload(text,character,emotion="calm",speed=1.0,pitch=1.0,style="gpt-sovits",text_lang=None,aux_characters=None):
    if not (text or "").strip(): raise ValueError("克隆文本不能为空")
    eff=apply_emotion(emotion,speed,pitch)
    if style=="gpt-sovits":
        # 对齐 GPT-SoVITS api_v2 的公开请求字段（只学接口形状，不含其代码）
        payload={"text":text.strip(),"text_lang":text_lang or character["lang"],
                 "ref_audio_path":character["ref_audio_path"],"prompt_text":character["prompt_text"],
                 "prompt_lang":character["lang"],"speed_factor":eff["speed"],
                 "media_type":"wav","streaming_mode":False}
        if aux_characters:
            payload["aux_ref_audio_paths"]=[c["ref_audio_path"] for c in aux_characters]
    elif style=="generic":
        payload={"text":text.strip(),"character":character["name"],
                 "ref_audio_path":character["ref_audio_path"],"prompt_text":character["prompt_text"],
                 "lang":text_lang or character["lang"],"speed":eff["speed"],"pitch":eff["pitch"],
                 "emotion":eff["emotion"],"emotion_hint":eff["prompt_hint"]}
    else: raise ValueError(f"未知克隆端点风格: {style}")
    return {"payload":payload,"effective":eff}
@dataclass
class CloneJob:
    text:str; character:str; emotion:str="calm"; speed:float=1.0; pitch:float=1.0
    status:str="待克隆"; output:str=""; error:str=""
class CloneQueue:
    def __init__(self): self.jobs=[]
    def add(self,text,character,emotion="calm",speed=1.0,pitch=1.0):
        if not (text or "").strip(): raise ValueError("文本不能为空")
        emotion_preset(emotion)
        j=CloneJob(text.strip(),character,emotion,clamp_speed(speed),clamp_pitch(pitch))
        self.jobs.append(j); return j
    def remove(self,i): return self.jobs.pop(i)
    def move(self,i,delta):
        j=self.jobs.pop(i); k=max(0,min(len(self.jobs),i+delta)); self.jobs.insert(k,j); return k
    def save(self,path):
        with open(path,"w",encoding="utf-8") as f: json.dump([asdict(j) for j in self.jobs],f,ensure_ascii=False,indent=2)
    @classmethod
    def load(cls,path):
        q=cls()
        with open(path,encoding="utf-8") as f: q.jobs=[CloneJob(**d) for d in json.load(f)]
        return q
def run_clone_job(job,library,out_path,endpoint=None,style="gpt-sovits",timeout=300):
    """真发送到用户自备的外部克隆引擎。无端点/连不上/引擎报错都诚实抛出并记入 job.error。"""
    endpoint=endpoint or os.environ.get("PUPPY_CLONE_ENDPOINT","")
    style=style or os.environ.get("PUPPY_CLONE_STYLE","gpt-sovits")
    try:
        cfg=validate_clone_endpoint(endpoint,style)
        character=library.get(job.character)
        if not os.path.isfile(character["ref_audio_path"]):
            raise ValueError(f"参考音频文件已丢失: {character['ref_audio_path']}，请重新导入角色 {job.character}")
        built=build_clone_payload(job.text,character,job.emotion,job.speed,job.pitch,style)
        req=urllib.request.Request(cfg["url"],data=json.dumps(built["payload"]).encode(),
                                   headers={"Content-Type":"application/json"})
        try:
            with urllib.request.urlopen(req,timeout=timeout) as r: data=r.read()
        except Exception as e:
            raise RuntimeError(f"克隆引擎端点请求失败（{cfg['url']}）：{e}。请确认外部引擎（如 GPT-SoVITS api_v2）已启动；本软件无内置克隆模型，不假装克隆。")
        if data[:1]==b"{":
            obj=json.loads(data)
            if "audio_base64" not in obj: raise RuntimeError(f"克隆引擎返回了 JSON 但无 audio_base64: {str(obj)[:200]}")
            data=base64.b64decode(obj["audio_base64"])
        if len(data)<44: raise RuntimeError("克隆引擎返回的音频数据过短，疑似失败响应，未保存为成品")
        os.makedirs(os.path.dirname(os.path.abspath(out_path)),exist_ok=True)
        with open(out_path,"wb") as f: f.write(data)
        job.status="已完成"; job.output=out_path; job.error=""
        return {"engine":f"clone-endpoint({style})","path":out_path,"character":job.character,
                "effective":built["effective"],"duration":wav_duration(out_path)}
    except Exception as e:
        job.status="失败"; job.error=str(e); raise
def run_clone_queue(queue,library,out_dir,endpoint=None,style="gpt-sovits",timeout=300):
    """逐个执行克隆任务；单个失败不中断整队，结果逐条记录（成功/失败原因）。"""
    os.makedirs(out_dir,exist_ok=True); results=[]
    for i,job in enumerate(queue.jobs,1):
        out=os.path.join(out_dir,f"clone_{i:03d}_{job.character}.wav")
        try: results.append({"index":i,"ok":True,**run_clone_job(job,library,out,endpoint,style,timeout)})
        except Exception as e: results.append({"index":i,"ok":False,"character":job.character,"error":str(e)})
    return {"total":len(queue.jobs),"succeeded":sum(1 for r in results if r["ok"]),"results":results}
