# Preserve distributed worker and integration state when upgrading from individual role inputs.
moved {
  from = module.tempo_compactor
  to   = module.tempo_worker["compactor"]
}

moved {
  from = module.tempo_distributor
  to   = module.tempo_worker["distributor"]
}

moved {
  from = module.tempo_ingester
  to   = module.tempo_worker["ingester"]
}

moved {
  from = module.tempo_metrics_generator
  to   = module.tempo_worker["metrics-generator"]
}

moved {
  from = module.tempo_querier
  to   = module.tempo_worker["querier"]
}

moved {
  from = module.tempo_query_frontend
  to   = module.tempo_worker["query-frontend"]
}

moved {
  from = juju_integration.coordinator_to_compactor
  to   = juju_integration.coordinator_to_worker["compactor"]
}

moved {
  from = juju_integration.coordinator_to_distributor
  to   = juju_integration.coordinator_to_worker["distributor"]
}

moved {
  from = juju_integration.coordinator_to_ingester
  to   = juju_integration.coordinator_to_worker["ingester"]
}

moved {
  from = juju_integration.coordinator_to_metrics_generator
  to   = juju_integration.coordinator_to_worker["metrics-generator"]
}

moved {
  from = juju_integration.coordinator_to_querier
  to   = juju_integration.coordinator_to_worker["querier"]
}

moved {
  from = juju_integration.coordinator_to_query_frontend
  to   = juju_integration.coordinator_to_worker["query-frontend"]
}

# Existing module-managed S3 resources are now conditional.
moved {
  from = juju_secret.tempo_s3_credentials_secret
  to   = juju_secret.tempo_s3_credentials_secret[0]
}

moved {
  from = juju_access_secret.tempo_s3_secret_access
  to   = juju_access_secret.tempo_s3_secret_access[0]
}

moved {
  from = juju_application.s3_integrator
  to   = juju_application.s3_integrator[0]
}

moved {
  from = juju_integration.coordinator_to_s3_integrator
  to   = juju_integration.coordinator_to_s3_integrator[0]
}
