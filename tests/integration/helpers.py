import json
import logging
import os
import shlex
import socket
import subprocess
from contextlib import contextmanager
from pathlib import Path
from typing import List, Literal, Optional, Sequence, Set, cast

import jubilant
import requests
import yaml
from jubilant import Juju, all_active, all_agents_idle
from lightkube import Client
from lightkube.generic_resource import create_namespaced_resource
from tenacity import (
    before_sleep_log,
    retry,
    stop_after_attempt,
    stop_after_delay,
    wait_fixed,
)

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]


def pack(root: Path | str = "./", platform: str | None = None) -> Path:
    """Pack a local charm and return the path to the packed .charm file."""
    platform_arg = f" --platform {platform}" if platform else ""
    cmd = f"charmcraft pack -p {root}{platform_arg}"
    proc = subprocess.run(
        shlex.split(cmd),
        check=True,
        capture_output=True,
        text=True,
    )
    # charmcraft prints "Packed <filename>" lines to stderr
    packed_charms = [
        line.split()[1]
        for line in proc.stderr.strip().splitlines()
        if line.startswith("Packed")
    ]
    if not packed_charms:
        raise ValueError(
            f"unable to get packed charm(s) ({cmd!r} completed with "
            f"{proc.returncode=}, {proc.stdout=}, {proc.stderr=})"
        )
    if len(packed_charms) > 1:
        raise ValueError(
            "This charm supports multiple platforms. "
            "Pass a `platform` argument to control which charm you're getting instead."
        )
    return Path(packed_charms[0]).resolve()


def get_resources(root: Path | str = "./") -> dict[str, str] | None:
    """Obtain charm resources from metadata.yaml or charmcraft.yaml upstream-source fields."""
    for meta_name in ("metadata.yaml", "charmcraft.yaml"):
        meta_path = Path(root) / meta_name
        if meta_path.exists():
            meta = yaml.safe_load(meta_path.read_text())
            if meta_resources := meta.get("resources"):
                return {
                    resource: res_meta["upstream-source"]
                    for resource, res_meta in meta_resources.items()
                }
            logger.info(
                "resources not found in %s; proceeding without resources", meta_name
            )
            return None
    logger.error(
        "metadata/charmcraft.yaml not found at %s; unable to load resources", root
    )
    return None


CI_TRUE_VALUES = {"1", "true", "yes"}
COORDINATOR_CHARM_FILENAME = "tempo-coordinator-k8s_ubuntu@26.04-amd64.charm"
WORKER_CHARM_FILENAME = "tempo-worker-k8s_ubuntu@26.04-amd64.charm"

TRACEGEN_SCRIPT_PATH = REPO_ROOT / "coordinator" / "scripts" / "tracegen.py"
INTEGRATION_TESTERS_CHANNEL = "2/edge"
DEV_EDGE_CHANNEL = "dev/edge"

# Application names used uniformly across the tests
PROMETHEUS_APP = "prometheus"
GRAFANA_APP = "grafana"
S3_APP = "seaweedfs"
WORKER_APP = "tempo-worker"
TEMPO_APP = "tempo"
SSC_APP = "ssc"
TRAEFIK_APP = "trfk"
ISTIO_APP = "istio-k8s"
ISTIO_BEACON_APP = "istio-beacon-k8s"
ISTIO_INGRESS_APP = "istio-ingress-k8s"

ALL_ROLES = [
    "querier",
    "query_frontend",
    "ingester",
    "distributor",
    "compactor",
    "metrics_generator",
]
ALL_WORKERS = [f"{WORKER_APP}-" + role.replace("_", "-") for role in ALL_ROLES]

protocols_endpoints = {
    "jaeger_thrift_http": "{scheme}://{hostname}:14268/api/traces?format=jaeger.thrift",
    "zipkin": "{scheme}://{hostname}:9411/v1/traces",
    "jaeger_grpc": "{hostname}:14250",
    "otlp_http": "{scheme}://{hostname}:4318/v1/traces",
    "otlp_grpc": "{hostname}:4317",
}

