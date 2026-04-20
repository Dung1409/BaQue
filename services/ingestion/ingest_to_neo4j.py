from __future__ import annotations

import csv
import os
from collections import defaultdict
from pathlib import Path
from typing import List, Dict

from neo4j import GraphDatabase

CSV_FILE = Path("data/raw/data_user500.csv")
PRODUCT_FILE = Path("data/raw/products_seed.csv")


def read_rows(path: Path) -> List[Dict[str, str]]:
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_products(path: Path) -> List[Dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def create_constraints(session) -> None:
    session.run(
        "CREATE CONSTRAINT user_id_unique IF NOT EXISTS FOR (u:User) REQUIRE u.user_id IS UNIQUE"
    )
    session.run(
        "CREATE CONSTRAINT product_id_unique IF NOT EXISTS FOR (p:Product) REQUIRE p.product_id IS UNIQUE"
    )
    session.run(
        "CREATE CONSTRAINT action_name_unique IF NOT EXISTS FOR (a:ActionType) REQUIRE a.name IS UNIQUE"
    )
    session.run(
        "CREATE CONSTRAINT category_name_unique IF NOT EXISTS FOR (c:Category) REQUIRE c.name IS UNIQUE"
    )


def ingest_products(session, products: List[Dict[str, str]]) -> None:
    if not products:
        return

    session.run(
        """
        UNWIND $products AS p
        MERGE (prod:Product {product_id: p.product_id})
        SET prod.name = p.name,
            prod.price = toFloat(p.price),
            prod.description = p.description,
            prod.category = p.category
        MERGE (cat:Category {name: p.category})
        MERGE (prod)-[:BELONGS_TO]->(cat)
        """,
        products=products,
    )


def ingest_batch(session, rows: List[Dict[str, str]]) -> None:
    session.run(
        """
        UNWIND $rows AS row
        MERGE (u:User {user_id: row.user_id})
        MERGE (p:Product {product_id: row.product_id})
        MERGE (a:ActionType {name: row.action})
        MERGE (u)-[:PERFORMED]->(a)
        MERGE (u)-[r:INTERACTED_WITH {timestamp: row.timestamp, action: row.action}]->(p)
        """,
        rows=rows,
    )


def build_action_transitions(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    per_user: dict[str, List[Dict[str, str]]] = defaultdict(list)
    for row in rows:
        per_user[row["user_id"]].append(row)

    transitions: List[Dict[str, str]] = []
    for events in per_user.values():
        events.sort(key=lambda e: e["timestamp"])
        for idx in range(len(events) - 1):
            src = events[idx]["action"]
            dst = events[idx + 1]["action"]
            transitions.append({"src": src, "dst": dst})
    return transitions


def ingest_transitions(session, transitions: List[Dict[str, str]]) -> None:
    if not transitions:
        return

    session.run(
        """
        UNWIND $transitions AS tr
        MERGE (a1:ActionType {name: tr.src})
        MERGE (a2:ActionType {name: tr.dst})
        MERGE (a1)-[r:NEXT_ACTION]->(a2)
        ON CREATE SET r.count = 1
        ON MATCH SET r.count = coalesce(r.count, 0) + 1
        """,
        transitions=transitions,
    )


def print_graph_stats(session) -> None:
    stats = {}
    stats["users"] = session.run("MATCH (u:User) RETURN count(u) AS c").single()["c"]
    stats["products"] = session.run("MATCH (p:Product) RETURN count(p) AS c").single()["c"]
    stats["categories"] = session.run("MATCH (c:Category) RETURN count(c) AS c").single()["c"]
    stats["actions"] = session.run("MATCH (a:ActionType) RETURN count(a) AS c").single()["c"]
    stats["interactions"] = (
        session.run("MATCH ()-[r:INTERACTED_WITH]->() RETURN count(r) AS c").single()["c"]
    )
    stats["action_transitions"] = (
        session.run("MATCH ()-[r:NEXT_ACTION]->() RETURN count(r) AS c").single()["c"]
    )
    print("Graph stats:", stats)


def main() -> None:
    if not CSV_FILE.exists():
        raise FileNotFoundError(f"Missing input file: {CSV_FILE}")

    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "neo4jpassword")

    rows = read_rows(CSV_FILE)
    products = read_products(PRODUCT_FILE)
    transitions = build_action_transitions(rows)

    print(f"Loaded rows: {len(rows)}")
    print(f"Loaded products: {len(products)}")
    print(f"Built transitions: {len(transitions)}")

    driver = GraphDatabase.driver(uri, auth=(user, password))

    with driver.session() as session:
        create_constraints(session)
        ingest_products(session, products)

        batch_size = 1000
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            ingest_batch(session, batch)
            print(f"Ingested rows: {i + len(batch)} / {len(rows)}")

        transition_batch_size = 1000
        for i in range(0, len(transitions), transition_batch_size):
            tr_batch = transitions[i : i + transition_batch_size]
            ingest_transitions(session, tr_batch)
            print(f"Ingested transitions: {i + len(tr_batch)} / {len(transitions)}")

        print_graph_stats(session)

    driver.close()
    print("Neo4j ingestion completed.")


if __name__ == "__main__":
    main()
