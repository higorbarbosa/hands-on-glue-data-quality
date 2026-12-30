#!/usr/bin/env bash
set -euo pipefail
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
[[ "$B" == dataguard-* && "$1" == "$B" ]] || exit 1
A=$(aws sts get-caller-identity --query Account --output text)
machine="arn:aws:states:us-east-1:$A:stateMachine:DataGuard"
[[ $(aws stepfunctions list-executions --state-machine-arn "$machine" --status-filter RUNNING --query 'length(executions)') == 0 ]] || exit 1
aws stepfunctions delete-state-machine --state-machine-arn "$machine"
aws lambda delete-function --function-name DataGuard
aws logs delete-log-group --log-group-name /aws/lambda/DataGuard
aws sns delete-topic --topic-arn "arn:aws:sns:us-east-1:$A:DataGuard"
echo "Workflow deletion requested. Lambda, logs and topic removed."
aws glue delete-data-quality-ruleset --name DataGuard
aws glue delete-crawler --name DataGuard
aws glue delete-table --database-name dataguard --name tickets
aws glue delete-database --name dataguard
echo "Rules, crawler and catalog entries removed."
for s in valid null invalid duplicate; do
  aws s3 rm "s3://$B/incoming/tickets/batch=$s/dataset-$s.csv"
  dest=quarantine
  if [ "$s" = valid ]; then dest=trusted; fi
  aws s3 rm "s3://$B/$dest/dataset-$s.csv"
done
aws s3 rb "s3://$B"