api_endpoints = {
    "tempo_http": "{scheme}://{hostname}:3200/api",
    "tempo_grpc": "{hostname}:9096",
}


def _ci_enabled() -> bool:
    return os.getenv("CI", "").strip().lower() in CI_TRUE_VALUES


def _set_ci_charm_paths_if_unset() -> None:
    if not _ci_enabled():
        return

    coordinator_path = Path.cwd() / COORDINATOR_CHARM_FILENAME
    worker_path = Path.cwd() / WORKER_CHARM_FILENAME

    if coordinator_path.is_file() and not os.getenv("COORDINATOR_CHARM_PATH"):
        os.environ["COORDINATOR_CHARM_PATH"] = str(coordinator_path)
    if worker_path.is_file() and not os.getenv("WORKER_CHARM_PATH"):
        os.environ["WORKER_CHARM_PATH"] = str(worker_path)


def run_command(model_name: str, app_name: str, unit_num: int, command: list) -> bytes:
    cmd = ["juju", "ssh", "--model", model_name, f"{app_name}/{unit_num}", *command]
    try:
        res = subprocess.run(
            cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
        )
        logger.info(res)
    except subprocess.CalledProcessError as exc:
        logger.error(exc.stdout.decode())
        raise exc
    return res.stdout


def get_app_ip_address(juju: Juju, app_name: str):
    """Return a juju application's IP address."""
    return juju.status().apps[app_name].address


def get_unit_ip_address(juju: Juju, app_name: str, unit_no: int):
    """Return a juju unit's IP address."""
    return juju.status().apps[app_name].units[f"{app_name}/{unit_no}"].address


@retry(
    stop=stop_after_attempt(60),
    wait=wait_fixed(5),
    before_sleep=before_sleep_log(logger, logging.INFO),
    reraise=True,
)
def wait_for_tcp_port_open(host: str, port: int):
    """Block until a TCP connection to host:port succeeds."""
    with socket.create_connection((host, port), timeout=3):
        pass


@retry(
    stop=stop_after_delay(180),
    wait=wait_fixed(5),
    before_sleep=before_sleep_log(logger, logging.INFO),
    reraise=True,
)
def wait_until_ready(host: str, scheme: str = "http", port: int = 3200) -> None:
    """Block until Tempo's /ready endpoint returns HTTP 200.

    Tempo serves port 3200 while /ready still returns 503 during the compactor ring
    stability wait, so waiting for the TCP port alone is not sufficient.
    """
    requests.get(f"{scheme}://{host}:{port}/ready", timeout=5).raise_for_status()


def charm_and_channel_and_resources(
    role: Literal["coordinator", "worker"], charm_path_key: str, charm_channel_key: str
):
    """Tempo coordinator or worker charm used for integration testing.

    Build once per session and reuse it in all integration tests to save some minutes/hours.
    """
    _set_ci_charm_paths_if_unset()
    # deploy charm from charmhub
    if channel_from_env := os.getenv(charm_channel_key):
        charm = f"tempo-{role}-k8s"
        logger.info("Using published %s charm from %s", charm, channel_from_env)
        return charm, channel_from_env, None
    # else deploy from a charm packed locally
    if path_from_env := os.getenv(charm_path_key):
        charm_path = Path(path_from_env).absolute()
        logger.info("Using local %s charm: %s", role, charm_path)
        # Ensure we read resources from the charm source directory for the
        # requested role, rather than from the parent of a packed charm file
        # which may be the repository root and contain a different charm's
        # metadata.
        return (
            charm_path,
            None,
            get_resources(REPO_ROOT / role),
        )
    # else try to pack the charm
    for _ in range(3):
        logger.info("packing Tempo %s charm...", role)
        try:
            pth = pack(REPO_ROOT / role)
        except subprocess.CalledProcessError:
            logger.warning("Failed to build Tempo %s. Trying again!", role)
            continue
        pth = _resolve_packed_charm(pth, REPO_ROOT / role)
        os.environ[charm_path_key] = str(pth)
        return pth, None, get_resources(REPO_ROOT / role)
    raise subprocess.CalledProcessError(1, f"pack {role}")


