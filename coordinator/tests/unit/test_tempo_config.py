import pytest

import tempo_config
from tempo import IngestionLimits, Tempo

# Sample values for required S3 fields (only endpoint varies in tests).
_S3_DEFAULTS = {
    "bucket": "test-bucket",
    "access_key": "test-key",
    "secret_key": "test-secret",
}


@pytest.mark.parametrize(
    "endpoint, expected",
    [
        # No scheme, default HTTP port → strip :80
        ("10.149.12.3:80", "10.149.12.3"),
        # No scheme, default HTTPS port → strip :443
        ("10.149.12.3:443", "10.149.12.3"),
        # No scheme, non-default port → keep unchanged
        ("10.149.12.3:9000", "10.149.12.3:9000"),
        # No scheme, no port → keep unchanged
        ("10.149.12.3", "10.149.12.3"),
        # With scheme, default HTTP port → strip :80
        ("http://10.149.12.3:80", "http://10.149.12.3"),
        # With scheme, default HTTPS port → strip :443
        ("https://10.149.12.3:443", "https://10.149.12.3"),
        # With scheme, non-default port → keep unchanged
        ("http://10.149.12.3:9000", "http://10.149.12.3:9000"),
        # With scheme, no port → keep unchanged
        ("http://10.149.12.3", "http://10.149.12.3"),
        # Hostname without scheme, default HTTP port → strip :80
        ("minio.example.com:80", "minio.example.com"),
        # Hostname without scheme, default HTTPS port → strip :443
        ("minio.example.com:443", "minio.example.com"),
        # Port 8080 should not be stripped (resembles :80 but is not)
        ("10.149.12.3:8080", "10.149.12.3:8080"),
    ],
)
def test_s3_strips_default_port_from_endpoint(endpoint, expected):
    s3 = tempo_config.S3(endpoint=endpoint, **_S3_DEFAULTS)
    assert s3.endpoint == expected

tls_config = {
    "tls": {
        "ca_file": "/usr/local/share/ca-certificates/ca.crt",
        "cert_file": "/etc/worker/server.cert",
        "key_file": "/etc/worker/private.key",
    }
}


@pytest.mark.parametrize(
    "use_tls, expected_config",
    (
        (
            False,
            {
                "jaeger": {
                    "protocols": {
                        "grpc": {
                            "endpoint": f"0.0.0.0:{Tempo.receiver_ports['jaeger_grpc']}"
                        },
                        "thrift_http": {
                            "endpoint": f"0.0.0.0:{Tempo.receiver_ports['jaeger_thrift_http']}"
                        },
                    }
                },
                "zipkin": {"endpoint": f"0.0.0.0:{Tempo.receiver_ports['zipkin']}"},
                "otlp": {
                    "protocols": {
                        "http": {
                            "endpoint": f"0.0.0.0:{Tempo.receiver_ports['otlp_http']}"
                        },
                        "grpc": {
                            "endpoint": f"0.0.0.0:{Tempo.receiver_ports['otlp_grpc']}"
                        },
                    }
                },
            },
        ),
        (
            True,
            {
                "jaeger": {
                    "protocols": {
                        "thrift_http": {
                            "endpoint": f"0.0.0.0:{Tempo.receiver_ports['jaeger_thrift_http']}",
                            **tls_config,
                        },
                        "grpc": {
                            "endpoint": "0.0.0.0:14250",
                            **tls_config,
                        },
                    }
                },
                "zipkin": {
                    "endpoint": f"0.0.0.0:{Tempo.receiver_ports['zipkin']}",
                    **tls_config,
                },
                "otlp": {
                    "protocols": {
                        "http": {
                            "endpoint": f"0.0.0.0:{Tempo.receiver_ports['otlp_http']}",
                            **tls_config,
                        },
                        "grpc": {"endpoint": "0.0.0.0:4317", **tls_config},
                    }
                },
            },
        ),
    ),
)
def test_tempo_distributor_config(use_tls, expected_config):
    assert (
        Tempo(720, lambda: [])._build_distributor_config(use_tls).receivers
        == expected_config
    )


@pytest.mark.parametrize(
    "peers, expected_config",
    (
        (
            [],
            tempo_config.Memberlist(
                abort_if_cluster_join_fails=False, bind_port=7946, join_members=[]
            ),
        ),
        (
            ["peer1", "peer2"],
            tempo_config.Memberlist(
                abort_if_cluster_join_fails=False,
                bind_port=7946,
                join_members=["peer1:7946", "peer2:7946"],
            ),
        ),
    ),
)
def test_tempo_memberlist_config(peers, expected_config):
    assert Tempo(720, lambda: [])._build_memberlist_config(peers) == expected_config


