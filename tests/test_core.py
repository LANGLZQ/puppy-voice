import json, os, sys, tempfile, unittest, wave, struct
sys.path.insert(0,os.path.join(os.path.dirname(__file__),".."))
from voicecore import core
class T(unittest.TestCase):
    def test_presets(self): self.assertGreaterEqual(len(core.PRESETS),6); self.assertEqual(core.preset("zh-female")["lang"],"zh")
    def test_bad_preset(self): self.assertRaises(ValueError,core.preset,"nope")
    def test_split(self): self.assertEqual(len(core.split_sentences("你好。今天天气好！真的吗？")),3)
    def test_split_long(self): self.assertTrue(all(len(s)<=45 for s in core.split_sentences("这是一个很长的句子，"*10+"结束。")))
    def test_srt(self):
        s=core.make_srt("第一句。第二句比较长一点点。"); cues=core.parse_srt(s)
        self.assertEqual(len(cues),2); self.assertLess(cues[0]["start"],cues[1]["start"]); self.assertIn("-->",s)
    def test_shift(self):
        cues=core.parse_srt(core.shift_srt(core.make_srt("你好。"),2.0)); self.assertAlmostEqual(cues[0]["start"],2.0,places=2)
    def test_queue(self):
        q=core.VoiceQueue(); q.add("一"); q.add("二","zh-male"); q.move(1,-1); self.assertEqual(q.jobs[0].text,"二")
        with tempfile.TemporaryDirectory() as d:
            p=os.path.join(d,"q.json"); q.save(p); self.assertEqual(len(core.VoiceQueue.load(p).jobs),2)
    def test_queue_empty(self): self.assertRaises(ValueError,core.VoiceQueue().add,"  ")
    def test_engines_keys(self): self.assertIn("piper",core.detect_engines())
    def test_synth_honest_or_works(self):
        with tempfile.TemporaryDirectory() as d:
            out=os.path.join(d,"o.wav")
            try:
                r=core.synthesize("hello","en-female",out); self.assertTrue(os.path.getsize(out)>0)
            except RuntimeError as e: self.assertIn("不假装",str(e))
    def test_transcribe_honest(self):
        if not core.detect_engines()["whisper"] and not os.environ.get("PUPPY_ASR_ENDPOINT"):
            self.assertRaises(RuntimeError,core.transcribe,"x.wav")
    def test_library_and_delete_guard(self):
        with tempfile.TemporaryDirectory() as d:
            p=os.path.join(d,"a.wav")
            with wave.open(p,"wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(struct.pack("<h",0)*8000)
            items=core.scan_library(d); self.assertEqual(items[0]["duration"],1.0)
            self.assertRaises(ValueError,core.delete_audio,d,p,confirm=False)
            self.assertRaises(ValueError,core.delete_audio,d,"/etc/passwd",confirm=True)
            core.delete_audio(d,p,confirm=True); self.assertFalse(os.path.exists(p))

    # ---- v1.1 ----
    def test_plan_segments_long(self):
        text="第一段讲背景，内容比较长需要继续补充说明。"*8+"\n\n"+"第二段。"+"短句。"*3
        plan=core.plan_segments(text,max_chars=60)
        self.assertGreaterEqual(len(plan),3); self.assertTrue(all(len(x["text"])<=75 for x in plan))
        self.assertEqual(plan[0]["duration_source"],"estimated"); self.assertGreater(plan[0]["est_seconds"],0)
    def test_plan_segments_empty(self): self.assertEqual(core.plan_segments("  "),[])
    def test_srt_aligned_total(self):
        cues=core.parse_srt(core.make_srt("第一句。第二句比较长一点点。第三句。",total_duration=10.0))
        self.assertAlmostEqual(cues[-1]["end"],10.0,delta=0.05)
    def test_srt_from_real_segments(self):
        s=core.srt_from_segments([{"text":"甲","duration":2.0},{"text":"乙","duration":3.0}],gap=0.5)
        cues=core.parse_srt(s); self.assertAlmostEqual(cues[1]["start"],2.5); self.assertAlmostEqual(cues[1]["end"],5.5)
    def test_batch_txt_and_csv(self):
        rows,err=core.parse_batch("第一行\n第二行\n第三行","txt"); self.assertEqual(len(rows),3)
        rows,err=core.parse_batch("text,voice,speed,pitch\n你好,zh-male,1.2,0.9\n坏行,nope,1,1\n世界,zh-female,9,9","csv")
        self.assertEqual(len(rows),2); self.assertEqual(len(err),1)
        self.assertEqual(rows[0]["speed"],1.2); self.assertEqual(rows[1]["speed"],2.0)  # clamp
        q=core.VoiceQueue(); r=core.import_batch(q,"甲\n乙","txt"); self.assertEqual(r["added"],2)
    def test_batch_csv_no_header(self):
        rows,err=core.parse_batch("你好,zh-news,1.1\n世界","csv"); self.assertEqual(len(rows),2); self.assertEqual(rows[0]["voice"],"zh-news")
    def test_concat_wavs_and_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            def mk(name,rate,n=8000):
                p=os.path.join(d,name)
                with wave.open(p,"wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(struct.pack("<h",0)*n)
                return p
            a,b=mk("a.wav",8000),mk("b.wav",8000)
            r=core.concat_wavs([a,b],os.path.join(d,"m.wav"),gap_seconds=0.5)
            self.assertAlmostEqual(r["duration"],2.5,delta=0.01)
            c=mk("c.wav",16000,16000)
            self.assertRaises(ValueError,core.concat_wavs,[a,c],os.path.join(d,"x.wav"))
    def test_library_filter_export(self):
        with tempfile.TemporaryDirectory() as d:
            for name,n in [("intro.wav",8000),("outro.wav",24000)]:
                with wave.open(os.path.join(d,name),"wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(struct.pack("<h",0)*n)
            items=core.scan_library(d)
            self.assertEqual(len(core.filter_library(items,query="intro")),1)
            self.assertEqual(len(core.filter_library(items,min_duration=2)),1)
            self.assertEqual(core.filter_library(items,sort="duration")[0]["name"],"outro.wav")
            out=os.path.join(d,"list.csv"); r=core.export_library_manifest(items,out)
            self.assertEqual(r["count"],2); self.assertAlmostEqual(r["total_duration"],4.0)
            with open(out,encoding="utf-8") as f: self.assertIn("intro.wav",f.read())
    def test_export_transcript(self):
        with tempfile.TemporaryDirectory() as d:
            res={"text":"你好。世界。","segments":[{"start":0.0,"end":1.5,"text":"你好。"},{"start":2.0,"end":3.0,"text":"世界。"}]}
            p=os.path.join(d,"t.srt"); r=core.export_transcript(res,p)
            with open(p,encoding="utf-8") as f: cues=core.parse_srt(f.read())
            self.assertAlmostEqual(cues[1]["start"],2.0); self.assertIn("真实",r["note"])
            p2=os.path.join(d,"t2.srt"); r2=core.export_transcript("你好。世界。",p2)
            self.assertIn("estimated",r2["note"])
            p3=os.path.join(d,"t.txt"); core.export_transcript(res,p3)
            with open(p3,encoding="utf-8") as f: self.assertEqual(f.read(),"你好。世界。")
    def test_speed_pitch_clamp_and_queue_pitch(self):
        self.assertEqual(core.clamp_speed(9),2.0); self.assertEqual(core.clamp_pitch(0.1),0.5)
        q=core.VoiceQueue(); j=q.add("你好","zh-female",speed=1.3,pitch=0.8)
        self.assertEqual((j.speed,j.pitch),(1.3,0.8))
        with tempfile.TemporaryDirectory() as d:
            p=os.path.join(d,"q.json"); q.save(p); self.assertEqual(core.VoiceQueue.load(p).jobs[0].pitch,0.8)
    def test_synth_segments_honest_without_engine(self):
        # 有引擎则真合成出清单；无引擎诚实报错且 manifest 记录 error
        with tempfile.TemporaryDirectory() as d:
            try:
                m=core.synthesize_segments("第一句。第二句。","en-female",d)
                self.assertTrue(os.path.exists(os.path.join(d,"manifest.csv")))
                self.assertTrue(os.path.exists(os.path.join(d,"segments.srt")))
                self.assertGreaterEqual(len(m["segments"]),1)
            except RuntimeError as e:
                self.assertIn("不假装",str(e))
                with open(os.path.join(d,"manifest.json"),encoding="utf-8") as f:
                    self.assertIn("error",json.load(f))
    def test_version(self):
        from voicecore import __version__; self.assertEqual(__version__,"1.2.0")
        from voicecore.cli import main
        with self.assertRaises(SystemExit) as cm: main(["--version"])
        self.assertEqual(cm.exception.code,0)

    # ---- v1.2 参考音频/角色库/克隆 ----
    def _ref_wav(self,d,name="ref.wav",rate=16000,secs=5,amp=8000):
        p=os.path.join(d,name)
        with wave.open(p,"wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
            w.writeframes(b"".join(struct.pack("<h",int(amp*((i%50)/50-0.5)*2)) for i in range(rate*secs)))
        return p
    def test_analyze_wav_ready_and_hints(self):
        with tempfile.TemporaryDirectory() as d:
            info=core.analyze_wav(self._ref_wav(d))
            self.assertEqual((info["duration"],info["sample_rate"],info["channels"]),(5.0,16000,1))
            self.assertTrue(info["clone_ready"]); self.assertGreater(info["rms"],0.02)
            short=core.analyze_wav(self._ref_wav(d,"s.wav",rate=8000,secs=1))
            self.assertFalse(short["clone_ready"]); self.assertTrue(any("3" in h for h in short["hints"]))
    def test_analyze_wav_rejects_non_wav(self):
        with tempfile.TemporaryDirectory() as d:
            p=os.path.join(d,"x.wav")
            with open(p,"wb") as f: f.write(b"not a wav at all")
            self.assertRaises(ValueError,core.analyze_wav,p)
            self.assertRaises(ValueError,core.analyze_wav,os.path.join(d,"no.wav"))
    def test_reference_library_crud_search_verify(self):
        with tempfile.TemporaryDirectory() as d:
            lib=core.ReferenceLibrary(os.path.join(d,"chars.json"))
            rec=lib.add("旁白君",self._ref_wav(d),"大家好，欢迎收听。",tags=["男声"],copy_to=os.path.join(d,"refs"))
            self.assertTrue(os.path.isfile(rec["ref_audio_path"])); lib.save()
            lib2=core.ReferenceLibrary(os.path.join(d,"chars.json"))
            self.assertEqual(lib2.get("旁白君")["prompt_text"],"大家好，欢迎收听。")
            self.assertEqual(len(lib2.search(query="欢迎")),1); self.assertEqual(len(lib2.search(tag="男声")),1)
            self.assertEqual(lib2.verify_files()[0]["status"],"ok")
            lib2.update_annotation("旁白君",prompt_text="大家好，欢迎收听本节目。",notes="正式")
            self.assertIn("本节目",lib2.get("旁白君")["prompt_text"])
            self.assertRaises(ValueError,lib2.add,"旁白君",self._ref_wav(d,"r2.wav"),"x")
            lib2.remove("旁白君"); self.assertRaises(ValueError,lib2.get,"旁白君")
    def test_reference_library_requires_prompt_text(self):
        with tempfile.TemporaryDirectory() as d:
            lib=core.ReferenceLibrary()
            self.assertRaises(ValueError,lib.add,"甲",self._ref_wav(d),"  ")
    def test_export_dataset_list_format(self):
        with tempfile.TemporaryDirectory() as d:
            lib=core.ReferenceLibrary(); lib.add("甲",self._ref_wav(d),"你好世界。",lang="zh")
            out=os.path.join(d,"data.list"); r=lib.export_dataset_list(out)
            with open(out,encoding="utf-8") as f: line=f.read().strip()
            self.assertEqual(r["count"],1); self.assertTrue(line.endswith("|甲|zh|你好世界。"))
    def test_emotion_presets_apply_and_clamp(self):
        self.assertGreaterEqual(len(core.EMOTION_PRESETS),6)
        eff=core.apply_emotion("excited",1.0,1.0); self.assertGreater(eff["speed"],1.0)
        self.assertEqual(core.apply_emotion("开心")["emotion"],"happy")
        self.assertEqual(core.apply_emotion("excited",9,9)["speed"],2.0)
        self.assertRaises(ValueError,core.emotion_preset,"nope")
    def test_clone_payload_gpt_sovits_and_generic(self):
        with tempfile.TemporaryDirectory() as d:
            lib=core.ReferenceLibrary(); rec=lib.add("甲",self._ref_wav(d),"参考原话。")
            b=core.build_clone_payload("新台词。",rec,"happy",style="gpt-sovits")
            self.assertEqual(b["payload"]["ref_audio_path"],rec["ref_audio_path"])
            self.assertEqual(b["payload"]["prompt_text"],"参考原话。")
            self.assertAlmostEqual(b["payload"]["speed_factor"],1.08)
            g=core.build_clone_payload("新台词。",rec,"sad",style="generic")
            self.assertEqual(g["payload"]["emotion"],"sad"); self.assertLess(g["payload"]["speed"],1.0)
    def test_clone_endpoint_validation_honest(self):
        self.assertRaises(ValueError,lambda:core.validate_clone_endpoint(""))
        self.assertRaises(ValueError,lambda:core.validate_clone_endpoint("ftp://x"))
        self.assertRaises(ValueError,lambda:core.validate_clone_endpoint("http://127.0.0.1:9880","nope"))
        self.assertEqual(core.validate_clone_endpoint("http://127.0.0.1:9880/")["url"],"http://127.0.0.1:9880")
    def test_clone_queue_persist_and_honest_failure(self):
        with tempfile.TemporaryDirectory() as d:
            q=core.CloneQueue(); q.add("台词一","甲","gentle"); q.add("台词二","甲")
            q.move(1,-1); p=os.path.join(d,"cq.json"); q.save(p)
            self.assertEqual(core.CloneQueue.load(p).jobs[0].text,"台词二")
            lib=core.ReferenceLibrary(); lib.add("甲",self._ref_wav(d),"参考原话。")
            # 无端点：诚实报错，不产假音频，job 记失败
            job=q.jobs[0]
            with self.assertRaises(ValueError) as cm:
                core.run_clone_job(job,lib,os.path.join(d,"o.wav"),endpoint="")
            self.assertIn("无内置克隆模型",str(cm.exception)); self.assertEqual(job.status,"失败")
            r=core.run_clone_queue(q,lib,os.path.join(d,"out"),endpoint="")
            self.assertEqual((r["total"],r["succeeded"]),(2,0))
    def test_clone_run_against_local_fake_engine(self):
        # 本地起一个假的外部引擎 HTTP 服务，验证真请求/真落盘（引擎本身非本软件提供）
        import threading
        from http.server import BaseHTTPRequestHandler,HTTPServer
        seen={}
        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                body=self.rfile.read(int(self.headers["Content-Length"])); seen.update(json.loads(body))
                import io as _io
                buf=_io.BytesIO()
                with wave.open(buf,"wb") as w:
                    w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
                    w.writeframes(struct.pack("<h",1000)*16000)
                data=buf.getvalue(); self.send_response(200)
                self.send_header("Content-Type","audio/wav"); self.send_header("Content-Length",str(len(data))); self.end_headers()
                self.wfile.write(data)
            def log_message(self,*a): pass
        srv=HTTPServer(("127.0.0.1",0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as d:
                lib=core.ReferenceLibrary(); lib.add("甲",self._ref_wav(d),"参考原话。")
                job=core.CloneJob("克隆这句。","甲","happy")
                out=os.path.join(d,"clone.wav")
                r=core.run_clone_job(job,lib,out,endpoint=f"http://127.0.0.1:{srv.server_port}")
                self.assertEqual(job.status,"已完成"); self.assertAlmostEqual(r["duration"],1.0)
                self.assertEqual(seen["prompt_text"],"参考原话。"); self.assertEqual(seen["text"],"克隆这句。")
        finally: srv.shutdown()
if __name__=="__main__": unittest.main()