def _resolve_packed_charm(packed: Path, project_dir: Path) -> Path:
    # charmcraft 4.4.1 and 4.4.2 ignore the output directory passed to
    # `charmcraft pack` and leave the .charm file inside the project
    # directory instead: https://github.com/canonical/charmcraft/issues/2854
    # Same workaround as Juju's test helpers: https://github.com/juju/juju/pull/23174
    if packed.is_file():
        return packed
    in_project_dir = project_dir / packed.name
    if in_project_dir.is_file():
        return in_project_dir
    raise FileNotFoundError(
        f"packed charm {packed.name} not found in {packed.parent} or {project_dir}"
    )


def deploy_tempo(juju: Juju, name: str = TEMPO_APP):
    charm_url, channel, resources = charm_and_channel_and_resources(
        "coordinator", "COORDINATOR_CHARM_PATH", "COORDINATOR_CHARM_CHANNEL"
    )
    juju.deploy(
        charm_url,
        name,
        channel=channel,
        resources=resources,
        trust=True,
    )


def deploy_s3(juju: Juju, s3: str = S3_APP, wait_for_idle: bool = True):
    if s3 not in juju.status().apps:
        juju.deploy("seaweedfs-k8s", s3, channel="edge")

    if wait_for_idle:
        juju.wait(
            lambda status: jubilant.all_active(status, s3),
            timeout=2000,
            delay=5,
            successes=3,
        )


def _deploy_cluster(
    juju: Juju,
    workers: Sequence[str],
    s3: str = S3_APP,
    coordinator: str = TEMPO_APP,
    wait_for_idle: bool = True,
):
    if coordinator not in juju.status().apps:
        deploy_tempo(juju, name=coordinator)

    for worker in workers:
        juju.integrate(coordinator, worker)
        # if we have an explicit metrics generator worker, we need to integrate with prometheus not to be in blocked
        if "metrics-generator" in worker:
            juju.integrate(
                PROMETHEUS_APP + ":receive-remote-write",
                coordinator + ":send-remote-write",
            )

    deploy_s3(juju, s3=s3, wait_for_idle=False)
    juju.integrate(coordinator, s3)

    if wait_for_idle:
        juju.wait(
            lambda status: jubilant.all_active(status, coordinator, *workers, s3),
            timeout=2000,
            delay=5,
            successes=3,
        )


def deploy_monolithic_cluster(
    juju: Juju,
    worker: str = WORKER_APP,
    s3: str = S3_APP,
    coordinator: str = TEMPO_APP,
    wait_for_idle: bool = True,
):
    """Deploy a tempo monolithic cluster."""
    tempo_worker_charm_url, channel, resources = charm_and_channel_and_resources(
        "worker", "WORKER_CHARM_PATH", "WORKER_CHARM_CHANNEL"
    )
    juju.deploy(
        tempo_worker_charm_url,
        app=worker,
        channel=channel,
        trust=True,
        resources=resources,
    )
    _deploy_cluster(
        juju,
        [worker],
        coordinator=coordinator,
        s3=s3,
        wait_for_idle=wait_for_idle,
    )


def deploy_prometheus(juju: Juju):
    """Deploy a pinned revision of prometheus that we know to work."""
    juju.deploy(
        "prometheus-k8s",
        app=PROMETHEUS_APP,
        revision=254,  # what's on 2/edge at July 17, 2025.
        channel=INTEGRATION_TESTERS_CHANNEL,
        trust=True,
    )


def deploy_grafana(juju: Juju):
    """Deploy a pinned revision of grafana that we know to work."""
    juju.deploy(
        "grafana-k8s",
        app=GRAFANA_APP,
        revision=190,  # what's on dev/edge at May 26, 2026.
        channel=DEV_EDGE_CHANNEL,
        trust=True,
    )


