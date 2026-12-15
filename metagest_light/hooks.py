app_name = "metagest_light"
app_title = "Metagest Light"
app_publisher = "MonteDeal"
app_description = "Validação, assinatura e comunicação de faturas no Frappe"
app_email = "suporte@montedeal.ao"
app_license = "mit"

required_apps = ["frappe_books"]

use_json_request_body = True

# Cria/actualiza os Custom Fields (Empresa, Wizard, Item, Fatura...) em cada instalação e migração.
after_install = "metagest_light.setup_fields.criar_campos_efatura"
after_migrate = "metagest_light.setup_fields.criar_campos_efatura"

doc_events = {
    "Books Setup Wizard": {
        "validate": "metagest_light.efatura.validar_setup_wizard",
    },
    "Books Company": {
        "before_insert": "metagest_light.efatura.copiar_dados_fiscais_do_wizard",
        "validate": "metagest_light.efatura.validar_company",
    },
    "Books Item": {
        "validate": "metagest_light.efatura.validar_item",
    },
    "Books Customer": {
        "validate": "metagest_light.efatura.validar_customer",
    },
    "Books Sales Invoice": {
        "validate": "metagest_light.efatura.validar_sales_invoice",
        "after_insert": "metagest_light.efatura.enviar_json_agt_apos_salvar",
        "on_update": "metagest_light.efatura.enviar_json_agt_apos_salvar",
        "on_submit": "metagest_light.efatura.processar_submissao_efatura",
    },
}

export_python_type_annotations = True
require_type_annotated_api_methods = True
