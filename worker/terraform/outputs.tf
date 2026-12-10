output "app_name" {
  value = juju_application.tempo_worker.name
}

output "units" {
  value       = juju_application.tempo_worker.units
  description = "Number of units for the worker application"
}

output "config" {
  value       = juju_application.tempo_worker.config
  description = "Configuration applied to the worker application"
}

output "storage_directives" {
  value       = juju_application.tempo_worker.storage_directives
  description = "Storage directives applied to the worker application"
}

output "provides" {
  value = {
  }
}

output "requires" {
  value = {
    tempo_cluster = "tempo-cluster"
  }
}