def deploy_istio(juju: Juju):
    """Deploy Istio service mesh."""
    juju.deploy(
        "istio-k8s",
        app=ISTIO_APP,
        channel=INTEGRATION_TESTERS_CHANNEL,
        trust=True,
    )


def deploy_istio_beacon(juju: Juju):
    """Deploy Istio beacon for ambient mode support."""
    juju.deploy(
        "istio-beacon-k8s",
        app=ISTIO_BEACON_APP,
        channel=INTEGRATION_TESTERS_CHANNEL,
        trust=True,
    )


def deploy_distributed_cluster(
    juju: Juju,
    roles: Sequence[str],
    worker: str = WORKER_APP,
    coordinator: str = TEMPO_APP,
    s3: str = S3_APP,
):
    """Deploy a tempo distributed cluster."""
    tempo_worker_charm_url, channel, resources = charm_and_channel_and_resources(
        "worker", "WORKER_CHARM_PATH", "WORKER_CHARM_CHANNEL"
    )

    all_workers = []

    for role in roles:
        role_sanitized = role.replace("_", "-")
        worker_name = f"{worker}-{role_sanitized}"
        all_workers.append(worker_name)

        juju.deploy(
            tempo_worker_charm_url,
            app=worker_name,
            channel=channel,
            trust=True,
            config={"role-all": False, f"role-{role_sanitized}": True},
            resources=resources,
        )

        if role_sanitized == "metrics-generator":
            deploy_prometheus(juju)

    return _deploy_cluster(juju, all_workers, coordinator=coordinator, s3=s3)


def _get_query_url(
    tempo_host: str,
    service_name: str = "tracegen",
    tls: bool = True,
    nonce: Optional[str] = None,
):
    nonce_param = f"%20tracegen.nonce={nonce}" if nonce else ""
    url = f"{'https' if tls else 'http'}://{tempo_host}:3200/api/search?tags=service.name={service_name}{nonce_param}"
    return url


def query_traces_from_client_localhost(
    tempo_host: str,
    service_name: str = "tracegen",
    tls: bool = True,
    nonce: Optional[str] = None,
):
    """Query traces by running requests.get from the test host machine (outside the cluster)."""
    url = _get_query_url(
        tempo_host,
        service_name,
        tls,
        nonce,
    )
    req = requests.get(
        url,
        verify=False,
        timeout=5,
    )
    assert req.status_code == 200, req.reason
    traces = json.loads(req.text)["traces"]
    return traces


def query_traces_from_client_pod(
    tempo_host: str,
    service_name: str = "tracegen",
    tls: bool = True,
    nonce: Optional[str] = None,
    source_pod: Optional[str] = None,
    juju: Optional[Juju] = None,
):
    """Query traces by running curl from inside a pod (within the cluster)."""
    url = _get_query_url(
        tempo_host,
        service_name,
        tls,
        nonce,
    )
    logger.info("Running curl from pod %s to %s", source_pod, url)
    result = juju.exec(f"curl -s {url}", unit=source_pod)
    response_text = result.stdout
    logger.info("Pod response: %s", response_text)
    traces = json.loads(response_text)["traces"]
    return traces


@retry(stop=stop_after_attempt(20), wait=wait_fixed(20))
def query_traces_patiently_from_client_localhost(
    tempo_host: str,
    service_name: str = "tracegen",
    tls: bool = True,
    nonce: Optional[str] = None,
):
    """Query traces from localhost with retries until traces are found."""
    logger.info("polling %s for service %r traces...", tempo_host, service_name)
    traces = query_traces_from_client_localhost(
        tempo_host,
        service_name=service_name,
        tls=tls,
        nonce=nonce,
    )
    assert len(traces) > 0, "no traces found"
    return traces


@retry(stop=stop_after_attempt(20), wait=wait_fixed(20))
def query_traces_patiently_from_client_pod(
    tempo_host: str,
    service_name: str = "tracegen",
    tls: bool = True,
    nonce: Optional[str] = None,
    source_pod: Optional[str] = None,
    juju: Optional[Juju] = None,
):
    """Query traces from inside a pod with retries until traces are found."""
    logger.info("polling %s for service %r traces...", tempo_host, service_name)
    traces = query_traces_from_client_pod(
        tempo_host,
        service_name=service_name,
        tls=tls,
        nonce=nonce,
        source_pod=source_pod,
        juju=juju,
    )
    assert len(traces) > 0, "no traces found"
    return traces


