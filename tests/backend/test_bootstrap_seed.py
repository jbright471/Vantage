from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from backend.app.config import BootstrapConfig, BootstrapNode
from backend.app.models import AppSetting, Base, Node, RoutingRuleNode
from backend.app.services.bootstrap import seed_nodes_from_config, seed_routing_from_config


def test_seed_nodes_from_config_inserts_without_duplicates() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    config = BootstrapConfig(
        nodes=[
            BootstrapNode(
                node_id="control-plane",
                display_name="Control Plane",
                base_url="http://127.0.0.1:8000",
                role="primary",
                enabled=True,
            )
        ]
    )

    with Session(engine) as session:
        seed_nodes_from_config(session, config)
        seed_nodes_from_config(session, config)
        nodes = session.scalars(select(Node)).all()

    assert len(nodes) == 1
    assert nodes[0].created_from == "bootstrap"
    assert {
        "nodes",
        "node_snapshots",
        "runs",
        "model_placements",
        "routing_rules",
        "routing_rule_nodes",
        "app_settings",
        "warning_records",
    }.issubset(Base.metadata.tables.keys())


def test_seed_nodes_from_config_updates_existing_bootstrap_node_fields() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        session.add(
            Node(
                node_id="remote-worker",
                display_name="Remote Worker",
                base_url="http://192.0.2.20:9100",
                role="remote",
                enabled=True,
                created_from="bootstrap",
            )
        )
        session.commit()

        config = BootstrapConfig(
            nodes=[
                BootstrapNode(
                    node_id="remote-worker",
                    display_name="Remote Worker",
                    base_url="http://192.0.2.20:9110",
                    role="remote",
                    enabled=True,
                )
            ]
        )

        seed_nodes_from_config(session, config)
        updated = session.get(Node, "remote-worker")

    assert updated is not None
    assert updated.base_url == "http://192.0.2.20:9110"


def test_seed_nodes_from_config_respects_runtime_enabled_override() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    config = BootstrapConfig(
        nodes=[
            BootstrapNode(
                node_id="remote-worker",
                display_name="Remote Worker",
                base_url="http://192.0.2.20:9110",
                role="remote",
                enabled=True,
            )
        ]
    )

    with Session(engine) as session:
        session.add(AppSetting(key="node_enabled_overrides", value_json={"nodes": {"remote-worker": False}}))
        session.commit()

        seed_nodes_from_config(session, config)
        node = session.get(Node, "remote-worker")

    assert node is not None
    assert node.enabled is False


def test_seed_routing_from_config_inserts_default_rule_order() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    config = BootstrapConfig(
        nodes=[
            BootstrapNode(
                node_id="control-plane",
                display_name="Control Plane",
                base_url="http://127.0.0.1:8000",
                role="primary",
                enabled=True,
            ),
            BootstrapNode(
                node_id="remote-worker",
                display_name="Remote Worker",
                base_url="http://192.0.2.20:9110",
                role="remote",
                enabled=True,
            ),
        ]
    )

    with Session(engine) as session:
        seed_routing_from_config(session, config)
        route_nodes = session.scalars(select(RoutingRuleNode).where(RoutingRuleNode.rule_id == "batch-default")).all()

    assert [node.node_id for node in route_nodes] == ["remote-worker", "control-plane"]
