output "guardrails" {
  description = "클러스터/네임스페이스별로 생성된 가드레일 리소스 이름"
  value = {
    dev  = module.dev.summary
    prod = module.prod.summary
  }
}
