# 小狗配音（puppy-voice）v1.2.0

配音队列、参考音频角色库、外部克隆引擎对接、情感预设、SRT 字幕与音频管理

## 功能
- 文本配音队列（增删/移位/JSON 持久化，含语速/音调）
- 长文本智能分段：段落→句子→合并短句/拆长句，分段加入队列或逐段合成，产出编号音频 + manifest.json/csv 拼接清单 + merged.wav 真拼接（同参数 WAV，段间静音）+ segments.srt
- 批量导入：txt 多行/空行分段、CSV（text,voice,speed,pitch，有/无表头），坏行单独报告不中断整批
- 语速（0.5–2.0）/音调（0.5–1.8）参数：端点全传、espeak 两者支持、piper 语速转 --length_scale、say 仅语速；不支持的引擎在结果 unsupported 里诚实标注
- 声音预设（语速/音调/语言）
- 检测 piper/espeak-ng/espeak/say 并真调用；本地 TTS 端点对接
- 转写端点/whisper 命令对接（无则诚实报错）
- SRT 按句分段生成、解析、整体平移；对齐改进：分段合成用每段真实时长排轴，`srt --audio/--duration` 用真实总时长按比例缩放，无真实时长时估时并标注 estimated
- 音频文件库扫描（WAV 时长/大小）、搜索/格式/时长筛选与排序、导出 CSV/JSON 清单、安全删除（限库内+确认）
- 转写结果导出 txt/srt：端点/whisper 给 segments 时用真实时间轴，无则估时并标注

- 参考音频档案管理（v1.2）：导入 WAV 自动体检（时长/采样率/声道/位深/RMS/峰值/静音比+克隆就绪提示，判据参考 GPT-SoVITS 零样本 3–10 秒、VoiceStudio 5–15 秒公开说明）；角色库（角色名+参考音频+逐字文本标注 prompt_text+语言/标签/备注，JSON 持久化，可复制入库、搜索、改标注、校验文件丢失/哈希变化）；导出 GPT-SoVITS 风格训练集 `.list` 清单（路径|说话人|语言|逐字文本，只导出不训练）
- 克隆任务队列与外部引擎端点（v1.2）：克隆任务增删/移位/持久化，逐条执行、失败不中断整队并记录原因；端点风格 `gpt-sovits`（对齐 api_v2 公开字段 text/text_lang/ref_audio_path/prompt_text/prompt_lang/speed_factor，支持辅助参考音频）与 `generic`；`clone-plan` 只看请求体不发送
- 情感/语速参数预设（v1.2）：平静/开心/悲伤/激昂/温柔/严肃/旁白慢读/耳语感，与用户语速/音调相乘 clamp，GUI 情感下拉全链路生效

## 运行
```bash
python puppy_voice.py            # 图形界面
python puppy_voice.py --version
python puppy_voice.py segments --file long.txt            # 分段计划
python puppy_voice.py synth-segments --file long.txt --out-dir out --speed 1.2 --pitch 0.9
python puppy_voice.py batch-import lines.csv -o queue.json
python puppy_voice.py srt "第一句。第二句。" --audio out/merged.wav -o out.srt
python puppy_voice.py library out --query 00 --sort duration --export list.csv
python puppy_voice.py transcribe a.wav --format srt -o a.srt
python puppy_voice.py --help     # 命令行
python puppy_voice.py ref-analyze ref.wav                 # 参考音频体检
python puppy_voice.py ref-add 旁白君 ref.wav --prompt-text "参考音频里说的原话" --copy-to refs
python puppy_voice.py ref-list --verify                   # 角色库+文件校验
python puppy_voice.py clone-plan "台词。" --character 旁白君 --emotion happy
python puppy_voice.py clone-add "台词。" --character 旁白君 && python puppy_voice.py clone-run --endpoint http://127.0.0.1:9880
python -m unittest discover -s tests -v
```

纯标准库 + tkinter，无广告、无会员、无捆绑弹窗。打包：`pip install pyinstaller && python build.py`。

## 诚实说明
- 本软件不内置语音模型。检测到 piper（需自备 .onnx 模型，设环境变量 PUPPY_PIPER_MODEL）、espeak-ng/espeak、macOS say 时真调用合成；或设 PUPPY_TTS_ENDPOINT 指向本地 TTS 服务（POST JSON {text,voice,speed,pitch}，返回音频字节或 {audio_base64}）。
- 转写：设 PUPPY_ASR_ENDPOINT（POST 音频字节，返回 {text,segments?}）或装 whisper 命令；都没有会明确报错，不假装转写。
- SRT：分段合成/转写 segments 时为真实时长排轴；`--audio/--duration` 为真实总长按估时比例缩放（句内仍是估算）；两者都没有时纯按字数估时，清单/提示标注 estimated。
- **无内置克隆模型**：克隆合成必须由用户自备并启动外部引擎（如 GPT-SoVITS api_v2 服务，默认 http://127.0.0.1:9880），用 `clone-run --endpoint` 或环境变量 PUPPY_CLONE_ENDPOINT 配置；无端点/连不上时明确报错并把失败记入队列，绝不假装克隆。情感预设在本地引擎上只能体现语速/音调，情感韵律取决于外部引擎。只克隆你有权使用的声音。
- edge-tts 是微软在线服务，检测到命令也不默认使用；显式设 PUPPY_ENABLE_EDGE_TTS=1 才启用（文本会发往云端），可用 PUPPY_EDGE_VOICE 指定声音。
