mock_provider "juju" {}

variables {
  model_uuid = "00000000-0000-0000-0000-000000000000"
  channel    = "dev/edge"
}

run "default_workers" {
  command = plan

  assert {
    condition = output.app_names == {
      tempo_coordinator       = "tempo"
      tempo_compactor         = "tempo-compactor"
      tempo_distributor       = "tempo-distributor"
      tempo_ingester          = "tempo-ingester"
      tempo_metrics_generator = "tempo-metrics-generator"
      tempo_querier           = "tempo-querier"
      tempo_query_frontend    = "tempo-query-frontend"
    }
    error_message = "The default topology must retain all six worker apps and the legacy app_names keys."
  }

  assert {
    condition     = length(juju_integration.coordinator_to_worker) == 6
    error_message = "Expected six coordinator-to-worker integrations."
  }

  assert {
    condition     = alltrue([for worker in values(module.tempo_worker) : worker.units == 1])
    error_message = "Expected every default worker app to have one unit."
  }

  assert {
    condition = alltrue([
      for role, config in local.worker_role_config :
      length(config) == 2 && config["role-all"] == "false" && config["role-${role}"] == "true"
    ])
    error_message = "Every distributed worker must disable the charm's default role-all and enable its own role."
  }
}

run "monolithic_mode" {
  command = plan

  variables {
    workers = {
      all = {
        units              = 3
        config             = { "log-level" = "debug" }
        storage_directives = { "wal" = "30G" }
      }
    }
  }

  assert {
    condition     = length(module.tempo_worker) == 1 && length(juju_integration.coordinator_to_worker) == 1
    error_message = "Monolithic mode must deploy and relate exactly one worker application."
  }

  assert {
    condition     = output.app_names.tempo_all == "tempo-all" && module.tempo_worker["all"].units == 3
    error_message = "Expected the monolithic worker to be named tempo-all and have three units."
  }

  assert {
    condition     = length(local.worker_role_config["all"]) == 1 && local.worker_role_config["all"]["role-all"] == "true"
    error_message = "Monolithic mode must explicitly enable role-all without enabling any other role flags."
  }

  assert {
    condition = module.tempo_worker["all"].config == tomap({
      "role-all"  = "true"
      "log-level" = "debug"
    })
    error_message = "Expected the monolithic application to enable role-all and apply the supplied config."
  }

  assert {
    condition     = module.tempo_worker["all"].storage_directives == tomap({ "wal" = "30G" })
    error_message = "Expected the monolithic application to apply the supplied storage directives."
  }
}

run "minimum_distributed_topology" {
  command = plan

  variables {
    workers = {
      compactor        = {}
      distributor      = { units = 2 }
      ingester         = { units = 3 }
      querier          = {}
      "query-frontend" = { units = 4 }
    }
  }

  assert {
    condition     = length(module.tempo_worker) == 5 && length(juju_integration.coordinator_to_worker) == 5 && !contains(keys(output.app_names), "tempo_metrics_generator")
    error_message = "Distributed mode must work without the optional metrics-generator."
  }

  assert {
    condition     = module.tempo_worker["distributor"].units == 2 && module.tempo_worker["ingester"].units == 3 && module.tempo_worker["query-frontend"].units == 4
    error_message = "Expected custom unit counts on the corresponding worker applications."
  }
}

run "custom_app_names" {
  command = plan

  variables {
    coordinator_name = "my-tempo"
    workers = {
      compactor        = {}
      distributor      = {}
      ingester         = {}
      querier          = {}
      "query-frontend" = { app_name = "my-query-frontend" }
    }
  }

  assert {
    condition     = output.app_names.tempo_coordinator == "my-tempo" && output.app_names.tempo_query_frontend == "my-query-frontend" && output.app_names.tempo_querier == "tempo-querier"
    error_message = "Expected coordinator and worker name overrides without changing other worker names or output keys."
  }

  assert {
    condition = toset([
      for app in juju_integration.coordinator_to_worker["query-frontend"].application : "${app.name}:${app.endpoint}"
    ]) == toset(["my-tempo:tempo-cluster", "my-query-frontend:tempo-cluster"])
    error_message = "The coordinator-to-worker integration must use the overridden application names."
  }
}
