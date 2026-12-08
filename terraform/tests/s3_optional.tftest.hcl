mock_provider "juju" {}

variables {
  model_uuid = "00000000-0000-0000-0000-000000000000"
  channel    = "dev/edge"
}

run "s3_disabled_by_default" {
  command = plan

  assert {
    condition     = length(juju_application.s3_integrator) == 0 && length(juju_secret.tempo_s3_credentials_secret) == 0 && length(juju_access_secret.tempo_s3_secret_access) == 0 && length(juju_integration.coordinator_to_s3_integrator) == 0
    error_message = "The module must not manage any S3 resources when the S3 inputs are omitted."
  }

  assert {
    condition     = !contains(keys(output.app_names), "tempo_s3_integrator") && output.requires.s3 == "s3"
    error_message = "Without a managed S3 integrator, omit its app name but still expose the coordinator's S3 endpoint."
  }
}

run "s3_enabled" {
  command = plan

  variables {
    s3_endpoint   = "https://s3.example.com"
    s3_access_key = "access-key"
    s3_secret_key = "secret-key"
  }

  assert {
    condition     = length(juju_application.s3_integrator) == 1 && length(juju_secret.tempo_s3_credentials_secret) == 1 && length(juju_access_secret.tempo_s3_secret_access) == 1 && length(juju_integration.coordinator_to_s3_integrator) == 1
    error_message = "Expected the S3 integrator, credentials secret, secret access grant, and coordinator integration."
  }

  assert {
    condition     = output.app_names.tempo_s3_integrator == "tempo-s3-integrator" && juju_application.s3_integrator[0].config["bucket"] == "tempo"
    error_message = "Expected the existing default S3 integrator app name and bucket to be preserved."
  }

  assert {
    condition = toset([
      for app in juju_integration.coordinator_to_s3_integrator[0].application : "${app.name}:${app.endpoint}"
    ]) == toset(["tempo:s3", "tempo-s3-integrator:s3-credentials"])
    error_message = "The S3 integrator must relate to the coordinator's exposed S3 endpoint."
  }
}
