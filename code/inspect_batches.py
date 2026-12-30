"""Read-only check of the four named executions and actual DQDL results."""
import boto3
import json

sf = boto3.client("stepfunctions", region_name="us-east-1")
glue = boto3.client("glue", region_name="us-east-1")
account = boto3.client("sts").get_caller_identity()["Account"]
prefix = f"arn:aws:states:us-east-1:{account}:execution:DataGuard:"

for batch in ("valid", "null", "duplicate", "invalid"):
    arn = prefix + batch
    execution = sf.describe_execution(executionArn=arn)
    print(batch, execution["status"])
    if execution["status"] != "SUCCEEDED":
        continue
    output = json.loads(execution["output"])
    history = sf.get_execution_history(executionArn=arn, maxResults=12)
    task = next(e for e in history["events"] if e["type"] == "TaskStateExited")
    run = json.loads(task["stateExitedEventDetails"]["output"])["run"]
    job = glue.get_data_quality_ruleset_evaluation_run(RunId=run)
    result = glue.get_data_quality_result(ResultId=job["ResultIds"][0])
    rules = result["RuleResults"]
    print(" ", output["key"], "|", job["ExecutionTime"], "s",
          "| passed", sum(r["Result"] == "PASS" for r in rules), "/", len(rules))
    for rule in rules:
        if rule["Result"] != "PASS" or "RowCount" in rule.get("EvaluatedRule",""):
            print(" ", rule["Result"], rule["Name"], rule.get("EvaluatedRule"), rule.get("EvaluatedMetrics"))
    if "message" in output:
        print("  SNS MessageId", output["message"])
