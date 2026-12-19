#!/usr/bin/env bash
# A thirty-second tour: rules reject busywork, audit prices the rest.
set -euo pipefail
DIR=$(mktemp -d)
trap 'rm -rf "$DIR"' EXIT
qo --org "$DIR/org.json" init
qo --org "$DIR/org.json" propose "把每日站会换成摘要" --summary "改成异步读 digest，只有阻塞才开 15 分钟会" --days 0.0001
qo --org "$DIR/org.json" meeting request "每日站会" --decision "今天谁被阻塞" --artifact "阻塞清单" \
  --attendees alice,bob,carol --minutes 15 --recurring
qo --org "$DIR/org.json" work add "写周报" --outcome "大家看到进展" --metric "没人问" --owner alice || true
OBJ=$(qo --org "$DIR/org.json" objective add "降低沟通成本" --hypothesis "异步 digest 替代站会" --metric "会议成本月降 40%" --owner ceo --weeks 4 | awk '{print $1}')
qo --org "$DIR/org.json" work add "修复登录超时" --outcome "登录 P95 8s→2s" --metric "P95 < 2s" --owner alice --days 3 --objective "$OBJ"
qo --org "$DIR/org.json" decide
qo --org "$DIR/org.json" strategy
qo --org "$DIR/org.json" digest
qo --org "$DIR/org.json" audit --hourly 300
