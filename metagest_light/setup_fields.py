import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter

from metagest_light.constantes import (
    DEFAULT_NIF_URL,
    OPCOES_CODIGO_ISENCAO,
    OPCOES_REGIME_IVA,
    REGIME_GERAL,
)


def _ultimo_campo_da_pagina(doctype, nossos):
    """Último campo da página principal do doctype (o que vem antes do primeiro separador), sem contar os nossos."""
    ultimo = None
    for campo in frappe.get_meta(doctype, cached=False).fields:
        if campo.fieldname in nossos:
            continue
        if campo.fieldtype == "Tab Break":
            break
        ultimo = campo.fieldname
    return ultimo


CAMPOS_FISCAIS_FACTURA = [
    "agt_dados_section_break",
    "hash_anterior",
    "assinatura_fiscal",
    "json_enviado_agt",
    "resposta_agt",
]


def _fixar_ordem_factura():
    """A secção fiscal fica no fim da página principal da factura, antes do separador Settings.

    O Frappe põe uma secção nova a seguir à secção do campo indicado em insert_after, e no fim da última
    secção da página principal isso passa para o separador seguinte. A ordem explícita (field_order, a
    propriedade que o Customize Form usa) não depende disso. Campos que o Books acrescente no futuro
    entram na sua posição normal.
    """
    import json

    doctype = "Books Sales Invoice"
    campos = frappe.get_meta(doctype, cached=False).fields
    tipos = {campo.fieldname: campo.fieldtype for campo in campos}
    ordem = [campo.fieldname for campo in campos if campo.fieldname not in CAMPOS_FISCAIS_FACTURA]
    posicao = next((i for i, nome in enumerate(ordem) if tipos[nome] == "Tab Break"), len(ordem))
    ordem[posicao:posicao] = [nome for nome in CAMPOS_FISCAIS_FACTURA if nome in tipos]
    make_property_setter(doctype, None, "field_order", json.dumps(ordem), "Data", for_doctype=True)


