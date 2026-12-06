output "summary" {
  value = {
    for ns, _ in var.quotas : ns => {
      quota       = kubernetes_resource_quota_v1.this[ns].metadata[0].name
      limit_range = kubernetes_limit_range_v1.this[ns].metadata[0].name
      roles       = [kubernetes_role_v1.viewer[ns].metadata[0].name, kubernetes_role_v1.deployer[ns].metadata[0].name]
    }
  }
}
