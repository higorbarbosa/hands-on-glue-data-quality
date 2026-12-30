#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export AWS_DEFAULT_REGION=us-east-1 AWS_REGION=us-east-1 AWS_PAGER=""
: "${B:?Export the name of your private lab bucket first}"
A=$(aws sts get-caller-identity --query Account --output text)
R="arn:aws:iam::$A:role/DataGuard"
case "$1" in
  rules)
    aws glue create-data-quality-ruleset --name DataGuard --target-table DatabaseName=dataguard,TableName=tickets --ruleset file://rules.dqdl
    ;;
  topic)
    aws sns create-topic --name DataGuard --query TopicArn --output text | cut -d: -f6
    ;;
  function)
    zip -q -j handler.zip lambda_function.py
    aws lambda create-function --function-name DataGuard --runtime python3.13 --handler lambda_function.lambda_handler --role "${R}Lambda" --zip-file fileb://handler.zip --timeout 45 --environment "Variables={BUCKET=$B}" --query '[FunctionName,Runtime,Handler,Timeout,State]' --output table
    aws lambda wait function-active-v2 --function-name DataGuard
    ;;
  flow)
    sed "s/ACCOUNT_ID/$A/g" workflow.json > local.json
    aws stepfunctions create-state-machine --name DataGuard --type STANDARD --role-arn "${R}Flow" --definition file://local.json --query creationDate
    ;;
  *) echo 'Choose rules, topic, function or flow'; exit 1 ;;
esac
