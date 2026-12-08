# Terraform module for Tempo solution

This module deploys Tempo using the [Juju Terraform provider](https://registry.terraform.io/providers/juju/juju/latest/docs).
It supports [microservices mode](https://grafana.com/docs/tempo/latest/setup/deployment/#microservices-mode) and
monolithic mode. Both require S3-compatible object storage. The optional `s3-integrator` provides credentials for
existing storage; it does not deploy object storage.

<!-- BEGIN_TF_DOCS -->
## Requirements

| Name | Version |
| ---- | ------- |
| <a name="requirement_terraform"></a> [terraform](#requirement\_terraform) | >= 1.9 |
| <a name="requirement_juju"></a> [juju](#requirement\_juju) | >= 1.0 |

## Providers

| Name | Version |
| ---- | ------- |
| <a name="provider_juju"></a> [juju](#provider\_juju) | >= 1.0 |

## Modules

| Name | Source | Version |
| ---- | ------ | ------- |
| <a name="module_tempo_coordinator"></a> [tempo\_coordinator](#module\_tempo\_coordinator) | ../coordinator/terraform | n/a |
| <a name="module_tempo_worker"></a> [tempo\_worker](#module\_tempo\_worker) | ../worker/terraform | n/a |

## Inputs

| Name | Description | Type | Default | Required |
| ---- | ----------- | ---- | ------- | :------: |
| <a name="input_anti_affinity"></a> [anti\_affinity](#input\_anti\_affinity) | Enable anti-affinity constraints | `bool` | `true` | no |
| <a name="input_base"></a> [base](#input\_base) | The operating system on which to deploy. E.g. ubuntu@26.04. Check Charmhub for per-charm base support. | `string` | `"ubuntu@26.04"` | no |
| <a name="input_channel"></a> [channel](#input\_channel) | Channel that the applications are deployed from | `string` | n/a | yes |
| <a name="input_coordinator_config"></a> [coordinator\_config](#input\_coordinator\_config) | Map of the coordinator configuration options | `map(string)` | `{}` | no |
| <a name="input_coordinator_constraints"></a> [coordinator\_constraints](#input\_coordinator\_constraints) | String listing constraints for the coordinator application | `string` | `"arch=amd64"` | no |
| <a name="input_coordinator_name"></a> [coordinator\_name](#input\_coordinator\_name) | Name of the Tempo coordinator app | `string` | `"tempo"` | no |
| <a name="input_coordinator_resources"></a> [coordinator\_resources](#input\_coordinator\_resources) | The coordinator application's resources i.e., a resource revision number from CharmHub or a custom OCI image resource | `map(string)` | `{}` | no |
| <a name="input_coordinator_revision"></a> [coordinator\_revision](#input\_coordinator\_revision) | Revision number of the coordinator application | `number` | `null` | no |
| <a name="input_coordinator_storage_directives"></a> [coordinator\_storage\_directives](#input\_coordinator\_storage\_directives) | Map of storage used by the coordinator application, which defaults to 1 GB, allocated by Juju | `map(string)` | `{}` | no |
| <a name="input_coordinator_units"></a> [coordinator\_units](#input\_coordinator\_units) | Number of Tempo coordinator units | `number` | `1` | no |
| <a name="input_model_uuid"></a> [model\_uuid](#input\_model\_uuid) | Reference to an existing model resource or data source for the model to deploy to | `string` | n/a | yes |
| <a name="input_s3_access_key"></a> [s3\_access\_key](#input\_s3\_access\_key) | S3 access-key credential. Set to null (along with s3\_endpoint and s3\_secret\_key) to skip deploying the S3 integrator. | `string` | `null` | no |
| <a name="input_s3_bucket"></a> [s3\_bucket](#input\_s3\_bucket) | Bucket name | `string` | `"tempo"` | no |
| <a name="input_s3_endpoint"></a> [s3\_endpoint](#input\_s3\_endpoint) | S3 endpoint. When null, the S3 integrator is not deployed and the caller must handle storage integration externally. | `string` | `null` | no |
| <a name="input_s3_integrator_base"></a> [s3\_integrator\_base](#input\_s3\_integrator\_base) | The operating system on which to deploy. E.g. ubuntu@26.04. Check Charmhub for per-charm base support. | `string` | `"ubuntu@24.04"` | no |
| <a name="input_s3_integrator_channel"></a> [s3\_integrator\_channel](#input\_s3\_integrator\_channel) | Channel that the s3-integrator application is deployed from | `string` | `"2/stable"` | no |
| <a name="input_s3_integrator_config"></a> [s3\_integrator\_config](#input\_s3\_integrator\_config) | Map of the s3-integrator configuration options | `map(string)` | `{}` | no |
| <a name="input_s3_integrator_constraints"></a> [s3\_integrator\_constraints](#input\_s3\_integrator\_constraints) | String listing constraints for the s3-integrator application | `string` | `"arch=amd64"` | no |
| <a name="input_s3_integrator_name"></a> [s3\_integrator\_name](#input\_s3\_integrator\_name) | Name of the s3-integrator app | `string` | `"tempo-s3-integrator"` | no |
| <a name="input_s3_integrator_revision"></a> [s3\_integrator\_revision](#input\_s3\_integrator\_revision) | Revision number of the s3-integrator application | `number` | `null` | no |
| <a name="input_s3_integrator_storage_directives"></a> [s3\_integrator\_storage\_directives](#input\_s3\_integrator\_storage\_directives) | Map of storage used by the s3-integrator application, which defaults to 1 GB, allocated by Juju | `map(string)` | `{}` | no |
| <a name="input_s3_integrator_units"></a> [s3\_integrator\_units](#input\_s3\_integrator\_units) | Number of S3 integrator units | `number` | `1` | no |
| <a name="input_s3_secret_key"></a> [s3\_secret\_key](#input\_s3\_secret\_key) | S3 secret-key credential. Set to null (along with s3\_endpoint and s3\_access\_key) to skip deploying the S3 integrator. | `string` | `null` | no |
| <a name="input_worker_resources"></a> [worker\_resources](#input\_worker\_resources) | The worker application's resources i.e., a resource revision number from CharmHub or a custom OCI image resource | `map(string)` | `{}` | no |
| <a name="input_worker_revision"></a> [worker\_revision](#input\_worker\_revision) | Revision number of the worker application | `number` | `null` | no |
| <a name="input_workers"></a> [workers](#input\_workers) | Map of worker roles to deploy. Use either 'all' alone or the five required distributed roles: 'compactor', 'distributor', 'ingester', 'querier', and 'query-frontend'. 'metrics-generator' is optional in distributed mode and included by default. Each application is deployed with at least one unit. | <pre>map(object({<br/>    units              = optional(number, 1)<br/>    config             = optional(map(string), {})<br/>    constraints        = optional(string, "arch=amd64")<br/>    storage_directives = optional(map(string), {})<br/>    app_name           = optional(string)<br/>  }))</pre> | <pre>{<br/>  "compactor": {},<br/>  "distributor": {},<br/>  "ingester": {},<br/>  "metrics-generator": {},<br/>  "querier": {},<br/>  "query-frontend": {}<br/>}</pre> | no |

## Outputs

| Name | Description |
| ---- | ----------- |
| <a name="output_app_names"></a> [app\_names](#output\_app\_names) | All application names which make up this product module |
| <a name="output_provides"></a> [provides](#output\_provides) | All Juju integration endpoints where the charm is the provider |
| <a name="output_requires"></a> [requires](#output\_requires) | All Juju integration endpoints where the charm is the requirer |
<!-- END_TF_DOCS -->

## Usage

The examples use `juju_model.cos.uuid` to reference a Juju model managed by the caller. Set `channel` to a supported
`dev/` channel for both Tempo charms.

### Microservices deployment (default)

By default, Tempo deploys one worker application with one unit for each of six roles: `compactor`, `distributor`,
`ingester`, `metrics-generator`, `querier`, and `query-frontend`. To customize unit counts or omit the optional
`metrics-generator`, set `workers` explicitly and include all five required roles:

```hcl
module "tempo" {
  source     = "git::https://github.com/canonical/tempo-operators//terraform"
  model_uuid = juju_model.cos.uuid
  channel    = "dev/edge"

  workers = {
    compactor        = {}
    distributor      = {}
    ingester         = { units = 3 }
    querier          = { units = 2 }
    "query-frontend" = {}
  }

  s3_endpoint   = var.s3_endpoint
  s3_access_key = var.s3_access_key
  s3_secret_key = var.s3_secret_key
}
```

The S3 inputs in this example come from the caller. Supply all three to let this module deploy and configure an
`s3-integrator` for an existing bucket. The default bucket is `tempo`. Terraform must know `s3_endpoint` at plan time to
decide whether to deploy the integrator.

See [Tempo worker roles](https://discourse.charmhub.io/t/tempo-worker-roles/15484) for recommended unit counts. To generate
metrics from traces, integrate a Prometheus-compatible remote-write endpoint with the coordinator's `send-remote-write`
endpoint.

### Monolithic deployment

For one worker application running Tempo's scalable single binary, set `workers` to `all` alone. You can scale the
application by changing its unit count:

```hcl
workers = {
  all = { units = 3 }
}
```

Each worker application needs a positive integer unit count. The module sets the charm's `role-*` options based on the
keys in `workers`; do not set those options in a worker's `config`.

### External storage integration

Leave `s3_endpoint`, `s3_access_key`, and `s3_secret_key` unset to skip the module-managed integrator. Tempo still needs
an S3 relation to function. Integrate the coordinator with a separately managed S3 credentials provider. For a provider
in the same model, use a `juju_integration` like this. The example assumes an existing
[SeaweedFS](https://github.com/sed-i/seaweedfs-k8s-operator) application as a test provider only; the module does not
deploy it.

```hcl
module "tempo" {
  source     = "git::https://github.com/canonical/tempo-operators//terraform"
  model_uuid = juju_model.cos.uuid
  channel    = "dev/edge"

  workers = {
    all = {}
  }
}

resource "juju_integration" "tempo_storage" {
  model_uuid = juju_model.cos.uuid

  application {
    name     = "seaweedfs"
    endpoint = "s3-credentials"
  }

  application {
    name     = module.tempo.app_names.tempo_coordinator
    endpoint = module.tempo.requires.s3
  }
}
```

Alternatively, integrate the applications manually in Juju after deploying the module:

- **Same model:** Integrate the storage provider's `s3-credentials` endpoint with the coordinator's `s3` endpoint in that
  model.
- **Different models on the same controller:** Offer the provider's `s3-credentials` endpoint from its model. Consume the
  offer in the Tempo model, then integrate the consumed application's endpoint with the coordinator's `s3` endpoint.

Verify the relation with `juju status --relations` in the Tempo model.

## Upgrading from per-role inputs

Use Terraform 1.9 or newer. Replace any `<role>_name`, `<role>_units`, `<role>_config`, and
`<role>_worker_storage_directives` inputs with `app_name`, `units`, `config`, and `storage_directives` under that role in
`workers`. If you set `worker_constraints`, copy it to `constraints` on each worker entry. Use hyphens in role names
(`query-frontend` and `metrics-generator`), even though `app_names` still uses underscores in its output keys.

Keep the same roles, app names, and S3 inputs if you want to keep the existing applications and integrations. Terraform
moves their state to the new addresses. Review `terraform plan` before applying, especially if you are changing topology
or switching to externally managed storage, since those changes can remove existing resources.
