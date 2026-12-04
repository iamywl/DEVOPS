#!/bin/sh
# Creates the contract topics (docs/platform-contract.md section 5) with dev sizing: 3 partitions / RF 1,
# retry + dlq topics 1 partition. Idempotent (--if-not-exists). The broker has auto topic creation disabled.
set -eu
BS="${KAFKA_BOOTSTRAP:-kafka:9092}"
K=/opt/kafka/bin/kafka-topics.sh
for t in order.created order.paid payment.failed inventory.released ledger.posted; do
  $K --bootstrap-server "$BS" --create --if-not-exists --topic "$t" --partitions 3 --replication-factor 1
done
for t in order.paid payment.failed ledger.posted; do
  $K --bootstrap-server "$BS" --create --if-not-exists --topic "$t.retry" --partitions 1 --replication-factor 1
  $K --bootstrap-server "$BS" --create --if-not-exists --topic "$t.dlq"   --partitions 1 --replication-factor 1
done
for t in order.created inventory.released; do
  $K --bootstrap-server "$BS" --create --if-not-exists --topic "$t.dlq" --partitions 1 --replication-factor 1
done
$K --bootstrap-server "$BS" --list
