"""One file per immutable batch. Step Functions controls polling and routing."""
import os
import boto3

glue = boto3.client("glue")
s3 = boto3.client("s3")
bucket = os.environ["BUCKET"]


def lambda_handler(event, context):
    batch = event["batch"]
    if batch not in ("valid", "null", "duplicate", "invalid"):
        raise ValueError("Unknown sample")
    account = context.invoked_function_arn.split(":")[4]
    key = f"incoming/tickets/batch={batch}/dataset-{batch}.csv"
    if event["action"] == "start":
        source = {"DatabaseName": "dataguard", "TableName": "tickets",
                  "AdditionalOptions": {"pushDownPredicate": f"batch='{batch}'"}}
        run = glue.start_data_quality_ruleset_evaluation_run(
            DataSource={"GlueTable": source}, RulesetNames=["DataGuard"],
            Role=f"arn:aws:iam::{account}:role/DataGuardGlue",
            NumberOfWorkers=2, Timeout=8)
        return {"batch": batch, "run": run["RunId"]}
    job = glue.get_data_quality_ruleset_evaluation_run(RunId=event["run"])
    if job["Status"] in ("STARTING", "RUNNING", "WAITING"):
        return {"status": "WAIT"}
    if job["Status"] != "SUCCEEDED":
        raise RuntimeError(job.get("ErrorString") or job["Status"])
    result = glue.get_data_quality_result(ResultId=job["ResultIds"][0])
    rules = result["RuleResults"]
    if len(rules) != 7 or any(r["Result"] not in ("PASS", "FAIL") for r in rules):
        raise RuntimeError("Incomplete evaluation")
    failed = [r["Name"] for r in rules if r["Result"] == "FAIL"]
    route = "quarantine" if failed else "trusted"
    report = dict(status=route, batch=batch, failed=failed, score=result["Score"])
    if event["action"] == "check":
        return report
    if event["action"] != route:
        raise ValueError("Unexpected destination")
    dest = f"{route}/dataset-{batch}.csv"
    s3.copy_object(Bucket=bucket, Key=dest, CopySource={"Bucket": bucket, "Key": key})
    if failed:
        sns = boto3.client("sns")
        report["message"] = sns.publish(
            TopicArn=f"arn:aws:sns:us-east-1:{account}:DataGuard",
            Subject="DataGuard review", Message=f"{dest} failed {failed}")["MessageId"]
    return dict(report, key=dest)
