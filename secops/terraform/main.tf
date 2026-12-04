# 기존 네임스페이스(ticketing, data)는 infra/ 가 만들었다. 여기서는 data source 로 '참조만' 하고
# terraform destroy 가 네임스페이스를 지우지 않도록 리소스로 선언하지 않는다.
module "dev" {
  source    = "./modules/ns-guardrails"
  providers = { kubernetes = kubernetes.dev }

  cluster       = "dev"
  quotas        = var.quotas["dev"]
  container_max = { cpu = "2", memory = "4Gi" }
}

module "prod" {
  source    = "./modules/ns-guardrails"
  providers = { kubernetes = kubernetes.prod }

  cluster       = "prod"
  quotas        = var.quotas["prod"]
  container_max = { cpu = "2", memory = "4Gi" }
}
