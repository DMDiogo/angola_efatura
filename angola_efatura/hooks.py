app_name = "angola_efatura"
app_title = "Angola E-Fatura"
app_publisher = "MonteDeal"
app_description = "Validação, assinatura e comunicação de faturas no Frappe"
app_email = "suporte@montedeal.ao"
app_license = "mit"

use_json_request_body = True

doc_events = {
    "Books Company": {
        "validate": "angola_efatura.efatura.validar_company",
    },
    "Books Customer": {
        "validate": "angola_efatura.efatura.validar_customer",
    },
    "Books Sales Invoice": {
        "validate": "angola_efatura.efatura.validar_sales_invoice",
        "after_insert": "angola_efatura.efatura.enviar_json_agt_apos_salvar",
        "on_update": "angola_efatura.efatura.enviar_json_agt_apos_salvar",
        "on_submit": "angola_efatura.efatura.processar_submissao_efatura",
    },
}

export_python_type_annotations = True
require_type_annotated_api_methods = True
