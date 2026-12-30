#!/usr/bin/env bash
set -euo pipefail
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
case "$1" in valid|null|duplicate|invalid) ;; *) exit 1;; esac
A=$(aws sts get-caller-identity --query Account --output text)
machine="arn:aws:states:us-east-1:$A:stateMachine:DataGuard"
case "${2:-start}" in
start)
  aws stepfunctions start-execution --state-machine-arn "$machine" --name "$1" --input "{\"batch\":\"$1\"}" --query startDate
  ;;
status)
  aws stepfunctions describe-execution --execution-arn "arn:aws:states:us-east-1:$A:execution:DataGuard:$1" --query '[name,status,output,error]' --output text
  ;;
esac
