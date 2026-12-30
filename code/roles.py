"""Optional administrator step for a dedicated us-east-1 sandbox."""
import boto3
import json
import os
import sys

bucket = os.environ["B"]
if not bucket.startswith("dataguard-"):
    sys.exit("Choose the lab bucket")
iam = boto3.client("iam")
account = boto3.client("sts").get_caller_identity()["Account"]
s3 = "arn:aws:s3:::" + bucket


def arn(service, resource):
    return f"arn:aws:{service}:us-east-1:{account}:{resource}"


def allow(actions, resource="*"):
    statement = dict(Effect="Allow", Action=actions.split(), Resource=resource)
    if actions.startswith("s3:"):
        statement["Condition"] = {"StringEquals": {"s3:ResourceAccount": account}}
    return statement


def policy(*statements):
    return json.dumps(dict(Version="2012-10-17", Statement=list(statements)))


def create(name, service, *statements):
    trust = dict(Effect="Allow", Principal={"Service": service + ".amazonaws.com"},
                 Action="sts:AssumeRole")
    iam.create_role(RoleName=name, AssumeRolePolicyDocument=policy(trust))
    iam.put_role_policy(RoleName=name, PolicyName="DataGuard",
                        PolicyDocument=policy(*statements))
    print(name, "ready")


logs = allow("logs:CreateLogGroup logs:CreateLogStream logs:PutLogEvents",
             [arn("logs", "log-group:" + x + "*") for x in ["/aws-glue/", "/aws/lambda/DataGuard"]])
catalog = [arn("glue", path) for path in ["catalog", "database/dataguard",
           "table/dataguard/*", "crawler/DataGuard", "dataQualityRuleset/DataGuard"]]

if __name__ == "__main__":
    create("DataGuardGlue", "glue", logs,
           allow("s3:GetBucketLocation s3:ListBucket", s3),
           allow("s3:GetObject", s3 + "/incoming/*"),
           allow("glue:GetDatabase glue:GetTable glue:GetTables glue:GetPartitions glue:GetPartition "
                 "glue:BatchGetPartition glue:CreateTable glue:UpdateTable glue:BatchCreatePartition "
                 "glue:CreatePartition glue:UpdatePartition glue:GetDataQualityRuleset", catalog),
           allow("cloudwatch:PutMetricData glue:PublishDataQuality glue:GetDataQualityRulesetEvaluationRun"))
    create("DataGuardLambda", "lambda", logs,
           allow("s3:GetObject", s3 + "/incoming/*"),
           allow("s3:PutObject", [s3 + "/trusted/*", s3 + "/quarantine/*"]),
           allow("iam:PassRole", f"arn:aws:iam::{account}:role/DataGuardGlue"),
           allow("glue:StartDataQualityRulesetEvaluationRun glue:GetDataQualityRulesetEvaluationRun "
                 "glue:GetDataQualityResult glue:GetDataQualityRuleset glue:GetTable glue:GetDatabase"),
           allow("sns:Publish", arn("sns", "DataGuard")))
    create("DataGuardFlow", "states", allow("lambda:InvokeFunction", arn("lambda", "function:DataGuard")))
