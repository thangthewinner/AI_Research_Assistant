from __future__ import annotations
import uuid as uuid_lib
from app.core.database import get_db
import json

ENTITY_TYPES = ("paper", "method", "dataset", "metric")
RELATION_TYPES = (
    "cites",
    "extends",
    "compares_against",
    "uses_dataset",
    "evaluates_on",
    "implements",
)


class KnowledgeGraph:
    def __init__(self, project_uuid: str):
        self.project_uuid = project_uuid

    def add_entity(
        self,
        entity_type: str,
        name: str,
        metadata: dict | None = None,
    ) -> str:
        """Returns entity UUID."""
        if entity_type not in ENTITY_TYPES:
            raise ValueError(f"entity_type must be one of {ENTITY_TYPES}")
        db = get_db()
        uid = str(uuid_lib.uuid4())
        db.execute(
            "INSERT OR IGNORE INTO kg_entities (uuid, project_uuid, entity_type, name, metadata) VALUES (?,?,?,?,?)",
            (uid, self.project_uuid, entity_type, name, json.dumps(metadata or {})),
        )
        db.commit()
        return uid

    def add_relation(
        self,
        source_uuid: str,
        target_uuid: str,
        relation_type: str,
        confidence: float = 1.0,
    ) -> str:
        """Returns relation UUID."""
        if relation_type not in RELATION_TYPES:
            raise ValueError(f"relation_type must be one of {RELATION_TYPES}")
        db = get_db()
        uid = str(uuid_lib.uuid4())
        db.execute(
            "INSERT INTO kg_relations (uuid, project_uuid, source_uuid, target_uuid, relation_type, confidence) VALUES (?,?,?,?,?,?)",
            (
                uid,
                self.project_uuid,
                source_uuid,
                target_uuid,
                relation_type,
                confidence,
            ),
        )
        db.commit()
        return uid

    def query_relations(
        self,
        entity_name: str,
        relation_type: str | None = None,
    ) -> list[dict]:
        db = get_db()
        query = """
            SELECT e2.name, e2.entity_type, r.relation_type, r.confidence
            FROM kg_relations r
            JOIN kg_entities e1 ON r.source_uuid = e1.uuid
            JOIN kg_entities e2 ON r.target_uuid = e2.uuid
            WHERE e1.name = ? AND e1.project_uuid = ?
        """
        params: list = [entity_name, self.project_uuid]
        if relation_type:
            query += " AND r.relation_type = ?"
            params.append(relation_type)
        return [dict(row) for row in db.execute(query, params).fetchall()]

    def _parse_metadata(self, entity: dict) -> dict:
        """Parse JSON metadata back to dict, in-place."""
        if "metadata" in entity and isinstance(entity["metadata"], str):
            try:
                entity["metadata"] = json.loads(entity["metadata"])
            except json.JSONDecodeError:
                entity["metadata"] = {}
        return entity

    def get_entity(self, name: str, entity_type: str | None = None) -> dict | None:
        db = get_db()
        query = "SELECT * FROM kg_entities WHERE name = ? AND project_uuid = ?"
        params: list = [name, self.project_uuid]
        if entity_type:
            query += " AND entity_type = ?"
            params.append(entity_type)
        row = db.execute(query, params).fetchone()
        if row:
            return self._parse_metadata(dict(row))
        return None

    def get_all_entities(self, entity_type: str | None = None) -> list[dict]:
        db = get_db()
        query = "SELECT * FROM kg_entities WHERE project_uuid = ?"
        params: list = [self.project_uuid]
        if entity_type:
            query += " AND entity_type = ?"
            params.append(entity_type)
        entities = [dict(row) for row in db.execute(query, params).fetchall()]
        return [self._parse_metadata(entity) for entity in entities]
