variable "base" {
  description = "The operating system on which to deploy. E.g. ubuntu@26.04. Check Charmhub for per-charm base support."
  default     = "ubuntu@26.04"
  type        = string
}

variable "model_uuid" {
  description = "Reference to an existing model resource or data source for the model to deploy to"
  type        = string
}

variable "channel" {
  description = "Channel that the applications are deployed from"
  type        = string

  validation {
    condition     = startswith(var.channel, "dev/")
    error_message = "The track of the channel must be 'dev/'. e.g. 'dev/edge'."
  }
}

variable "anti_affinity" {
  description = "Enable anti-affinity constraints"
  type        = bool
  default     = true
}

# -------------- # S3 object storage --------------

variable "s3_integrator_base" {
  description = "The operating system on which to deploy. E.g. ubuntu@26.04. Check Charmhub for per-charm base support."
  type        = string
  default     = "ubuntu@24.04"
}

variable "s3_integrator_channel" {
  description = "Channel that the s3-integrator application is deployed from"
  type        = string
  default     = "2/stable"
}

variable "s3_bucket" {
  description = "Bucket name"
  type        = string
  default     = "tempo"
}

variable "s3_access_key" {
  description = "S3 access-key credential. Set to null (along with s3_endpoint and s3_secret_key) to skip deploying the S3 integrator."
  type        = string
  default     = null
}

variable "s3_secret_key" {
  description = "S3 secret-key credential. Set to null (along with s3_endpoint and s3_access_key) to skip deploying the S3 integrator."
  type        = string
  sensitive   = true
  default     = null
}

variable "s3_endpoint" {
  description = "S3 endpoint. When null, the S3 integrator is not deployed and the caller must handle storage integration externally."
  type        = string
  default     = null

  validation {
    condition = (
      (var.s3_endpoint == null && var.s3_access_key == null && var.s3_secret_key == null) ||
      (var.s3_endpoint != null && var.s3_access_key != null && var.s3_secret_key != null)
    )
    error_message = "s3_endpoint, s3_access_key, and s3_secret_key must all be set or all be null."
  }
}

# -------------- # Workers --------------

variable "workers" {
  description = "Map of worker roles to deploy. Use either 'all' alone or the five required distributed roles: 'compactor', 'distributor', 'ingester', 'querier', and 'query-frontend'. 'metrics-generator' is optional in distributed mode and included by default. Each application is deployed with at least one unit."
  type = map(object({
    units              = optional(number, 1)
    config             = optional(map(string), {})
    constraints        = optional(string, "arch=amd64")
    storage_directives = optional(map(string), {})
    app_name           = optional(string)
  }))
  default = {
    compactor           = {}
    distributor         = {}
    ingester            = {}
    "metrics-generator" = {}
    querier             = {}
    "query-frontend"    = {}
  }

  validation {
    condition     = length(var.workers) >= 1
    error_message = "At least one worker role must be specified."
  }

  validation {
    condition     = alltrue([for role in keys(var.workers) : contains(["all", "compactor", "distributor", "ingester", "metrics-generator", "querier", "query-frontend"], role)])
    error_message = "Worker keys must be one of: all, compactor, distributor, ingester, metrics-generator, querier, query-frontend."
  }

  validation {
    condition     = !(contains(keys(var.workers), "all") && length(var.workers) > 1)
    error_message = "When using role 'all', no other worker roles may be specified."
  }

  validation {
    condition     = contains(keys(var.workers), "all") || alltrue([for role in ["compactor", "distributor", "ingester", "querier", "query-frontend"] : contains(keys(var.workers), role)])
    error_message = "Distributed workers must include compactor, distributor, ingester, querier, and query-frontend."
  }

  validation {
    condition     = alltrue([for worker in values(var.workers) : worker.units >= 1 && floor(worker.units) == worker.units])
    error_message = "The number of units for each worker must be a positive integer."
  }

  validation {
    condition = length(distinct(concat(
      [var.coordinator_name],
      [for role, worker in var.workers : coalesce(worker.app_name, "tempo-${role}")],
      var.s3_endpoint == null ? [] : [var.s3_integrator_name]
    ))) == length(var.workers) + (var.s3_endpoint == null ? 1 : 2)
    error_message = "Application names must be unique across the coordinator, workers, and S3 integrator (when deployed), including default worker names."
  }

  validation {
    condition     = alltrue([for worker in values(var.workers) : alltrue([for key in keys(worker.config) : !startswith(key, "role-")])])
    error_message = "Worker config must not set role-* options; worker role topology is controlled by var.workers."
  }

  validation {
    condition     = !(var.anti_affinity && anytrue([for worker in values(var.workers) : worker.constraints != "arch=amd64"]))
    error_message = "Setting both custom worker constraints and anti-affinity to true is not allowed."
  }
}

