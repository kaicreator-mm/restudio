# 快速上手

## 安装

```bash
# 1. 安装核心 + 开发工具（重依赖可选）
pip install -e ".[dev]"

# 2. 可选：添加重依赖
pip install -e ".[asr]"     # faster-whisper (X2T)
pip install -e ".[sep]"     # demucs (vocal/BGM 分离)
pip install -e ".[diar]"    # pyannote (说话人分割)
pip install -e ".[align]"   # pyrubberband (时间拉伸)
# TTS (CosyVoice2 / F5-TTS) 通常需要从源码安装

# 3. 系统依赖：ffmpeg（必须在 PATH 中）
```

## 运行测试

```bash
# 端到端测试（使用 mock providers，无需重依赖）
pytest

# 特定测试
pytest tests/test_orchestrator.py -v
```

## 启动服务

```bash
# 1. 复制环境配置
cp .env.example .env
# 编辑 .env 添加你的 LLM API key

# 2. 启动后端
uvicorn restudio.main:app --reload --port 8000

# 3. 验证
curl http://localhost:8000/health
curl http://localhost:8000/api/providers
```

> ⚠️ **注意：`data_dir` 相对当前工作目录解析。**
> `settings.data_dir`（默认 `data/`）是相对**启动 uvicorn 时所在目录**解析的。
> 从不同目录启动会各自创建独立的数据目录（例如仓库根 `data/` 与 `restudio/data/`），
> 导致项目与术语库分裂。请始终从同一目录启动，或在 `.env` / 环境变量中设置
> `RESTUDIO_DATA_DIR` 为**绝对路径**（如 `RESTUDIO_DATA_DIR=D:/restudio-data`）。
> 详见 [key-points.md](key-points.md) 的 "data_dir 相对路径陷阱"。

## WebSocket 流水线运行

```javascript
// 连接
const ws = new WebSocket('ws://localhost:8000/ws/run');

// 发送 PipelineConfig
ws.send(JSON.stringify({
  project_id: 'proj_001',
  input: { type: 'video', path: '/path/to/video.mp4' },
  x2t: { provider: 'mock', params: {} },
  t2t: [{ id: 'translate', provider: 'mock', prompt: '翻译' }],
  t2x: [{ format: 'blog_markdown', provider: 'blog' }]
}));

// 接收进度事件
ws.onmessage = (e) => console.log(JSON.parse(e.data));
```

## 添加新 Provider

1. 在对应 `providers/` 目录创建 `your_provider.py`
2. 实现对应 Protocol 接口
3. 在 `registry.py` 注册
4. 添加对应测试

详见 [modules/providers.md](modules/providers.md)
