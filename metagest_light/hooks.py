app_name = "metagest_light"
app_title = "Metagest Light"
app_publisher = "MonteDeal"
app_description = "Validação, assinatura e comunicação de faturas no Frappe"
app_email = "suporte@montedeal.ao"
app_license = "mit"

# Frappe Books, branch version-16.
required_apps = ["frappe_books"]

use_json_request_body = True

# Cria/actualiza os Custom Fields (Empresa, Wizard, Cliente, Item, Fatura...) em cada instalação e migração.
after_install = [
    "metagest_light.setup_fields.criar_campos_efatura",
    "metagest_light.isencoes.preparar_isencoes",
    "metagest_light.series_fiscais.criar_campos_doc_agt",
]
after_migrate = [
    "metagest_light.setup_fields.criar_campos_efatura",
    "metagest_light.isencoes.preparar_isencoes",
    "metagest_light.series_fiscais.criar_campos_doc_agt",
]

doc_events = {
    "Books Setup Wizard": {
        "validate": "metagest_light.efatura.validar_setup_wizard",
    },
    "Books Accounting Settings": {
        "validate": "metagest_light.efatura.validar_company",
        "on_update": "metagest_light.efatura.limpar_chaves_do_wizard",
    },
    "Books Party": {
        "before_insert": "metagest_light.efatura.definir_nome_do_cliente",
        "validate": "metagest_light.efatura.validar_party",
    },
    "Books Defaults": {
        "validate": "metagest_light.series_fiscais.aplicar_series_nos_defaults",
    },
    "Books Item": {
        "validate": "metagest_light.efatura.validar_item",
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

# Wizard de configuração: o NIF preenche nome, regime e morada na pré-visualização.
override_doctype_class = {
    "Books Setup Wizard": "metagest_light.setup_wizard.SetupWizardNIF",
    "Books Party": "metagest_light.party_nif.BooksPartyNIF",
    "Books Number Series": "metagest_light.number_series_agt.BooksNumberSeriesAGT",
}

# Documentos fiscais: a série é escolhida pelo servidor e o número oficial (doc_agt) atribui-se ao submeter.
for _doctype in ("Books Sales Quote", "Books Sales Invoice", "Books Payment", "Books Purchase Invoice"):
    doc_events.setdefault(_doctype, {})
    doc_events[_doctype]["before_insert"] = "metagest_light.series_fiscais.escolher_serie"
    doc_events[_doctype]["before_submit"] = "metagest_light.series_fiscais.atribuir_doc_agt"
