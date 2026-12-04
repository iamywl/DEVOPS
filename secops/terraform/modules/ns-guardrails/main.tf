data "kubernetes_namespace_v1" "ns" {
  for_each = var.quotas
  metadata {
    name = each.key
  }
}

locals {
  common_labels = {
    "app.kubernetes.io/part-of"    = "ticketing"
    "app.kubernetes.io/component"  = "guardrail"
    "app.kubernetes.io/managed-by" = "terraform"
  }
}

# ---------------------------------------------------------------- ResourceQuota
resource "kubernetes_resource_quota_v1" "this" {
  for_each = var.quotas
  metadata {
    name      = "${each.key}-quota"
    namespace = data.kubernetes_namespace_v1.ns[each.key].metadata[0].name
    labels    = merge(local.common_labels, { "app.kubernetes.io/name" = "${each.key}-quota" })
  }
  spec {
    hard = merge(
      {
        "requests.cpu"    = each.value.requests_cpu
        "requests.memory" = each.value.requests_memory
        "limits.cpu"      = each.value.limits_cpu
        "limits.memory"   = each.value.limits_memory
        "pods"            = tostring(each.value.pods)
      },
      each.value.pvcs > 0 ? {
        "persistentvolumeclaims" = tostring(each.value.pvcs)
        "requests.storage"       = each.value.requests_storage
      } : {}
    )
  }
}

# ---------------------------------------------------------------- LimitRange
# default/defaultRequest 는 '명시 안 한 컨테이너'(오퍼레이터가 만든 Job 등)가 Quota 에 막히지 않게 하는 안전망이다.
# 현재 모든 파드가 requests/limits 를 명시하므로 기존 워크로드에는 영향이 없다.
resource "kubernetes_limit_range_v1" "this" {
  for_each = var.quotas
  metadata {
    name      = "${each.key}-limits"
    namespace = data.kubernetes_namespace_v1.ns[each.key].metadata[0].name
    labels    = merge(local.common_labels, { "app.kubernetes.io/name" = "${each.key}-limits" })
  }
  spec {
    limit {
      type = "Container"
      default = {
        cpu    = "500m"
        memory = "512Mi"
      }
      default_request = {
        cpu    = "50m"
        memory = "64Mi"
      }
      max = {
        cpu    = var.container_max.cpu
        memory = var.container_max.memory
      }
    }
  }
}

# ---------------------------------------------------------------- RBAC (최소 권한)
# viewer  : 워크로드 상태 읽기 전용. secrets / pods/exec / pods/portforward 없음.
# deployer: 앱 리소스 갱신(CI/CD, ArgoCD 용). secrets 접근 없음, RBAC 리소스 변경 없음, 삭제는 앱 리소스에 한정.
resource "kubernetes_role_v1" "viewer" {
  for_each = var.quotas
  metadata {
    name      = "${each.key}-viewer"
    namespace = data.kubernetes_namespace_v1.ns[each.key].metadata[0].name
    labels    = merge(local.common_labels, { "app.kubernetes.io/name" = "${each.key}-viewer" })
  }
  rule {
    api_groups = [""]
    resources  = ["pods", "pods/log", "services", "endpoints", "configmaps", "events", "persistentvolumeclaims", "serviceaccounts", "resourcequotas", "limitranges"]
    verbs      = ["get", "list", "watch"]
  }
  rule {
    api_groups = ["apps"]
    resources  = ["deployments", "replicasets", "statefulsets"]
    verbs      = ["get", "list", "watch"]
  }
  rule {
    api_groups = ["autoscaling", "policy", "batch"]
    resources  = ["horizontalpodautoscalers", "poddisruptionbudgets", "jobs", "cronjobs"]
    verbs      = ["get", "list", "watch"]
  }
  rule {
    api_groups = ["networking.k8s.io", "cilium.io"]
    resources  = ["networkpolicies", "ciliumnetworkpolicies"]
    verbs      = ["get", "list", "watch"]
  }
}

resource "kubernetes_role_v1" "deployer" {
  for_each = var.quotas
  metadata {
    name      = "${each.key}-deployer"
    namespace = data.kubernetes_namespace_v1.ns[each.key].metadata[0].name
    labels    = merge(local.common_labels, { "app.kubernetes.io/name" = "${each.key}-deployer" })
  }
  rule {
    api_groups = [""]
    resources  = ["services", "configmaps", "serviceaccounts"]
    verbs      = ["get", "list", "watch", "create", "update", "patch", "delete"]
  }
  rule {
    api_groups = [""]
    resources  = ["pods", "pods/log", "events"]
    verbs      = ["get", "list", "watch"]
  }
  rule {
    api_groups = ["apps"]
    resources  = ["deployments", "statefulsets"]
    verbs      = ["get", "list", "watch", "create", "update", "patch", "delete"]
  }
  rule {
    api_groups = ["apps"]
    resources  = ["replicasets"]
    verbs      = ["get", "list", "watch"]
  }
  rule {
    api_groups = ["autoscaling", "policy"]
    resources  = ["horizontalpodautoscalers", "poddisruptionbudgets"]
    verbs      = ["get", "list", "watch", "create", "update", "patch", "delete"]
  }
}

resource "kubernetes_role_binding_v1" "viewer" {
  for_each = var.quotas
  metadata {
    name      = "${each.key}-viewer"
    namespace = data.kubernetes_namespace_v1.ns[each.key].metadata[0].name
    labels    = merge(local.common_labels, { "app.kubernetes.io/name" = "${each.key}-viewer" })
  }
  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Role"
    name      = kubernetes_role_v1.viewer[each.key].metadata[0].name
  }
  subject {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Group"
    name      = "${var.viewer_group}:${each.key}-viewers"
  }
}

resource "kubernetes_role_binding_v1" "deployer" {
  for_each = var.quotas
  metadata {
    name      = "${each.key}-deployer"
    namespace = data.kubernetes_namespace_v1.ns[each.key].metadata[0].name
    labels    = merge(local.common_labels, { "app.kubernetes.io/name" = "${each.key}-deployer" })
  }
  role_ref {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Role"
    name      = kubernetes_role_v1.deployer[each.key].metadata[0].name
  }
  subject {
    api_group = "rbac.authorization.k8s.io"
    kind      = "Group"
    name      = "${var.viewer_group}:${each.key}-deployers"
  }
}
