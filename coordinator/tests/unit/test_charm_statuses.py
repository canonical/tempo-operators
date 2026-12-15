from dataclasses import replace

import ops
import pytest
from scenario import PeerRelation, Relation, State


def test_monolithic_status_no_s3_no_workers(context):
    state_out = context.run(
        context.on.start(), State(unit_status=ops.ActiveStatus(), leader=True)
    )
    assert state_out.unit_status.name == "blocked"


def test_scaled_status_no_s3(context, all_worker):
    state_out = context.run(
        context.on.start(),
        State(
            relations=[PeerRelation("peers", peers_data={1: {}, 2: {}})],
            unit_status=ops.ActiveStatus(),
        ),
    )
    assert state_out.unit_status.name == "blocked"


def test_scaled_status_no_workers(context, all_worker):
    state_out = context.run(
        context.on.start(),
        State(
            relations=[PeerRelation("peers", peers_data={1: {}, 2: {}})],
            unit_status=ops.ActiveStatus(),
        ),
    )
    assert state_out.unit_status.name == "blocked"


def test_scaled_status_with_s3_and_workers(
    context, s3, all_worker, nginx_container, nginx_prometheus_exporter_container
):
    state_out = context.run(
        context.on.start(),
        State(
            relations=[
                PeerRelation("peers", peers_data={1: {}, 2: {}}),
                s3,
                all_worker,
            ],
            containers=[nginx_container, nginx_prometheus_exporter_container],
            unit_status=ops.ActiveStatus(),
            leader=True,
        ),
    )
    assert state_out.unit_status.name == "active"


def test_happy_status(
    context,
    s3,
    all_worker,
    nginx_container,
    nginx_prometheus_exporter_container,
):
    state_out = context.run(
        context.on.start(),
        State(
            relations=[
                PeerRelation("peers", peers_data={1: {}, 2: {}}),
                s3,
                all_worker,
            ],
            containers=[nginx_container, nginx_prometheus_exporter_container],
            unit_status=ops.ActiveStatus(),
            leader=True,
        ),
    )
    assert state_out.unit_status.name == "active"


def test_multiple_ingresses_blocked(
    context,
    s3,
    nginx_container,
    nginx_prometheus_exporter_container,
    all_worker,
):
    """Test that charm is blocked when both traefik and istio ingresses are configured."""
    traefik_ingress = Relation(
        "ingress", remote_app_data={"external_host": "1.2.3.4", "scheme": "http"}
    )
    istio_ingress = Relation(
        "istio-ingress",
        remote_app_data={"external_host": "5.6.7.8", "tls_enabled": "False"},
    )
    state_out = context.run(
        context.on.update_status(),
        State(
            relations=[
                s3,
                all_worker,
                traefik_ingress,
                istio_ingress,
            ],
            containers=[nginx_container, nginx_prometheus_exporter_container],
            unit_status=ops.ActiveStatus(),
            leader=True,
        ),
    )
    assert state_out.unit_status == ops.BlockedStatus(
        "Multiple ingress relations are active ('ingress' and 'istio-ingress'). Remove one of the two."
    )


def test_metrics_generator(
    context,
    s3,
    nginx_container,
    nginx_prometheus_exporter_container,
    all_worker,
    remote_write,
):
    metrics_gen_worker = Relation(
        "tempo-cluster",
        remote_app_data={"role": '"metrics-generator"'},
    )
    state = State(
        relations=[
            PeerRelation("peers", peers_data={1: {}, 2: {}}),
            s3,
            all_worker,
            metrics_gen_worker,
        ],
        containers=[nginx_container, nginx_prometheus_exporter_container],
        unit_status=ops.ActiveStatus(),
        leader=True,
    )
    state_out = context.run(context.on.relation_changed(metrics_gen_worker), state)
    assert state_out.unit_status.name == "active"
    assert "metrics-generator disabled" in state_out.unit_status.message

    state = replace(
        state,
        relations=[
            PeerRelation("peers", peers_data={1: {}, 2: {}}),
            s3,
            all_worker,
            metrics_gen_worker,
            remote_write,
        ],
    )
    state_out = context.run(context.on.relation_changed(remote_write), state)
    assert state_out.unit_status.name == "active"
    assert "metrics-generator disabled" not in state_out.unit_status.message


@pytest.mark.parametrize(
    "client_max_body_size",
    ["1m", "512k", "10m", "1g", "0"],
)
def test_client_max_body_size_config(
    context,
    s3,
    all_worker,
    nginx_container,
    nginx_prometheus_exporter_container,
    client_max_body_size,
):
    """Ensure a valid client_max_body_size is forwarded to the nginx configuration."""
    # GIVEN a coordinator charm related to s3 and a worker, with client_max_body_size set
    state_in = State(
        relations=[
            PeerRelation("peers", peers_data={1: {}, 2: {}}),
            s3,
            all_worker,
        ],
        containers=[nginx_container, nginx_prometheus_exporter_container],
        unit_status=ops.ActiveStatus(),
        leader=True,
        config={"client_max_body_size": client_max_body_size},
    )

    # WHEN the charm is deployed and reconciles
    with context(context.on.update_status(), state_in) as mgr:
        mgr.run()
        # THEN the charm's nginx config carries the configured value
        assert (
            mgr.charm.coordinator._charm_nginx_config._client_max_body_size
            == client_max_body_size
        )
        # AND the coordinator's nginx config rebuild preserves it
        assert (
            mgr.charm.coordinator._build_nginx_config()._client_max_body_size
            == client_max_body_size
        )


@pytest.mark.parametrize(
    "client_max_body_size",
    ["100", "10MB", "m", "1 m"],
)
def test_invalid_client_max_body_size_blocks_unit(
    context,
    s3,
    all_worker,
    nginx_container,
    nginx_prometheus_exporter_container,
    client_max_body_size,
):
    """Ensure an invalid client_max_body_size blocks the unit and falls back to nginx's default."""
    # GIVEN a coordinator charm related to s3 and a worker, with an invalid client_max_body_size
    state_in = State(
        relations=[
            PeerRelation("peers", peers_data={1: {}, 2: {}}),
            s3,
            all_worker,
        ],
        containers=[nginx_container, nginx_prometheus_exporter_container],
        unit_status=ops.ActiveStatus(),
        leader=True,
        config={"client_max_body_size": client_max_body_size},
    )

    # WHEN the charm is deployed and reconciles
    with context(context.on.update_status(), state_in) as mgr:
        state_out = mgr.run()
        # THEN the nginx config falls back to nginx's default
        assert mgr.charm.coordinator._charm_nginx_config._client_max_body_size == "1m"

    # AND the unit is blocked with an actionable message
    assert state_out.unit_status.name == "blocked"
    assert "client_max_body_size" in state_out.unit_status.message
