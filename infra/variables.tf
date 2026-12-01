variable "regiao" {
  type    = string
  default = "us-east-1"
}

variable "bucket_raw" {
  description = "Camada raw: arquivos exatamente como vieram da fonte"
  type        = string
  default     = "ipca-raw"
}

variable "bucket_curated" {
  description = "Camada curated: dados limpos, particionados por ano"
  type        = string
  default     = "ipca-curated"
}

output "bucket_raw" {
  value = aws_s3_bucket.raw.bucket
}

output "bucket_curated" {
  value = aws_s3_bucket.curated.bucket
}

output "lambda" {
  value = aws_lambda_function.transformar.function_name
}