def criar_campos_efatura():
    campos = {
        # Formulário "Configurar a organização" (registo da Empresa).
        # Os valores são validados no wizard e copiados para as Definições Contabilísticas (Books Accounting Settings) no fim do setup.
        "Books Setup Wizard": [
            {
                "fieldname": "nif_empresa",
                "label": "NIF da Empresa",
                "fieldtype": "Data",
                "reqd": 1,
                "insert_after": "logo",
            },
            {
                "fieldname": "validar_nif",
                "label": "Validar NIF",
                "fieldtype": "Button",
                "insert_after": "nif_empresa",
            },
            {
                "fieldname": "estado_nif",
                "label": "Estado",
                "fieldtype": "Data",
                "read_only": 1,
                "insert_after": "company_name",
            },
            {
                "fieldname": "regime_fiscal_iva",
                "label": "Regime de IVA",
                "fieldtype": "Select",
                "options": OPCOES_REGIME_IVA,
                "default": REGIME_GERAL,
                "reqd": 1,
                "insert_after": "estado_nif",
            },
            {
                "fieldname": "morada_empresa",
                "label": "Morada",
                "fieldtype": "Data",
                "read_only": 1,
                "insert_after": "regime_fiscal_iva",
            },
            {
                "fieldname": "telefone_empresa",
                "label": "Telefone",
                "fieldtype": "Data",
                "insert_after": "morada_empresa",
            },
            {
                "fieldname": "agt_section_break",
                "label": "Facturação Electrónica (AGT), opcional",
                "fieldtype": "Section Break",
                "insert_after": "fiscal_year_end",
            },
            {
                "fieldname": "chave_publica_agt",
                "label": "Chave Pública (AGT)",
                "fieldtype": "Text",
                "insert_after": "agt_section_break",
            },
            {
                "fieldname": "chave_privada_agt",
                "label": "Chave Privada (AGT)",
                "fieldtype": "Text",
                "insert_after": "chave_publica_agt",
            },
        ],
        "Books Accounting Settings": [
            {
                "fieldname": "nif_empresa",
                "label": "NIF da Empresa",
                "fieldtype": "Data",
                "insert_after": "email",
                "description": "NIF oficial da empresa emissora",
            },
            {
                "fieldname": "regime_fiscal_iva",
                "label": "Regime de IVA",
                "fieldtype": "Select",
                "options": OPCOES_REGIME_IVA,
                "default": REGIME_GERAL,
                "insert_after": "nif_empresa",
                "description": "Define se a empresa calcula/liquida IVA nas vendas",
            },
            {
                "fieldname": "efatura_section_break",
                "label": "Configuração E-Fatura / AGT",
                "fieldtype": "Section Break",
                "insert_after": "regime_fiscal_iva",
            },
            {
                "fieldname": "efatura_ativa",
                "label": "Faturação Eletrónica Ativa",
                "fieldtype": "Check",
                "default": 0,
                "insert_after": "efatura_section_break",
            },
            {
                "fieldname": "chave_publica_agt",
                "label": "Chave Pública (AGT)",
                "fieldtype": "Small Text",
                "insert_after": "efatura_ativa",
            },
            {
                "fieldname": "chave_privada_agt",
                "label": "Chave Privada (AGT)",
                "fieldtype": "Small Text",
                "insert_after": "chave_publica_agt",
            },
            {
                "fieldname": "url_validacao_nif",
                "label": "URL Validação NIF",
                "fieldtype": "Data",
                "default": DEFAULT_NIF_URL,
                "insert_after": "chave_privada_agt",
            },
            {
                "fieldname": "url_envio_agt",
                "label": "URL Envio Fatura JSON (AGT)",
                "fieldtype": "Data",
                "insert_after": "url_validacao_nif",
                "description": "Endpoint da AGT para envio do JSON da fatura após salvar",
            },
            {
                "fieldname": "usuario_agt",
                "label": "Utilizador AGT",
                "fieldtype": "Data",
                "insert_after": "url_envio_agt",
            },
            {
                "fieldname": "senha_agt",
                "label": "Senha AGT",
                "fieldtype": "Password",
                "insert_after": "usuario_agt",
            },
            {
                "fieldname": "telefone_empresa",
                "label": "Telefone",
                "fieldtype": "Data",
                "insert_after": "email",
            },
            {
                "fieldname": "morada_empresa",
                "label": "Morada",
                "fieldtype": "Data",
                "insert_after": "regime_fiscal_iva",
            },
        ],
        # Item / Serviço / Produto: isenção de IVA e retenção na fonte (só Serviços).
        "Books Item": [
            {
                "fieldname": "fiscal_angola_section",
                "label": "IVA e Retenção na Fonte",
                "fieldtype": "Section Break",
                "insert_after": "hsn_code",
            },
            {
                "fieldname": "isento_iva",
                "label": "Isento de IVA",
                "fieldtype": "Check",
                "default": 0,
                "insert_after": "fiscal_angola_section",
            },
            {
                "fieldname": "codigo_isencao_iva",
                "label": "Tipo de Isenção",
                "fieldtype": "Select",
                "options": OPCOES_CODIGO_ISENCAO,
                "depends_on": "eval:doc.isento_iva",
                "mandatory_depends_on": "eval:doc.isento_iva",
                "insert_after": "isento_iva",
            },
            {
                "fieldname": "motivo_isencao_iva",
                "label": "Motivo da Isenção",
                "fieldtype": "Small Text",
                "read_only": 1,
                "depends_on": "eval:doc.isento_iva",
                "insert_after": "codigo_isencao_iva",
            },
            {
                "fieldname": "retencao_na_fonte",
                "label": "Sujeito a Retenção na Fonte",
                "fieldtype": "Check",
                "default": "1",
                "depends_on": "eval:doc.item_type == 'Service'",
                "insert_after": "motivo_isencao_iva",
            },
            {
                "fieldname": "taxa_retencao_na_fonte",
                "label": "Taxa de Retenção na Fonte (%)",
                "fieldtype": "Float",
                "default": "6.5",
                "depends_on": "eval:doc.item_type == 'Service' && doc.retencao_na_fonte",
                "mandatory_depends_on": "eval:doc.item_type == 'Service' && doc.retencao_na_fonte",
                "insert_after": "retencao_na_fonte",
            },
        ],
        "Books Number Series": [
            {
                "fieldname": "serie_adquirida_agt",
                "label": "Série Adquirida / Autorizada (AGT)",
                "fieldtype": "Check",
                "default": 0,
                "insert_after": "current",
            },
            {
                "fieldname": "codigo_autorizacao_agt",
                "label": "Código de Autorização da Série (AGT)",
                "fieldtype": "Data",
                "insert_after": "serie_adquirida_agt",
            },
            {
                "fieldname": "ano_fiscal_serie",
                "label": "Ano Fiscal da Série",
                "fieldtype": "Int",
                "insert_after": "codigo_autorizacao_agt",
            },
        ],
        "Books Party": [
            {
                "fieldname": "nif_validado_agt",
                "label": "NIF Validado Online",
                "fieldtype": "Check",
                "default": 0,
                "insert_after": "tax_id",
                "depends_on": "",
                "read_only": 1,
            },
            {
                "fieldname": "iva_cativo",
                "label": "IVA Cativo",
                "fieldtype": "Check",
                "default": 0,
                "insert_after": "nif_validado_agt",
            },
            {
                "fieldname": "percentagem_iva_cativo",
                "label": "Percentagem IVA Cativo",
                "fieldtype": "Select",
                "options": "0\n50\n100",
                "default": "0",
                "depends_on": "eval:doc.iva_cativo",
                "insert_after": "iva_cativo",
            },
        ],
        "Books Sales Invoice Item": [
            {
                "fieldname": "codigo_isencao_iva",
                "label": "Código de Isenção IVA",
                "fieldtype": "Select",
                "options": OPCOES_CODIGO_ISENCAO,
                "insert_after": "tax",
                "in_list_view": 1,
            },
            {
                "fieldname": "motivo_isencao_iva",
                "label": "Motivo de Isenção IVA",
                "fieldtype": "Small Text",
                "insert_after": "codigo_isencao_iva",
                "read_only": 1,
            },
        ],
        "Books Sales Invoice": [
            {
                "fieldname": "estado_efatura",
                "label": "Estado E-Fatura",
                "fieldtype": "Select",
                "options": "Pendente\nValidado\nEnviado\nRejeitado",
                "default": "Pendente",
                "insert_after": "status",
            },
            {
                "fieldname": "status_validacao_agt",
                "label": "Status Validação JSON (AGT)",
                "fieldtype": "Select",
                "options": "Pendente\nVálida\nInválida\nAguardando Configuração AGT",
                "default": "Pendente",
                "insert_after": "estado_efatura",
                "read_only": 1,
            },
            {
                "fieldname": "resumo_isencoes_iva",
                "label": "Resumo Isenções IVA",
                "fieldtype": "Small Text",
                "insert_after": "status_validacao_agt",
                "read_only": 1,
            },
            {
                "fieldname": "agt_dados_section_break",
                "label": "Dados Fiscais (AGT)",
                "fieldtype": "Section Break",
                "collapsible": 1,
                "insert_after": "amended_from",
            },
            {
                "fieldname": "hash_anterior",
                "label": "Hash Anterior",
                "fieldtype": "Data",
                "insert_after": "agt_dados_section_break",
                "read_only": 1,
            },
            {
                "fieldname": "assinatura_fiscal",
                "label": "Assinatura Fiscal (Hash)",
                "fieldtype": "Small Text",
                "insert_after": "hash_anterior",
                "read_only": 1,
            },
            {
                "fieldname": "json_enviado_agt",
                "label": "Payload JSON E-Fatura",
                "fieldtype": "Code",
                "options": "JSON",
                "insert_after": "assinatura_fiscal",
                "read_only": 1,
            },
            {
                "fieldname": "resposta_agt",
                "label": "Resposta da AGT",
                "fieldtype": "Small Text",
                "insert_after": "json_enviado_agt",
                "read_only": 1,
            },
        ],
    }

    # A secção fiscal da factura vai para o fim da página principal, qualquer que seja a versão do Books.
    nossos_factura = campos["Books Sales Invoice"]
    ancora = _ultimo_campo_da_pagina("Books Sales Invoice", {c["fieldname"] for c in nossos_factura})
    if ancora:
        for campo in nossos_factura:
            if campo["fieldname"] == "agt_dados_section_break":
                campo["insert_after"] = ancora
        print("Secção fiscal da factura depois de:", ancora)

    create_custom_fields(campos, update=True)

    _fixar_ordem_factura()

    # As opções dos campos de isenção seguem as isenções activas (o doctype pode ainda não existir).
    if frappe.db.exists("DocType", "Isencoes"):
        from metagest_light.isencoes import sincronizar_opcoes_isencao

        sincronizar_opcoes_isencao()

    # O NIF do cliente é o Tax ID do Books: com nome próprio e obrigatório (menos nos fornecedores).
    make_property_setter("Books Party", "tax_id", "label", "NIF", "Data")
    make_property_setter("Books Party", "tax_id", "reqd", "1", "Check")
    frappe.db.delete(
        "Property Setter",
        {"doc_type": "Books Party", "field_name": "tax_id", "property": "mandatory_depends_on"},
    )
    frappe.db.commit()
    print("Custom fields da metagest_light atualizados com sucesso.")
