import os
import json
import boto3
import logging

logger = logging.getLogger()
logger.setLevel(logging.INFO)

s3 = boto3.client("s3")

# ==========================================
# THE ROUTING MAP
# Change these to your actual bucket names (replace <ACCOUNT_ID> with your AWS account ID)
# Format: { "Originating-Input-Bucket": "Target-Output-Bucket" }
# ==========================================
BUCKET_ROUTING_MAP = {
    "image-microservices-ms-detect-in-<ACCOUNT_ID>": "image-microservices-ms-detect-output-<ACCOUNT_ID>",
    "image-microservices-ms-resize-in-<ACCOUNT_ID>": "image-microservices-ms-resize-output-<ACCOUNT_ID>",
    "image-microservices-ms-grayscale-in-<ACCOUNT_ID>": "image-microservices-ms-grayscale-output-<ACCOUNT_ID>"
}

def lambda_handler(event, context):
    """
    Centralized Error Router.
    Triggered by a single SQS DLQ shared across multiple primary Lambdas.
    """
    for record in event.get("Records", []):
        try:
            sqs_body = json.loads(record["body"])
            request_payload = sqs_body.get("requestPayload", {})
            s3_records = request_payload.get("Records", [])
            
            for s3_record in s3_records:
                # 1. Identify where the file originally came from
                input_bucket = s3_record["s3"]["bucket"]["name"]
                original_key = s3_record["s3"]["object"]["key"]
                
                # 2. Look up the correct destination bucket using the map
                target_output_bucket = BUCKET_ROUTING_MAP.get(input_bucket)
                
                if not target_output_bucket:
                    logger.error(f"Unknown input bucket '{input_bucket}'. Cannot route error feedback.")
                    continue # Skip this record and move to the next
                
                base_name = os.path.splitext(os.path.basename(original_key))[0]
                error_json_key = f"{base_name}_error.json"
                
                error_message = {
                    "source_key": original_key,
                    "status": "failed",
                    "error_message": f"Processing failed for file from {input_bucket}."
                }
                
                # 3. Upload the error JSON to the dynamically selected bucket
                logger.info(f"Routing failure feedback to {target_output_bucket} for key: {error_json_key}")
                s3.put_object(
                    Bucket=target_output_bucket,
                    Key=error_json_key,
                    Body=json.dumps(error_message, indent=4),
                    ContentType="application/json"
                )
                
        except Exception as e:
            logger.exception(f"Failed to process failure feedback for record: {record}")
            raise e

    return {"status": "routed_feedback_processed"}