@pytest.mark.parametrize(
    "addresses, expected_frontend_address",
    (
        # No query-frontend: use localhost
        (
            {},
            f"localhost:{Tempo.tempo_grpc_server_port}",
        ),
        # All workers have role 'all' (querier == query-frontend addresses):
        # use localhost so each querier connects to its own co-located query-frontend
        (
            {
                "querier": {"worker-0.svc-a.ns.svc.cluster.local", "worker2-0.svc-b.ns.svc.cluster.local"},
                "query-frontend": {"worker-0.svc-a.ns.svc.cluster.local", "worker2-0.svc-b.ns.svc.cluster.local"},
            },
            f"localhost:{Tempo.tempo_grpc_server_port}",
        ),
        # Single worker with role 'all': use localhost
        (
            {
                "querier": {"worker-0.svc-a.ns.svc.cluster.local"},
                "query-frontend": {"worker-0.svc-a.ns.svc.cluster.local"},
            },
            f"localhost:{Tempo.tempo_grpc_server_port}",
        ),
        # Dedicated query-frontend workers: use the service FQDN
        (
            {
                "querier": {"worker-querier-0.svc-q.ns.svc.cluster.local"},
                "query-frontend": {"worker-qf-0.svc-qf.ns.svc.cluster.local"},
            },
            f"svc-qf.ns.svc.cluster.local:{Tempo.tempo_grpc_server_port}",
        ),
        # Mixed: one 'all' worker and one dedicated querier - use service FQDN
        # because not all queriers have a co-located query-frontend
        (
            {
                "querier": {"worker-all-0.svc-a.ns.svc.cluster.local", "worker-q-0.svc-q.ns.svc.cluster.local"},
                "query-frontend": {"worker-all-0.svc-a.ns.svc.cluster.local"},
            },
            f"svc-a.ns.svc.cluster.local:{Tempo.tempo_grpc_server_port}",
        ),
    ),
)
def test_tempo_querier_config(addresses, expected_frontend_address):
    assert (
        Tempo(720, lambda: [])
        ._build_querier_config(addresses)
        .frontend_worker.frontend_address
        == expected_frontend_address
    )


@pytest.mark.parametrize(
    "addresses, expected_replication",
    (
        (
            {"querier": {"addr1"}, "ingester": {"addr1", "addr2", "addr3"}},
            3,
        ),
        (
            {"querier": {"addr1"}},
            1,
        ),
        (
            {"ingester": {"addr2"}, "querier": {"addr1"}},
            1,
        ),
    ),
)
def test_tempo_ingester_config(addresses, expected_replication):
    assert (
        Tempo(720, lambda: [])
        ._build_ingester_config(addresses)
        .lifecycler.ring.replication_factor
        == expected_replication
    )


def test_tempo_ingester_config_block_cut_thresholds():
    ingester = Tempo(720, lambda: [])._build_ingester_config({})
    assert ingester.max_block_bytes == 500 * 1024 * 1024
    assert ingester.max_block_duration == "30m"


# Tempo's own default ingestion limits, which IngestionLimits() also uses.
DEFAULT_INGESTION = {"rate_limit_bytes": 15000000, "max_traces_per_user": 10000}


@pytest.mark.parametrize(
    "limits, metrics_generator_enabled, expected_defaults",
    (
        # by default, Tempo's own default limits are written
        (IngestionLimits(), False, {"ingestion": DEFAULT_INGESTION}),
        # a limit set to None is left out, so Tempo uses its built-in default for it
        (
            IngestionLimits(rate_limit_bytes=None),
            False,
            {"ingestion": {"max_traces_per_user": 10000}},
        ),
        # 0 disables the live traces limit, so it is written as it is
        (
            IngestionLimits(max_traces_per_user=0),
            False,
            {"ingestion": {**DEFAULT_INGESTION, "max_traces_per_user": 0}},
        ),
        # the metrics-generator processors are written next to the limits
        (
            IngestionLimits(),
            True,
            {
                "ingestion": DEFAULT_INGESTION,
                "metrics_generator": {
                    "processors": ["span-metrics", "service-graphs", "local-blocks"]
                },
            },
        ),
    ),
)
def test_tempo_overrides_config(limits, metrics_generator_enabled, expected_defaults):
    overrides = Tempo(720, lambda: [], ingestion_limits=limits)._build_overrides_config(
        metrics_generator_enabled
    )
    defaults = overrides.defaults.model_dump(
        mode="json", by_alias=True, exclude_none=True
    )
    assert defaults == expected_defaults


def test_tempo_overrides_config_empty():
    # no limits and no metrics-generator processors: no overrides section at all
    tempo = Tempo(720, lambda: [], ingestion_limits=IngestionLimits(None, None))
    assert tempo._build_overrides_config(metrics_generator_enabled=False) is None


REMOTE_WRITE_ENDPOINTS = [{"url": "http://prometheus:9090/api/v1/write"}]


@pytest.mark.parametrize(
    "tempo, expected_slack",
    (
        # by default, the charm raises the slack above Tempo's own 30s default
        (Tempo(720, lambda: []), "120s"),
        (Tempo(720, lambda: [], metrics_ingestion_slack_seconds=300), "300s"),
        # None is left out, so Tempo uses its built-in default
        (Tempo(720, lambda: [], metrics_ingestion_slack_seconds=None), None),
    ),
)
def test_tempo_metrics_generator_ingestion_slack(tempo, expected_slack):
    metrics_generator = tempo._build_metrics_generator_config(
        remote_write_endpoints=REMOTE_WRITE_ENDPOINTS
    )
    assert metrics_generator.metrics_ingestion_time_range_slack == expected_slack
    dumped = metrics_generator.model_dump(mode="json", by_alias=True, exclude_none=True)
    if expected_slack is None:
        assert "metrics_ingestion_time_range_slack" not in dumped
    else:
        assert dumped["metrics_ingestion_time_range_slack"] == expected_slack


def test_tempo_metrics_generator_config_without_remote_write():
    # no remote-write endpoints: no metrics generator, so no slack either
    assert Tempo(720, lambda: [])._build_metrics_generator_config() is None
