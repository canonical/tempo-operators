"""Tests for how charm_tracing wraps the framework's event context."""

from typing import Optional

import ops
import pytest
from ops import testing

from charms.tempo_coordinator_k8s.v0.charm_tracing import trace_charm


@trace_charm(tracing_endpoint="tracing_endpoint")
class TracedCharm(ops.CharmBase):
    def __init__(self, framework: ops.Framework):
        super().__init__(framework)
        framework.observe(self.on.update_status, self._on_update_status)
        framework.observe(self.on.config_changed, self._on_config_changed)

    @property
    def tracing_endpoint(self) -> Optional[str]:
        # With no endpoint, the spans are only buffered.
        return None

    def _on_update_status(self, event: ops.UpdateStatusEvent):
        pass

    def _on_config_changed(self, event: ops.ConfigChangedEvent):
        # Only the leader may write the application's relation data. ops only
        # checks this while it knows that an event is running.
        relation = self.model.get_relation("db")
        assert relation is not None
        relation.data[self.app]["key"] = "value"


META = {"name": "traced", "requires": {"db": {"interface": "db"}}}


@pytest.fixture(autouse=True)
def buffer_in_tmp_path(tmp_path, monkeypatch):
    # The span buffer is written to the working directory.
    monkeypatch.chdir(tmp_path)


def test_deferred_event_is_reemitted():
    ctx = testing.Context(TracedCharm, meta=META)
    deferred = ctx.on.update_status().deferred(TracedCharm._on_update_status)
    state = testing.State(deferred=[deferred])

    state_out = ctx.run(ctx.on.update_status(), state)

    assert state_out.deferred == []


def test_framework_event_context_is_entered():
    ctx = testing.Context(TracedCharm, meta=META)
    relation = testing.Relation("db")
    state = testing.State(leader=False, relations={relation})

    with pytest.raises(testing.errors.UncaughtCharmError) as exc_info:
        ctx.run(ctx.on.config_changed(), state)

    assert isinstance(exc_info.value.__cause__, ops.RelationDataAccessError)
