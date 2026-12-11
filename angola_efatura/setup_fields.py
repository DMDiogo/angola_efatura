import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def criar_campos_efatura():
    campos = {
        "Books Company": [
            {
                "fieldname": "nif_empresa",
                "label": "NIF da Empresa",
                "fieldtype": "Data",
                "insert_after": "tax_id",
                "description": "NIF oficial da empresa emissora",
            },
            {
                "fieldname": "regime_fiscal_iva",
                "label": "Regime Fiscal IVA",
                "fieldtype": "Select",
                "options": "Regime Geral\nRegime Simplificado\nRegime de Exclusão",
                "default": "Regime Geral",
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
                "default": "https://demo.angolaerp.co.ao/api/method/aoerp_tools.util.angola.validar_nif",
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
        "Books Customer": [
            {
                "fieldname": "nif_angola",
                "label": "NIF (Angola)",
                "fieldtype": "Data",
                "insert_after": "tax_id",
                "description": "Número de Identificação Fiscal",
            },
            {
                "fieldname": "nif_validado_agt",
                "label": "NIF Validado Online",
                "fieldtype": "Check",
                "default": 0,
                "insert_after": "nif_angola",
                "read_only": 1,
            },
        ],
        "Books Sales Invoice Item": [
            {
                "fieldname": "codigo_isencao_iva",
                "label": "Código de Isenção IVA",
                "fieldtype": "Select",
                "options": "\nM00 - Regime Transitório\nM02 - Transmissão de bens e serviços não sujeita\nM04 - Isento nos termos do CIVA",
                "insert_after": "item_tax_template",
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
                "fieldname": "hash_anterior",
                "label": "Hash Anterior",
                "fieldtype": "Data",
                "insert_after": "resumo_isencoes_iva",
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

    create_custom_fields(campos, update=True)
    frappe.db.commit()
    print("Custom fields da angola_efatura atualizados com sucesso.")
