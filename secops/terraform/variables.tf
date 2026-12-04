variable "kubeconfig_dir" {
  description = "kubeconfig 디렉토리 (dev.yaml / prod.yaml). 기본값은 이 모듈 기준 상대경로."
  type        = string
  default     = "../../infra/cluster/kubeconfig"
}

# 클러스터별 쿼터. 산출 근거는 secops/README.md 의 '쿼터 산정' 표 (kubectl 실측 requests/limits + HPA max + 노드 80% 규칙).
variable "quotas" {
  description = "클러스터 -> 네임스페이스 -> 쿼터 값"
  type = map(map(object({
    requests_cpu     = string
    requests_memory  = string
    limits_cpu       = string
    limits_memory    = string
    pods             = number
    pvcs             = number
    requests_storage = string
  })))
  default = {
    dev = {
      ticketing = {
        requests_cpu     = "3"
        requests_memory  = "6Gi"
        limits_cpu       = "12"
        limits_memory    = "12Gi"
        pods             = 20
        pvcs             = 0
        requests_storage = "0"
      }
      data = {
        requests_cpu     = "2"
        requests_memory  = "5Gi"
        limits_cpu       = "9"
        limits_memory    = "8Gi"
        pods             = 25
        pvcs             = 10
        requests_storage = "60Gi"
      }
    }
    prod = {
      ticketing = {
        requests_cpu     = "10"
        requests_memory  = "16Gi"
        limits_cpu       = "40"
        limits_memory    = "28Gi"
        pods             = 60
        pvcs             = 0
        requests_storage = "0"
      }
      data = {
        requests_cpu     = "6"
        requests_memory  = "14Gi"
        limits_cpu       = "24"
        limits_memory    = "24Gi"
        pods             = 40
        pvcs             = 20
        requests_storage = "200Gi"
      }
    }
  }
}
