output "app_name" {
  value = juju_application.tempo_worker.name
}

output "units" {
  value       = juju_application.tempo_worker.units
  description = "Number of units for the worker application"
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