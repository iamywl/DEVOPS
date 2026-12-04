variable "cluster" {
  type = string
}

variable "quotas" {
  description = "네임스페이스명 -> 쿼터"
  type = map(object({
    requests_cpu     = string
    requests_memory  = string
    limits_cpu       = string
    limits_memory    = string
    pods             = number
    pvcs             = number
    requests_storage = string
  }))
}

variable "container_max" {
  description = "LimitRange 컨테이너 상한 (현행 최대: PG/Kafka limits 2 CPU / 2Gi)"
  type        = object({ cpu = string, memory = string })
}

variable "viewer_group" {
  description = "읽기 전용 Role 에 바인딩할 RBAC Group 이름 접두사 (실제 사용자/그룹 매핑은 IdP·kubeconfig 쪽 책임)"
  type        = string
  default     = "devops"
}