# -------------- # App Names --------------

variable "coordinator_name" {
  description = "Name of the Tempo coordinator app"
  type        = string
  default     = "tempo"
}

variable "s3_integrator_name" {
  description = "Name of the s3-integrator app"
  type        = string
  default     = "tempo-s3-integrator"
}

# -------------- # Configs --------------

variable "coordinator_config" {
  description = "Map of the coordinator configuration options"
  type        = map(string)
  default     = {}
}

variable "s3_integrator_config" {
  description = "Map of the s3-integrator configuration options"
  type        = map(string)
  default     = {}
}

# -------------- # Constraints --------------

# We use constraints to set AntiAffinity in K8s
# https://discourse.charmhub.io/t/pod-priority-and-affinity-in-juju-charms/4091/13?u=jose

# FIXME: Passing an empty constraints value to the Juju Terraform provider currently
# causes the operation to fail due to https://github.com/juju/terraform-provider-juju/issues/344
# Therefore, we set a default value of "arch=amd64" for all applications.

variable "coordinator_constraints" {
  description = "String listing constraints for the coordinator application"
  type        = string
  default     = "arch=amd64"

  validation {
    condition     = !(var.anti_affinity && var.coordinator_constraints != "arch=amd64")
    error_message = "Setting both custom charm constraints and anti-affinity to true is not allowed."
  }
}

variable "s3_integrator_constraints" {
  description = "String listing constraints for the s3-integrator application"
  type        = string
  default     = "arch=amd64"

  validation {
    condition     = !(var.anti_affinity && var.s3_integrator_constraints != "arch=amd64")
    error_message = "Setting both custom charm constraints and anti-affinity to true is not allowed."
  }
}

# -------------- # Resources --------------

variable "coordinator_resources" {
  description = "The coordinator application's resources i.e., a resource revision number from CharmHub or a custom OCI image resource"
  type        = map(string)
  default     = {}
}

variable "worker_resources" {
  description = "The worker application's resources i.e., a resource revision number from CharmHub or a custom OCI image resource"
  type        = map(string)
  default     = {}
}

# -------------- # Revisions --------------

variable "coordinator_revision" {
  description = "Revision number of the coordinator application"
  type        = number
  default     = null
}

variable "worker_revision" {
  description = "Revision number of the worker application"
  type        = number
  default     = null
}

variable "s3_integrator_revision" {
  description = "Revision number of the s3-integrator application"
  type        = number
  default     = null
}

# -------------- # Storage directives --------------

variable "coordinator_storage_directives" {
  description = "Map of storage used by the coordinator application, which defaults to 1 GB, allocated by Juju"
  type        = map(string)
  default     = {}
}

variable "s3_integrator_storage_directives" {
  description = "Map of storage used by the s3-integrator application, which defaults to 1 GB, allocated by Juju"
  type        = map(string)
  default     = {}
}

# -------------- # Units Per App --------------

variable "coordinator_units" {
  description = "Number of Tempo coordinator units"
  type        = number
  default     = 1
  validation {
    condition     = var.coordinator_units >= 1 && floor(var.coordinator_units) == var.coordinator_units
    error_message = "The number of units must be a positive integer."
  }
}

variable "s3_integrator_units" {
  description = "Number of S3 integrator units"
  type        = number
  default     = 1
  validation {
    condition     = var.s3_integrator_units >= 1 && floor(var.s3_integrator_units) == var.s3_integrator_units
    error_message = "The number of units must be a positive integer."
  }
}
