data "aws_ssm_parameter" "powertools_layer" {
  name = "/aws/service/powertools/python/x86_64/python3.12/latest"
}
module "health_check" {
  source        = "../../../infra/modules/lambda/"
  function_name = "health"
  runtime       = "python3.12"
  env           = var.env
  project       = var.project
  source_dir    = "backend/api_handler"
  layer_arns    = [data.aws_ssm_parameter.powertools_layer.value]
}

