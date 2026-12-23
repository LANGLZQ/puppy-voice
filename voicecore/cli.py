import argparse, json, os, sys
from . import core, __version__
def _read(path):
    with open(path,encoding="utf-8") as f: return f.read()
def _write(path,content):
    with open(path,"w",encoding="utf-8") as f: f.write(content)
def main(argv=None):
    ap=argparse.ArgumentParser(prog="puppy-voice",description="小狗配音")
    ap.add_argument("--version","-V",action="version",version=f"puppy-voice {__version__}")
    sub=ap.add_subparsers(dest="cmd",required=True)
    sub.add_parser("presets"); sub.add_parser("engines")
    p=sub.add_parser("srt",help="生成 SRT（--audio/--duration 用真实总时长对齐）")
    p.add_argument("text"); p.add_argument("-o","--out"); p.add_argument("--speed",type=float,default=1.0)
    p.add_argument("--duration",type=float,help="真实音频总时长(秒)，按比例对齐")
    p.add_argument("--audio",help="WAV 文件，读真实时长对齐")
    p=sub.add_parser("srt-shift"); p.add_argument("file"); p.add_argument("offset",type=float); p.add_argument("-o","--out")
    p=sub.add_parser("segments",help="长文本智能分段计划（不合成）")
    p.add_argument("text",nargs="?"); p.add_argument("--file"); p.add_argument("--max-chars",type=int,default=120)
    p=sub.add_parser("synth"); p.add_argument("text"); p.add_argument("--voice",default="zh-female")
    p.add_argument("-o","--out",default="output.wav"); p.add_argument("--endpoint")
    p.add_argument("--speed",type=float,default=1.0); p.add_argument("--pitch",type=float,default=1.0)
    p=sub.add_parser("synth-segments",help="逐段合成+拼接清单（manifest.json/csv + segments.srt）")
    p.add_argument("text",nargs="?"); p.add_argument("--file"); p.add_argument("--voice",default="zh-female")
    p.add_argument("--out-dir",default="segments_out"); p.add_argument("--endpoint")
    p.add_argument("--speed",type=float,default=1.0); p.add_argument("--pitch",type=float,default=1.0)
    p.add_argument("--max-chars",type=int,default=120); p.add_argument("--no-concat",action="store_true")
    p=sub.add_parser("batch-import",help="批量导入 txt(多行/段落)/CSV(text,voice,speed,pitch) 到队列 JSON")
    p.add_argument("file"); p.add_argument("-o","--out",default="queue.json"); p.add_argument("--voice",default="zh-female")
    p=sub.add_parser("transcribe"); p.add_argument("audio"); p.add_argument("--endpoint")
    p.add_argument("-o","--out"); p.add_argument("--format",choices=["txt","srt"],default="txt")
    p=sub.add_parser("library"); p.add_argument("folder")
    p.add_argument("--query",default=""); p.add_argument("--ext"); p.add_argument("--sort",default="name")
    p.add_argument("--min-duration",type=float); p.add_argument("--max-duration",type=float)
    p.add_argument("--export",help="导出清单 .csv/.json")
    p=sub.add_parser("queue-demo"); p.add_argument("-o","--out",default="queue.json")
    # v1.2 参考音频角色库 / 情感预设 / 克隆队列（无内置克隆模型，需外部引擎端点）
    p=sub.add_parser("ref-analyze",help="参考音频体检（时长/采样率/RMS/克隆就绪提示）"); p.add_argument("wav")
    p=sub.add_parser("ref-add",help="导入参考音频建角色档案（须逐字标注）")
    p.add_argument("name"); p.add_argument("wav"); p.add_argument("--prompt-text",required=True,help="参考音频里说的原话")
    p.add_argument("--lang",default="zh"); p.add_argument("--tags",default=""); p.add_argument("--notes",default="")
    p.add_argument("--library",default="characters.json"); p.add_argument("--copy-to"); p.add_argument("--overwrite",action="store_true")
    p=sub.add_parser("ref-list",help="列/搜角色库"); p.add_argument("--library",default="characters.json")
    p.add_argument("--query",default=""); p.add_argument("--tag"); p.add_argument("--ready-only",action="store_true")
    p.add_argument("--verify",action="store_true",help="校验参考文件是否存在/哈希是否变化")
    p=sub.add_parser("ref-annotate",help="改角色标注"); p.add_argument("name"); p.add_argument("--library",default="characters.json")
    p.add_argument("--prompt-text"); p.add_argument("--lang"); p.add_argument("--notes")
    p=sub.add_parser("ref-remove"); p.add_argument("name"); p.add_argument("--library",default="characters.json")
    p=sub.add_parser("ref-export-list",help="导出 GPT-SoVITS 风格 .list 清单"); p.add_argument("-o","--out",default="dataset.list")
    p.add_argument("--library",default="characters.json")
    sub.add_parser("emotion-presets",help="情感/语速参数预设")
    p=sub.add_parser("clone-plan",help="只看将发送给外部克隆引擎的请求体（不发送）")
    p.add_argument("text"); p.add_argument("--character",required=True); p.add_argument("--library",default="characters.json")
    p.add_argument("--emotion",default="calm"); p.add_argument("--speed",type=float,default=1.0); p.add_argument("--pitch",type=float,default=1.0)
    p.add_argument("--style",default="gpt-sovits",choices=list(core.CLONE_STYLES))
    p=sub.add_parser("clone-add",help="克隆任务入队"); p.add_argument("text"); p.add_argument("--character",required=True)
    p.add_argument("--emotion",default="calm"); p.add_argument("--speed",type=float,default=1.0); p.add_argument("--pitch",type=float,default=1.0)
    p.add_argument("--queue",default="clone_queue.json")
    p=sub.add_parser("clone-list"); p.add_argument("--queue",default="clone_queue.json")
    p=sub.add_parser("clone-run",help="执行克隆队列（需 --endpoint 或 PUPPY_CLONE_ENDPOINT 指向自备引擎）")
    p.add_argument("--queue",default="clone_queue.json"); p.add_argument("--library",default="characters.json")
    p.add_argument("--out-dir",default="clone_out"); p.add_argument("--endpoint")
    p.add_argument("--style",default="gpt-sovits",choices=list(core.CLONE_STYLES))
    a=ap.parse_args(argv)
    try:
        if a.cmd=="presets": print(json.dumps(core.PRESETS,ensure_ascii=False,indent=2))
        elif a.cmd=="engines":
            print(json.dumps(core.detect_engines(),ensure_ascii=False,indent=2))
            print("PUPPY_TTS_ENDPOINT=",os.environ.get("PUPPY_TTS_ENDPOINT","(未设)")," PUPPY_ASR_ENDPOINT=",os.environ.get("PUPPY_ASR_ENDPOINT","(未设)"),
                  " PUPPY_ENABLE_EDGE_TTS=",os.environ.get("PUPPY_ENABLE_EDGE_TTS","(未设,在线服务默认关)"))
        elif a.cmd=="srt":
            total=a.duration
            if a.audio:
                total=core.wav_duration(a.audio)
                if total is None: print("警告: 读不到 WAV 真实时长，退回估时",file=sys.stderr)
            s=core.make_srt(a.text,a.speed,total_duration=total)
            print("时长来源:",f"真实总时长 {total}s 按比例对齐" if total else "估算（estimated）",file=sys.stderr)
            if a.out: _write(a.out,s); print("已写",a.out)
            else: print(s)
        elif a.cmd=="srt-shift":
            s=core.shift_srt(_read(a.file),a.offset)
            if a.out: _write(a.out,s); print("已写",a.out)
            else: print(s)
        elif a.cmd=="segments":
            text=_read(a.file) if a.file else (a.text or "")
            print(json.dumps(core.plan_segments(text,max_chars=a.max_chars),ensure_ascii=False,indent=2))
        elif a.cmd=="synth":
            print(json.dumps(core.synthesize(a.text,a.voice,a.out,a.endpoint,speed=a.speed,pitch=a.pitch),ensure_ascii=False))
        elif a.cmd=="synth-segments":
            text=_read(a.file) if a.file else (a.text or "")
            m=core.synthesize_segments(text,a.voice,a.out_dir,endpoint=a.endpoint,speed=a.speed,
                                       pitch=a.pitch,max_chars=a.max_chars,concat=not a.no_concat)
            print(json.dumps(m,ensure_ascii=False,indent=2))
        elif a.cmd=="batch-import":
            fmt=os.path.splitext(a.file)[1].lstrip(".").lower() or None
            q=core.VoiceQueue(); r=core.import_batch(q,_read(a.file),fmt=fmt,default_voice=a.voice)
            q.save(a.out); print(f"已导入 {r['added']} 条到 {a.out}，坏行 {len(r['errors'])}: {r['errors']}")
        elif a.cmd=="transcribe":
            res=core.transcribe_result(a.audio,a.endpoint)
            if a.out: print(core.export_transcript(res,a.out,a.format))
            else: print(res["text"])
        elif a.cmd=="library":
            items=core.filter_library(core.scan_library(a.folder),query=a.query,ext=a.ext,sort=a.sort,
                                      min_duration=a.min_duration,max_duration=a.max_duration)
            print(json.dumps(items,ensure_ascii=False,indent=2))
            if a.export: print(core.export_library_manifest(items,a.export))
        elif a.cmd=="queue-demo":
            q=core.VoiceQueue(); q.add("欢迎使用小狗配音。","zh-female"); q.add("第二段旁白。","zh-male"); q.save(a.out); print("队列已保存",a.out,len(q.jobs),"条")
        elif a.cmd=="ref-analyze": print(json.dumps(core.analyze_wav(a.wav),ensure_ascii=False,indent=2))
        elif a.cmd=="ref-add":
            lib=core.ReferenceLibrary(a.library)
            rec=lib.add(a.name,a.wav,a.prompt_text,lang=a.lang,tags=[t for t in a.tags.split(",") if t],
                        notes=a.notes,copy_to=a.copy_to,overwrite=a.overwrite); lib.save()
            print(json.dumps(rec,ensure_ascii=False,indent=2))
        elif a.cmd=="ref-list":
            lib=core.ReferenceLibrary(a.library)
            print(json.dumps(lib.verify_files() if a.verify else lib.search(a.query,a.tag,a.ready_only),ensure_ascii=False,indent=2))
        elif a.cmd=="ref-annotate":
            lib=core.ReferenceLibrary(a.library)
            print(json.dumps(lib.update_annotation(a.name,a.prompt_text,a.lang,notes=a.notes),ensure_ascii=False,indent=2)); lib.save()
        elif a.cmd=="ref-remove":
            lib=core.ReferenceLibrary(a.library); lib.remove(a.name); lib.save(); print("已删除角色",a.name)
        elif a.cmd=="ref-export-list": print(core.ReferenceLibrary(a.library).export_dataset_list(a.out))
        elif a.cmd=="emotion-presets": print(json.dumps(core.EMOTION_PRESETS,ensure_ascii=False,indent=2))
        elif a.cmd=="clone-plan":
            lib=core.ReferenceLibrary(a.library)
            print(json.dumps(core.build_clone_payload(a.text,lib.get(a.character),a.emotion,a.speed,a.pitch,a.style),ensure_ascii=False,indent=2))
            print("提示: 本软件无内置克隆模型；真正合成需 clone-run 指向自备外部引擎端点。",file=sys.stderr)
        elif a.cmd=="clone-add":
            q=core.CloneQueue.load(a.queue) if os.path.isfile(a.queue) else core.CloneQueue()
            q.add(a.text,a.character,a.emotion,a.speed,a.pitch); q.save(a.queue); print("克隆任务已入队，共",len(q.jobs),"条")
        elif a.cmd=="clone-list":
            q=core.CloneQueue.load(a.queue)
            print(json.dumps([vars(j) for j in q.jobs],ensure_ascii=False,indent=2))
        elif a.cmd=="clone-run":
            q=core.CloneQueue.load(a.queue); lib=core.ReferenceLibrary(a.library)
            r=core.run_clone_queue(q,lib,a.out_dir,endpoint=a.endpoint,style=a.style); q.save(a.queue)
            print(json.dumps(r,ensure_ascii=False,indent=2))
            if r["succeeded"]<r["total"]: return 1
    except Exception as e: print("错误:",e,file=sys.stderr); return 1
    return 0
