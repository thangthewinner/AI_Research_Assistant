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
    "outperforms",
    "applies_method",
    "evaluates_with",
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

    # ------------------------------------------------------------------
    # Structured query methods (inspired by AutoResearchClaw)
    # ------------------------------------------------------------------

    def find_research_gaps(self, limit: int = 10) -> list[dict]:
        """Find papers/methods that are cited but don't extend anything.

        These are foundational works with no follow-up — potential gaps
        where new research could build on them.
        """
        db = get_db()
        query = """
            SELECT e1.name, e1.entity_type, e1.metadata,
                   COUNT(DISTINCT r_out.source_uuid) as outgoing_count
            FROM kg_entities e1
            LEFT JOIN kg_relations r_in ON r_in.target_uuid = e1.uuid AND r_in.project_uuid = ?
            LEFT JOIN kg_relations r_out ON r_out.source_uuid = e1.uuid AND r_out.project_uuid = ?
            WHERE e1.project_uuid = ?
              AND e1.entity_type IN ('paper', 'method')
            GROUP BY e1.uuid
            HAVING outgoing_count = 0 AND COUNT(r_in.uuid) > 0
            ORDER BY COUNT(r_in.uuid) DESC
            LIMIT ?
        """
        params = [self.project_uuid, self.project_uuid, self.project_uuid, limit]
        results = [dict(row) for row in db.execute(query, params).fetchall()]
        return [self._parse_metadata(r) for r in results]

    def find_trending_methods(self, limit: int = 10) -> list[dict]:
        """Find methods with the most incoming relations (most referenced)."""
        db = get_db()
        query = """
            SELECT e.name, e.entity_type, e.metadata,
                   COUNT(r.uuid) as reference_count
            FROM kg_entities e
            JOIN kg_relations r ON r.target_uuid = e.uuid AND r.project_uuid = ?
            WHERE e.project_uuid = ? AND e.entity_type = 'method'
            GROUP BY e.uuid
            ORDER BY reference_count DESC
            LIMIT ?
        """
        params = [self.project_uuid, self.project_uuid, limit]
        results = [dict(row) for row in db.execute(query, params).fetchall()]
        return [self._parse_metadata(r) for r in results]

    def suggest_topics(self, limit: int = 5) -> list[dict]:
        """Suggest underexplored research areas.

        Looks for datasets or methods that have few relations — areas
        where more research could add value.
        """
        db = get_db()
        query = """
            SELECT e.name, e.entity_type, e.metadata,
                   COUNT(r.uuid) as relation_count
            FROM kg_entities e
            LEFT JOIN kg_relations r ON (r.source_uuid = e.uuid OR r.target_uuid = e.uuid)
                AND r.project_uuid = ?
            WHERE e.project_uuid = ?
              AND e.entity_type IN ('dataset', 'method')
            GROUP BY e.uuid
            HAVING relation_count <= 2
            ORDER BY relation_count ASC, e.name
            LIMIT ?
        """
        params = [self.project_uuid, self.project_uuid, limit]
        results = [dict(row) for row in db.execute(query, params).fetchall()]
        return [self._parse_metadata(r) for r in results]

    def get_entity_connections(self, entity_name: str) -> dict:
        """Get all incoming and outgoing connections for an entity."""
        db = get_db()
        query = """
            SELECT 'outgoing' as direction, e2.name as connected_name,
                   e2.entity_type as connected_type, r.relation_type, r.confidence
            FROM kg_relations r
            JOIN kg_entities e1 ON r.source_uuid = e1.uuid
            JOIN kg_entities e2 ON r.target_uuid = e2.uuid
            WHERE e1.name = ? AND e1.project_uuid = ? AND r.project_uuid = ?
            UNION ALL
            SELECT 'incoming' as direction, e2.name as connected_name,
                   e2.entity_type as connected_type, r.relation_type, r.confidence
            FROM kg_relations r
            JOIN kg_entities e1 ON r.target_uuid = e1.uuid
            JOIN kg_entities e2 ON r.source_uuid = e2.uuid
            WHERE e1.name = ? AND e1.project_uuid = ? AND r.project_uuid = ?
        """
        params = [entity_name, self.project_uuid, self.project_uuid,
                  entity_name, self.project_uuid, self.project_uuid]
        results = [dict(row) for row in db.execute(query, params).fetchall()]
        return {
            "entity": entity_name,
            "connections": results,
            "total": len(results),
        }

    def get_graph_summary(self) -> dict:
        """Return a summary of the knowledge graph for this project."""
        db = get_db()
        entity_counts = {}
        for et in ENTITY_TYPES:
            row = db.execute(
                "SELECT COUNT(*) as cnt FROM kg_entities WHERE project_uuid = ? AND entity_type = ?",
                (self.project_uuid, et),
            ).fetchone()
            entity_counts[et] = dict(row)["cnt"]

        relation_counts = {}
        for rt in RELATION_TYPES:
            row = db.execute(
                "SELECT COUNT(*) as cnt FROM kg_relations WHERE project_uuid = ? AND relation_type = ?",
                (self.project_uuid, rt),
            ).fetchone()
            relation_counts[rt] = dict(row)["cnt"]

        return {
            "project_uuid": self.project_uuid,
            "entities": entity_counts,
            "relations": relation_counts,
            "total_entities": sum(entity_counts.values()),
            "total_relations": sum(relation_counts.values()),
        }