def query_traces_from_worker_pod(
    juju: Juju,
    service_name: str = "tracegen",
    tls: bool = False,
    nonce: Optional[str] = None,
    start_time: Optional[float] = None,
    worker_unit: str = f"{WORKER_APP}/0",
) -> List[dict]:
    """Query Tempo traces from inside the worker pod (bypasses ztunnel RBAC).

    Uses Python urllib (always available in Juju charm rocks) to call localhost:3200,
    which reaches the Tempo binary via the shared pod network namespace.
    Localhost connections are not intercepted by ztunnel.
    """
    nonce_param = f"%20tracegen.nonce={nonce}" if nonce else ""
    if start_time is not None:
        # Tempo requires both start and end; use a generous 2-hour window.
        # Cast to int: Tempo's API rejects float timestamps with HTTP 400.
        start_time_int = int(start_time)
        end_time = start_time_int + 7200
        time_params = f"&start={start_time_int}&end={end_time}"
    else:
        time_params = ""
    url = (
        f"http://localhost:3200/api/search"
        f"?tags=service.name%3D{service_name}{nonce_param}{time_params}"
    )
    result = juju.exec(
        f'python3 -c "'
        f"import urllib.request, json; "
        f"r = urllib.request.urlopen('{url}'); "
        f'print(r.read().decode())"',
        unit=worker_unit,
    )
    return json.loads(result.stdout)["traces"]


def get_ingested_traces_service_names(tempo_host: str, tls: bool) -> Set[str]:
    """Fetch all ingested traces tags."""
    logger.info("querying %s for tags...", tempo_host)

    url = f"{'https' if tls else 'http'}://{tempo_host}:3200/api/search/tag/service.name/values"
    req = requests.get(
        url,
        verify=False,
    )
    assert req.status_code == 200, req.reason
    tags = cast(List[str], json.loads(req.text)["tagValues"])
    return set(tags)


def emit_trace(
    endpoint: str,
    nonce: Optional[str] = None,
    proto: str = "otlp_http",
    service_name: Optional[str] = "tracegen",
    verbose: int = 0,
    ca_cert_path: Optional[str] = None,
):
    """Run tracegen from the test host (outside the cluster).

    For TLS scenarios pass the CA cert path obtained from the certificates provider charm.
    """
    # tracegen.py using PEP 723 script metadata, so we use uv
    cmd = f"uv run {TRACEGEN_SCRIPT_PATH}"
    env = os.environ.copy()
    env.update(
        {
            "TRACEGEN_SERVICE": service_name or "",
            "TRACEGEN_ENDPOINT": endpoint,
            "TRACEGEN_VERBOSE": str(verbose),
            "TRACEGEN_PROTOCOL": proto,
            "TRACEGEN_CERT": ca_cert_path or "",
            "TRACEGEN_NONCE": nonce or "",
        }
    )
    logger.info("running tracegen locally: endpoint=%r proto=%r", endpoint, proto)
    out = subprocess.run(
        shlex.split(cmd),
        text=True,
        capture_output=True,
        check=True,
        env=env,
        timeout=300,
    )
    logger.info("tracegen completed; stdout=%r", out.stdout)
    return out


def _get_endpoint(protocol: str, hostname: str, tls: bool):
    protocol_endpoint = protocols_endpoints.get(protocol) or api_endpoints.get(protocol)
    if protocol_endpoint is None:
        raise ValueError(f"Invalid protocol {protocol}")

    if "grpc" in protocol:
        return protocol_endpoint.format(hostname=hostname)
    return protocol_endpoint.format(
        hostname=hostname, scheme="https" if tls else "http"
    )


