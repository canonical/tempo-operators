mock_provider "juju" {}

variables {
  model_uuid = "00000000-0000-0000-0000-000000000000"
  channel    = "dev/edge"
}

run "empty_workers" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {}
  }
}

run "invalid_worker_key" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      compactor        = {}
      distributor      = {}
      ingester         = {}
      querier          = {}
      "query-frontend" = {}
      invalid-role     = {}
    }
  }
}

run "all_with_other_roles" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      all                 = {}
      "metrics-generator" = {}
    }
  }
}

run "missing_compactor" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      distributor         = {}
      ingester            = {}
      "metrics-generator" = {}
      querier             = {}
      "query-frontend"    = {}
    }
  }
}

run "missing_distributor" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      compactor           = {}
      ingester            = {}
      "metrics-generator" = {}
      querier             = {}
      "query-frontend"    = {}
    }
  }
}

run "missing_ingester" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      compactor           = {}
      distributor         = {}
      "metrics-generator" = {}
      querier             = {}
      "query-frontend"    = {}
    }
  }
}

run "missing_querier" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      compactor           = {}
      distributor         = {}
      ingester            = {}
      "metrics-generator" = {}
      "query-frontend"    = {}
    }
  }
}

run "missing_query_frontend" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      compactor           = {}
      distributor         = {}
      ingester            = {}
      "metrics-generator" = {}
      querier             = {}
    }
  }
}

run "role_flag_in_worker_config" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      compactor        = {}
      distributor      = {}
      ingester         = {}
      querier          = {}
      "query-frontend" = { config = { "role-metrics-generator" = "true" } }
    }
  }
}

run "duplicate_worker_app_name" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      compactor        = { app_name = "tempo-worker" }
      distributor      = { app_name = "tempo-worker" }
      ingester         = {}
      querier          = {}
      "query-frontend" = {}
    }
  }
}

run "worker_app_name_collides_with_default" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      compactor        = { app_name = "tempo-ingester" }
      distributor      = {}
      ingester         = {}
      querier          = {}
      "query-frontend" = {}
    }
  }
}

run "worker_app_name_collides_with_coordinator" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    coordinator_name = "my-tempo"
    workers = {
      all = { app_name = "my-tempo" }
    }
  }
}

run "worker_app_name_collides_with_s3_integrator" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    s3_endpoint   = "https://s3.example.com"
    s3_access_key = "access-key"
    s3_secret_key = "secret-key"
    workers = {
      all = { app_name = "tempo-s3-integrator" }
    }
  }
}

run "negative_worker_units" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      all = { units = -1 }
    }
  }
}

run "fractional_worker_units" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      all = { units = 1.5 }
    }
  }
}

run "zero_worker_units" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    workers = {
      all = { units = 0 }
    }
  }
}

run "invalid_coordinator_and_s3_integrator_units" {
  command         = plan
  expect_failures = [var.coordinator_units, var.s3_integrator_units]

  variables {
    coordinator_units   = 1.5
    s3_integrator_units = 0
  }
}

run "anti_affinity_with_custom_worker_constraints" {
  command         = plan
  expect_failures = [var.workers]

  variables {
    anti_affinity = true
    workers = {
      all = { constraints = "arch=arm64" }
    }
  }
}

run "s3_endpoint_without_credentials" {
  command         = plan
  expect_failures = [var.s3_endpoint]

  variables {
    s3_endpoint = "https://s3.example.com"
  }
}

run "s3_credentials_without_endpoint" {
  command         = plan
  expect_failures = [var.s3_endpoint]

  variables {
    s3_access_key = "access-key"
    s3_secret_key = "secret-key"
  }
}

run "s3_endpoint_without_access_key" {
  command         = plan
  expect_failures = [var.s3_endpoint]

  variables {
    s3_endpoint   = "https://s3.example.com"
    s3_secret_key = "secret-key"
  }
}

run "s3_endpoint_without_secret_key" {
  command         = plan
  expect_failures = [var.s3_endpoint]

  variables {
    s3_endpoint   = "https://s3.example.com"
    s3_access_key = "access-key"
  }
}

run "invalid_channel" {
  command         = plan
  expect_failures = [var.channel]

  variables {
    channel = "stable"
  }
}

run "anti_affinity_with_custom_coordinator_constraints" {
  command         = plan
  expect_failures = [var.coordinator_constraints]

  variables {
    anti_affinity           = true
    coordinator_constraints = "arch=arm64"
  }
}
