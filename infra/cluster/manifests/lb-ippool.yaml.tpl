# Template: scripts/04-cilium.sh substitutes __CLUSTER__/__POOL_START__/__POOL_STOP__
# from networks.conf. cilium.io/v2 is the GA/storage version in Cilium 1.20.
apiVersion: cilium.io/v2
kind: CiliumLoadBalancerIPPool
metadata:
  name: __CLUSTER__-pool
spec:
  blocks:
    - start: "__POOL_START__"
      stop: "__POOL_STOP__"
