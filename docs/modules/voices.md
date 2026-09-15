# 音色资产 (voices)

音色资产库——可复用的**声音克隆参考**（D2）。与术语表并列的「资产累积」设施：
一次录入参考录音，之后所有项目的配音输出自动套用，而不是每次临时从源视频切片。

> 源码: `src/restudio/voices/store.py` · 存储: **SQLite**（`projects/db.py` 建表）·
> 契约: `contracts/voice_asset.py`

## 是什么

一条音色资产 = **参考音频路径**（`ref_audio_path`，磁盘上的 wav）+ 可选的
**参考音频文本**（`ref_text`，zero-shot 克隆用）。附加 `name` / `description` /
`language` 便于管理。

```python
class VoiceAsset(BaseModel):
    id: str
    name: str
    description: str = ""
    language: str = ""          # 参考音频语言标签，如 'zh'
    ref_audio_path: str         # 参考 wav 路径
    ref_text: str = ""          # 参考音频的转写（提升克隆质量）
    created_at: str = ""
    updated_at: str = ""
```

## VoiceAssetStore

与 `GlossaryStore` 完全同形的 SQLite CRUD 注册表：

```python
class VoiceAssetStore:
    def __init__(self, conn: sqlite3.Connection | None = None): ...  # 缺省连 settings.db_path

    def create(self, voice: VoiceAsset) -> None
    def list_all(self) -> list[dict]      # 按 updated_at 倒序
    def get(self, voice_id) -> VoiceAsset | None
    def update(self, voice: VoiceAsset) -> None
    def delete(self, voice_id) -> None
```

## 数据库结构（实际 schema，见 projects/db.py）

```sql
CREATE TABLE voices (
    id             TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    description    TEXT DEFAULT '',
    language       TEXT DEFAULT '',
    ref_audio_path TEXT NOT NULL,
    ref_text       TEXT DEFAULT '',      -- 参考音频的转写
    created_at     TEXT DEFAULT (datetime('now')),
    updated_at     TEXT DEFAULT (datetime('now'))
);
```

## 在流水线中的消费

音色资产由 T2X 输出**自动应用**——这正是它成为工作流资产（而非文件选择框）的原因：

```python
# orchestrator._run_t2x()
voice_id = params.get("voice_id")          # T2X output 的 params 里声明
if voice_id and self.voices is not None:
    voice = self.voices.get(voice_id)
    if voice:
        params["_voice_ref_audio"] = voice.ref_audio_path   # 注入 provider 参数
        params["_voice_ref_text"] = voice.ref_text
    # 找不到 → 发 WARNING progress 事件，回退 provider 默认
```

`dubbed_video` 输出优先使用注入的参考音频：**保存的音色资产 > 从源视频按段切片克隆**
（`params["_voice_ref_audio"]` 存在即用，否则 `voice_clone` 时现场切 3–10s 参考段）。

`voice_id` 是 `dubbed_video` provider `param_schema()` 声明的参数（留空 = 用源音频克隆），
所以 UI 的 provider 表单能直接选库里的音色。

## REST API

`/api/voices` 的 CRUD（创建要求 `id`、id 重复 → 409、`ref_audio_path` 必须存在 →
否则 400）。端点明细见 [api.md](api.md)。

## 设计原则

1. **自动应用**：T2X 声明 `voice_id` 即生效，无需每次手动指定参考文件。
2. **可管理**：完整 CRUD + 路径/唯一性校验；前端 Voices 页维护（见 [frontend.md](frontend.md)）。
3. **与术语表同构**：同一 SQLite 库、同一 store 模式——资产随使用累积，形成工作流依赖。

## 文件

| 文件 | 内容 |
|------|------|
| `voices/store.py` | VoiceAssetStore（SQLite CRUD） |
| `contracts/voice_asset.py` | VoiceAsset 模型 |
| `api/voices.py` | REST 路由 |
