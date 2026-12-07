from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Iterable

from .config import AgentAppConfig, ROOT
from .feishu_cli import LarkCli


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return " ".join(_text(item) for item in value).strip()
    if isinstance(value, dict):
        return str(value.get("text") or value.get("name") or value.get("value") or "").strip()
    return str(value).strip()


def _compact(value: str, limit: int = 100_000) -> str:
    return re.sub(r"\s+", " ", value).strip()[:limit]


class KnowledgeIndex:
    """Rebuildable SQLite full-text cache. Feishu remains the source of truth."""

    SPECS = (
        ("source", "sources", "Source ID", ("标题", "摘要", "原始链接", "作者", "字幕文档", "分析文档")),
        ("note", "notes", "Note ID", ("标题", "内容", "标签", "来源 URL")),
        ("question", "questions", "Question ID", ("问题", "原因", "研究结论", "来源 URL")),
        ("thought", "thoughts", "Thought ID", ("标题", "内容", "AI整理")),
        ("topic", "topics", "Topic ID", ("主题名称", "描述")),
        ("evidence", "evidence", "Evidence ID", ("标题", "内容摘要", "原始来源", "备注")),
        ("draft", "drafts", "Draft ID", ("标题", "大纲", "内容文档")),
    )

    def __init__(self, config: AgentAppConfig, *, db_path: Path | None = None, cli: LarkCli | None = None) -> None:
        self._config = config
        self._cli = cli or LarkCli()
        self.db_path = db_path or ROOT / "data" / "cache" / "knowledge_index.sqlite3"

    def rebuild(self) -> dict[str, Any]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        counts: dict[str, int] = {}
        connection = self._connect()
        try:
            self._reset(connection)
            for doc_type, table_name, id_field, fields in self.SPECS:
                table_id = getattr(self._config.tables, table_name)
                requested_fields = [id_field, *[field for field in fields if field != id_field]]
                rows = self._cli.list_records(base_token=self._config.base_token, table_id=table_id, fields=requested_fields, limit=2000, as_identity=self._config.bot.base_identity)
                count = 0
                for row in rows:
                    doc_id = _text(row.get(id_field))
                    if not doc_id:
                        continue
                    title = _text(row.get("标题") or row.get("主题名称") or row.get("问题")) or doc_id
                    content = "\n".join(f"{field}: {_text(row.get(field))}" for field in fields if _text(row.get(field)))
                    self._insert(connection, doc_type, doc_id, title, content, "feishu")
                    count += 1
                counts[doc_type] = count
            connection.commit()
        finally:
            connection.close()
        return {"ok": True, "db_path": str(self.db_path), "counts": counts, "indexed": sum(counts.values())}

    def search(self, query: str, *, limit: int = 10) -> list[dict[str, Any]]:
        terms = [item for item in re.split(r"\s+", query.strip()) if item]
        if not terms:
            return []
        if not self.db_path.exists():
            self.rebuild()
        connection = self._connect()
        try:
            self._ensure_schema(connection)
            if self._fts_available:
                rows = self._search_fts(connection, query, limit)
                if rows:
                    return rows
            return self._search_like(connection, terms, limit)
        finally:
            connection.close()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path, timeout=30)
        connection.row_factory = sqlite3.Row
        self._ensure_schema(connection)
        return connection

    def _ensure_schema(self, connection: sqlite3.Connection) -> None:
        if getattr(self, "_schema_ready", False):
            return
        self._fts_available = True
        try:
            connection.execute("CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(doc_type UNINDEXED, doc_id UNINDEXED, title, content, source UNINDEXED, tokenize='trigram')")
        except sqlite3.OperationalError:
            self._fts_available = False
            connection.execute("CREATE TABLE IF NOT EXISTS knowledge_docs (doc_type TEXT, doc_id TEXT, title TEXT, content TEXT, source TEXT)")
        connection.commit()
        self._schema_ready = True

    def _reset(self, connection: sqlite3.Connection) -> None:
        self._ensure_schema(connection)
        if self._fts_available:
            connection.execute("DELETE FROM knowledge_fts")
        else:
            connection.execute("DELETE FROM knowledge_docs")

    def _insert(self, connection: sqlite3.Connection, doc_type: str, doc_id: str, title: str, content: str, source: str) -> None:
        table = "knowledge_fts" if self._fts_available else "knowledge_docs"
        connection.execute(f"INSERT INTO {table}(doc_type, doc_id, title, content, source) VALUES (?, ?, ?, ?, ?)", (doc_type, doc_id, _compact(title, 2000), _compact(content), source))

    def _search_fts(self, connection: sqlite3.Connection, query: str, limit: int) -> list[dict[str, Any]]:
        if len(query.strip()) < 3:
            return []
        match = '"' + query.replace('"', " ").strip() + '"'
        try:
            rows = connection.execute(
                "SELECT doc_type, doc_id, title, content, bm25(knowledge_fts) AS score "
                "FROM knowledge_fts WHERE knowledge_fts MATCH ? ORDER BY score LIMIT ?",
                (match, max(1, min(limit, 100))),
            ).fetchall()
        except sqlite3.OperationalError:
            return []
        return [dict(row) for row in rows]

    def _search_like(self, connection: sqlite3.Connection, terms: Iterable[str], limit: int) -> list[dict[str, Any]]:
        table = "knowledge_fts" if self._fts_available else "knowledge_docs"
        clauses: list[str] = []
        values: list[str] = []
        for term in terms:
            clauses.append("(title LIKE ? OR content LIKE ?)")
            pattern = f"%{term}%"
            values.extend((pattern, pattern))
        sql = f"SELECT doc_type, doc_id, title, content, 0.0 AS score FROM {table}"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " LIMIT ?"
        values.append(str(max(1, min(limit, 100))))
        return [dict(row) for row in connection.execute(sql, values).fetchall()]





