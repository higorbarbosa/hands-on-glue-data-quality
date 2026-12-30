"""Repair only the four expected columns of the dedicated sample table."""
import boto3
import os

glue = boto3.client("glue", region_name="us-east-1")
table = glue.get_table(DatabaseName="dataguard", Name="tickets")["Table"]
expected = ["ticket_id", "category", "question", "answer"]
sd = table["StorageDescriptor"]
if sd["Location"].rstrip("/") != "s3://" + os.environ["B"] + "/incoming/tickets":
    raise ValueError("Check bucket and table location")
if [x["Name"] for x in table["PartitionKeys"]] != ["batch"]:
    raise ValueError("Expected the batch partition")
names = [x["Name"] for x in sd["Columns"]]
print("Crawler:", names)
if names not in (expected, ["col0", "col1", "col2", "col3"]):
    raise ValueError("Inspect the source CSV before changing the table")
sd["Columns"] = [{"Name": x, "Type": "string"} for x in expected]
table["Parameters"]["skip.header.line.count"] = "1"
keys = ["Name", "StorageDescriptor", "TableType", "Parameters", "PartitionKeys"]
glue.update_table(DatabaseName="dataguard", TableInput={k: table[k] for k in keys})
print("Catalog:", expected, "| skip 1 header row | partition: batch")
