# Glossary (glossary)

术语库——翻译**质量基础设施**（F4），不是可选打磨。确保术语前后一致。

> 源码: `src/restudio/glossary/store.py` · 存储: **SQLite**（`projects/db.py` 建表）

## 两种模式（都是 MVP）

- **主动管理**：建/查/增/改/删术语；第一个视频前预置，从一开始就译对。
- **被动累积**：校对点改译名 → 调 `upsert_term()` 当场入库 → 下次自动套用。

翻译 T2T 节点读 `get_terms()` 注入 prompt **强制套用**（见 F2.4）。

**V1+ 才做（这里没有）**：分组/继承、语义匹配、团队共享、批量导入**导出**（导出受控，
避免护城河退化为可搬走的 CSV）、版本史。

## GlossaryStore

```python
class GlossaryStore:
    def __init__(self, conn: sqlite3.Connection | None = None): ...

    # 元数据
    def create(self, template: GlossaryTemplate) -> None
    def list_all(self) -> list[dict]
    def get(self, glossary_id: str) -> GlossaryTemplate | None
    def update_meta(self, template: GlossaryTemplate) -> None
    def delete(self, glossary_id: str) -> None        # 连带删其术语

    # 术语
    def get_terms(self, glossary_id: str) -> dict[str, str]   # {source: target}，注入用
    def list_terms(self, glossary_id: str) -> list[dict]      # 含 updated_at，列表用
    def upsert_term(self, glossary_id: str, source: str, target: str) -> None  # 手动+校对回写
    def delete_term(self, glossary_id: str, source: str) -> None
```

## 数据库结构（实际 schema，见 projects/db.py）

```sql
CREATE TABLE glossaries (
    id TEXT PRIMARY KEY, name TEXT NOT NULL,
    description TEXT DEFAULT '', source_lang TEXT DEFAULT '', target_lang TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now')), updated_at TEXT DEFAULT (datetime('now'))
);

CREATE TABLE glossary_terms (
    glossary_id TEXT NOT NULL, source TEXT NOT NULL, target TEXT NOT NULL,
    updated_at TEXT DEFAULT (datetime('now')),
    PRIMARY KEY (glossary_id, source)      -- upsert 即 INSERT OR REPLACE
);
```

匹配方式：**精确匹配**（MVP）。

## 在流水线中的使用

```python
# orchestrator._run_t2t()
glossary_terms = self.glossaries.get_terms(config.glossary_id) if config.glossary_id else None
# → 传给每个 T2T 节点的 provider.process(..., glossary_terms, ...)

# providers/t2t/llm.py → 渲染进 system prompt:
#   "MANDATORY glossary — always use exactly these target terms ...: k -> v; ..."
```

校对回写走 REST：`PUT /api/projects/{id}/stage/{stage}/segment/{seg_id}` 带
`glossary_source`/`glossary_target` → `upsert_term()`（被动累积，见 api.md）。

## 设计原则

1. **自动应用**：每次运行自动注入，无需手动操作。
2. **可编辑**：支持 CRUD + 开工前预置。
3. **导出受控**：V1+ 才开放，且受控——护城河是工作流依赖，不是数据扣押。

## 文件

| 文件 | 内容 |
|------|------|
| `glossary/store.py` | GlossaryStore（SQLite） |
| `api/glossary.py` | REST 路由 |
| `contracts/glossary_template.py` | GlossaryTemplate 模型 |