def get_tempo_ingressed_endpoint(hostname: str, protocol: str, tls: bool):
    return _get_endpoint(protocol, hostname, tls)


def get_tempo_internal_endpoint(juju: Juju, protocol: str, tls: bool, unit: int = 0):
    hostname = (
        f"{TEMPO_APP}-{unit}.{TEMPO_APP}-endpoints.{juju.model}.svc.cluster.local"
    )
    return _get_endpoint(protocol, hostname, tls)


def get_tempo_application_endpoint(tempo_ip: str, protocol: str, tls: bool):
    return _get_endpoint(protocol, tempo_ip, tls)


def get_ingress_proxied_hostname(juju: Juju):
    return json.loads(
        juju.run(TRAEFIK_APP + "/0", "show-proxied-endpoints").results[
            "proxied-endpoints"
        ]
    )[TRAEFIK_APP]["url"].split("://")[1]


def get_istio_ingress_ip(juju: Juju, app_name: str = "istio-ingress"):
    """Get the istio-ingress public IP address from Kubernetes."""
    gateway_resource = create_namespaced_resource(
        group="gateway.networking.k8s.io",
        version="v1",
        kind="Gateway",
        plural="gateways",
    )
    client = Client()
    gateway = client.get(gateway_resource, app_name, namespace=juju.model)
    if gateway.status and gateway.status.get("addresses"):
        return gateway.status["addresses"][0]["value"]
    raise ValueError(f"No ingress address found for {app_name}")


@contextmanager
def service_mesh(
    juju: Juju,
    beacon_app_name: str,
    apps_to_be_related_with_beacon: List[str],
):
    """Temporarily enable service mesh in the model."""
    # Track which relations were actually added so partial setup failures
    # are cleaned up correctly (if setup raises before yield, __exit__ is
    # never called, so the try/finally must wrap setup too).
    successfully_related: List[str] = []
    try:
        juju.config(ISTIO_BEACON_APP, {"model-on-mesh": "true"})
        for app in apps_to_be_related_with_beacon:
            juju.integrate(beacon_app_name + ":service-mesh", app + ":service-mesh")
            successfully_related.append(app)
        juju.wait(
            all_active,
            timeout=1000,
            delay=5,
            successes=5,
        )
        yield
    finally:
        # Always tear down the mesh, even if setup or the test body raised an exception.
        # Without this, a failing mesh test would leave the mesh active and cause
        # RBAC-related failures in all subsequent tests.
        juju.config(ISTIO_BEACON_APP, {"model-on-mesh": "false"})
        for app in successfully_related:
            try:
                juju.remove_relation(
                    beacon_app_name + ":service-mesh", app + ":service-mesh", force=True
                )
            except Exception:
                pass  # best-effort: don't mask the original exception
        # Wait for workload to be active AND agents to be idle (all departure hooks done).
        # Using all_agents_idle prevents the next test from starting while service-mesh
        # teardown hooks are still running (which could cause port-temporarily-unreachable
        # failures in subsequent tests).
        juju.wait(
            lambda status: all_active(status) and all_agents_idle(status),
            timeout=1000,
            delay=5,
            successes=5,
        )


def scrape_metrics(juju: Juju, app: str) -> str:
    """Scrape the Prometheus /metrics endpoint of *app* and return the raw text."""
    app_ip = get_app_ip_address(juju, app)
    resp = requests.get(f"http://{app_ip}:3200/metrics", timeout=15)
    resp.raise_for_status()
    return resp.text


def metric_value(metrics_text: str, metric_name: str) -> float:
    """Return the sum of all label combinations for *metric_name*.

    Raises ``KeyError`` if the metric is not present at all.
    """
    total = 0.0
    found = False
    for line in metrics_text.splitlines():
        if line.startswith("#") or not line.strip():
            continue
        bare = line.split("{")[0].split()[0]
        if bare == metric_name:
            try:
                total += float(line.split()[-1])
                found = True
            except ValueError:
                pass
    if not found:
        raise KeyError(f"metric not found: {metric_name!r}")
    return total
