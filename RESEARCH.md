# 调研（只学思路，不抄代码）
| 搜了谁 | 抽什么优点 | 落地 | 没做及理由 |
|---|---|---|---|
| VoiceStudio（GitHub debpalash/VoiceStudio，AGPL） | 本地优先、多引擎注册表统一接口、配音/转写一体、OpenAI 兼容端点 | 引擎检测+统一 synthesize 接口、本地端点对接、队列 | 不内置16引擎/克隆：模型体积与许可证（AGPL）不合规自研范围 |
| Whisper（openai/whisper，MIT） | 本地转写、SRT/VTT 导出、词级时间戳思路 | 转写端点/whisper 命令对接、SRT 生成编辑 | 不内置模型权重（百MB级）；无模型诚实提示 |
| Piper（OHF-Voice/piper1-gpl，GPL-3.0） | 轻量 CPU 神经 TTS、每声音一个 ONNX、espeak-ng 音素化、HTTP 服务 | 检测 piper 命令+模型路径真调用；声音预设含语速/音调参数 | 不打包 GPL 引擎与声音模型，避免许可证传染；用户自装 |
| Kokoro（hexgrad/kokoro，Apache-2.0） | 82M 小模型、54 预设声音、含中文、多语言预设分级 | 预设声音表（中文女/男、英文、旁白、新闻等）+语速 | 不内置 300MB 权重；可经本地端点接 Kokoro-FastAPI |
| ElevenLabs（商业对照） | 文本队列、多段落编辑、声音库 | 配音队列增删移位持久化、音频文件库 | 克隆/会员/云计费：违背无会员与隐私 |

## v1.1.0 轮换调研（2026-12-22，只学思路自写）
| 搜了谁 | 抽什么优点 | 落地 | 没做及理由 |
|---|---|---|---|
| edge-tts（rany2/edge-tts，PyPI/GitHub） | --rate/--pitch/--volume 百分比与 Hz 参数、句/词边界字幕、--write-subtitles | 语速/音调统一参数（clamp 后按引擎换算）；检测 edge-tts 命令但在线服务默认关，PUPPY_ENABLE_EDGE_TTS=1 才启用并标注在线 | 不默认走云端：违背本地优先与隐私；不抄其协议实现 |
| Piper（OHF-Voice/piper1-gpl） | --length_scale 控语速（>1 变慢）、--sentence_silence 句间静音、无音调参数 | piper 语速→--length_scale=1/语速；音调不支持在返回 unsupported 诚实标注；分段拼接段间静音 gap | 不打包 GPL 引擎/模型；noise_scale 等音色随机参数未暴露（避免假装可控） |
| Whisper 系（openai-whisper / whisper.cpp / faster-whisper） | segments 带真实起止、SRT/VTT/txt 多格式导出、词级时间戳 | transcribe_result 返回 segments；whisper 命令改 --output_format all 拿 txt+srt 真实时间轴；export_transcript 导出 txt/srt（无 segments 估时并标注） | 不内置模型；词级时间戳/说话人分离未做（需模型能力，本机无引擎无法验证） |
| 批量配音实践（阿里云开发者社区文稿批量配音、掘金批量选型：讯飞/ElevenLabs 等） | 文稿按段落+句末标点切 30–80 字片段表、逐段合成、manifest.csv 记片段号/字数/时长、CSV 批量导入、段间统一静音 | plan_segments 智能分段计划、synthesize_segments 逐段合成+编号文件+manifest.json/csv+merged.wav 真拼接+segments.srt；batch-import txt 多行/段落与 CSV(text,voice,speed,pitch) 坏行报告 | 响度归一化 LUFS、内容哈希缓存未做（需 ffmpeg/后续轮次）；克隆/会员不做 |
| Kokoro（hexgrad/kokoro，Apache-2.0 及 kokoro-tts CLI） | speed 倍率 0.5–2.0、长文本自动按句切分、预设声音分级 | 语速 clamp 0.5–2.0、音调 0.5–1.8；端点 payload 同时传 speed+pitch | 不内置 300MB 权重；声音混合 blend 未做 |
| Coqui XTTS（coqui-ai/TTS） | split_sentences 长文本逐句合成再拼接、可关分段保连贯 | 分段合成+拼接清单同思路自写；--no-concat 可只留逐段文件 | 声音克隆不做（许可证 CPML 非商用+合规）；不引入 PyTorch 重依赖 |

## v1.2.0 轮换调研（2026-12-23，browser.search 真实搜索，只学思路自写）
| 搜了谁 | 抽什么优点 | 落地 | 没做及理由 |
|---|---|---|---|
| GPT-SoVITS（RVC-Boss/GPT-SoVITS，MIT） | 5 秒零样本/1 分钟微调；参考音频须 3–10 秒+逐字 prompt_text 对齐韵律；api_v2 HTTP 字段 ref_audio_path/prompt_text/prompt_lang/speed_factor/aux_ref_audio_paths；数据集 .list 格式 路径\|说话人\|语言\|文本 | 参考音频体检判据（3–10/15 秒、采样率、静音/削波）；角色库强制逐字标注；clone 端点 gpt-sovits 风格按公开字段组装请求；导出 .list 清单 | 不内置克隆模型/不训练：模型权重与 GPU 依赖超出纯标准库范围，诚实标注需用户自备引擎；不抄其代码 |
| VoiceStudio（debpalash/VoiceStudio，AGPL-3.0） | 本地优先无账号；3 秒可用、5–15 秒参考更佳；Voice Profiles 保存克隆复用；批量队列逐任务进度；OpenAI 兼容本地 API | 角色库=可复用声音档案（搜索/标签/校验）；克隆队列逐条状态与失败记录；generic 端点风格 | 不内置 16 引擎/视频配音/说话人分离：体积与 AGPL 许可证；不抄代码 |
| 情感 TTS 实践（GPT-SoVITS 情感参考、VoiceStudio Voice Design 的 age/pitch/style 描述） | 情感靠参考音频/风格描述+语速音调共同决定 | 8 种情感预设（语速/音调倍率+prompt_hint 给外部引擎），本地诚实标注只能体现语速音调 | 不做情感向量模型：无内置模型无法验证效果，不假装 |
