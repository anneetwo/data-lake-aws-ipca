"""Espera a Lambda terminar: confere se a camada curated já tem arquivos."""
import os
import sys
import time

import boto3

s3 = boto3.client("s3", endpoint_url=os.getenv("AWS_ENDPOINT_URL"))
bucket = os.getenv("CURATED_BUCKET", "ipca-curated")
for tentativa in range(30):
    objetos = s3.list_objects_v2(Bucket=bucket, Prefix="ipca_grupos/").get("Contents", [])
    if objetos:
        print(f"Curated pronta: {len(objetos)} arquivos")
        for o in objetos:
            print(" -", o["Key"])
        sys.exit(0)
    time.sleep(5)
sys.exit("A Lambda não gravou nada na curated em 150 s")
