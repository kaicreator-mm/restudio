# 开发关键点

## 添加新 Provider

### 1. X2T Provider

```python
# 位置: providers/x2t/your_provider.py
class YourX2TProvider:
    provider_id = "your_x2t"
    
    def transcribe(self, input_path, source_kind, params, on_progress, workdir: str | None = None):
        # 媒体 → Transcript
        return Transcript(source_kind=source_kind, segments=[...])
```

**注册**: `providers/registry.py` → `_X2T["your_x2t"] = YourX2TProvider`
（注册表字典实际命名为 `_X2T` / `_T2T` / `_T2X`，通过 `get_x2t` / `get_t2t` / `get_t2x`
取用，`list_providers()` 供 UI 下拉列表）

### 2. T2T Provider

```python
# 位置: providers/t2t/your_provider.py
class YourT2TProvider:
    provider_id = "your_t2t"
    
    def process(self, transcript, prompt, params, glossary_terms, on_progress):
        # 文本 → 文本
        return Transcript(...)
```

**注册**: `_T2T["your_t2t"] = YourT2TProvider`

### 3. T2X Provider

```python
# 位置: providers/t2x/your_output.py
class YourOutputProvider:
    provider_id = "your_output"
    output_format = "your_format"
    
    def generate(self, transcript, source_media, prompt, params, workdir, on_progress):
        # 文本 → 媒体，返回产物路径
        return "/path/to/output"
```

**注册**: `_T2X["your_output"] = YourOutputProvider`

## 添加新 T2X 输出格式

1. 创建 Provider 实现
2. 在 `registry.py` 注册
3. 前端 UI 添加格式选项
4. 添加测试 `tests/test_your_format.py`

## 修改现有 Provider

1. 查看 `providers/*/mock.py` 作为参考
2. 确保 `param_schema()` 返回正确的参数定义
3. 运行测试验证: `pytest tests/`
4. 更新对应文档 `docs/modules/providers.md`

## 添加新 T2T 节点类型

1. 在 `T2TNodeConfig` 添加新字段（如需要）
2. 在 `Orchestrator._run_t2t()` 处理新逻辑
3. 创建/修改对应 Provider
4. 添加测试

## Fork/Merge 使用

### Fork

```python
# PipelineConfig 中
t2t: [
    {"id": "prepare", "provider": "llm", "prompt": "清洗文本"},
    {"id": "lang_split", "provider": "control", "fork_to": ["zh", "en", "my"]},
]
```

### Merge

```python
t2t: [
    # ... fork 后的并行处理
    {"id": "merge", "provider": "control", "merge_from": ["zh", "en", "my"]},
]
```

## 重依赖处理

```python
def some_method():
    try:
        import heavy_lib
    except ImportError:
        raise RuntimeError(
            "heavy-lib not installed. Run: pip install -e '.[extra]'"
        )
```

## data_dir 相对路径陷阱

`settings.data_dir`（环境变量 `RESTUDIO_DATA_DIR`，默认 `data/`，见
`restudio/src/restudio/config.py`）是**相对当前工作目录（CWD）解析**的，且模块导入时
就会创建该目录。从不同目录启动 uvicorn 会各自创建独立的数据目录（例如仓库根的
`data/` 与 `restudio/data/`），项目与术语库因此"分裂"，看起来像数据丢失。

约定：

- 始终从**同一目录**启动服务；或者
- 把 `RESTUDIO_DATA_DIR` 设为**绝对路径**（如 `RESTUDIO_DATA_DIR=D:/restudio-data`）。
- 不要随意合并/移动已存在的数据目录：项目 JSON（`projects/`）与 SQLite 库
  （`restudio.db`）同属一个 `data_dir`，搬动可能造成引用不一致。

## 测试

```bash
# 全部测试
pytest

# 单个测试
pytest tests/test_orchestrator.py -v

# 带覆盖率
pytest --cov=restudio tests/
```

## 调试

```python
# 查看事件流
await orchestrator.run(config, emit=lambda e: print(e.json()))
```

## 常见问题

### Q: 时间戳不存在？
A: 检查 `Transcript.source_kind.is_time_based`，只有 video/audio 有时间戳。

### Q: Provider 未注册？
A: 检查 `providers/registry.py` 中的字典是否包含你的 provider。

### Q: 阶段输出丢失？
A: 检查 `ProjectStore` 是否正确保存，以及 `_auto_resume_point()` 逻辑。
