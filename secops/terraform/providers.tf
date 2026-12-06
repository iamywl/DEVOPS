# kubeconfig 는 macOS 호스트의 infra/cluster/kubeconfig/<cluster>.yaml (Git 제외).
# 경로만 변수로 받고 자격증명은 파일 안에만 존재한다.
provider "kubernetes" {
  alias       = "dev"
  config_path = "${var.kubeconfig_dir}/dev.yaml"
}

provider "kubernetes" {
  alias       = "prod"
  config_path = "${var.kubeconfig_dir}/prod.yaml"
}
