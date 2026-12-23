# 更新日志

## v1.2.0
- 参考音频档案管理：analyze_wav 体检（时长/采样率/声道/位深/RMS/峰值/静音比/克隆就绪提示）、角色库 ReferenceLibrary（导入复制入库、逐字标注必填、搜索/改标注/删除、文件丢失与哈希变化校验、JSON 持久化）、导出 GPT-SoVITS 风格 .list 清单
- 克隆任务队列 CloneQueue（增删/移位/持久化/逐条执行失败不中断）+ 外部引擎端点配置（gpt-sovits api_v2 字段 / generic 两种风格、clone-plan 预览请求体）；诚实标注无内置克隆模型，无端点明确报错
- 情感预设 8 种（平静/开心/悲伤/激昂/温柔/严肃/旁白慢读/耳语感）与语速/音调相乘 clamp，CLI/GUI 全链路
- GUI 新增参考音频角色库/克隆分组与情感下拉；CLI 新增 ref-analyze/ref-add/ref-list/ref-annotate/ref-remove/ref-export-list/emotion-presets/clone-plan/clone-add/clone-list/clone-run
- 测试 24→34（含本地假外部引擎 HTTP 真请求验证）

## v1.1.0
- 长文本智能分段配音：plan_segments 分段计划、分段入队、逐段合成 + manifest.json/csv 拼接清单 + merged.wav 真拼接（段间静音）+ segments.srt
- 语速/音调参数全链路（队列/CLI/GUI/端点/piper length_scale/espeak/edge-tts），不支持的引擎诚实标注 unsupported；edge-tts 在线服务显式启用才用
- SRT 时长对齐改进：真实分段时长排轴、真实总时长比例缩放、估时标注 estimated
- 批量文本导入 txt 多行/段落与 CSV（text,voice,speed,pitch），坏行报告
- 音频库搜索/格式/时长筛选、排序与 CSV/JSON 清单导出
- 转写结果导出 txt/srt（segments 真实时间轴优先）；whisper 改 all 格式拿时间轴
- 修复：新增 --version/-V；全部文件打开改 with 关闭（ResourceWarning）
- GUI 分组（声音与参数/文本/队列）+ 语速音调控件与新功能按钮，深浅一致
- 测试 12→24

## v1.0.0
- 首版：文本配音队列、声音预设、本地 TTS/转写对接、SRT 字幕与音频管理
- 中文界面、命令行、单元测试、PyInstaller 打包与 GitHub Actions 三平台工作流。
