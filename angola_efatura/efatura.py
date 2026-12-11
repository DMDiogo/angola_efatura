import hashlib
import json
import frappe
import requests
from frappe import _
from frappe.utils import flt, now_datetime


MAPA_MOTIVOS_ISENCAO = {
    "M00 - Regime Transitório": "Operação abrangida pelo regime transitório de IVA.",
    "M02 - Transmissão de bens e serviços não sujeita": "Operação fora do campo de incidência / não sujeita a IVA.",
    "M04 - Isento nos termos do CIVA": "Isenção de IVA nos termos do Código do Imposto sobre o Valor Acrescentado.",
}

DEFAULT_NIF_URL = "https://demo.angolaerp.co.ao/api/method/aoerp_tools.util.angola.validar_nif"


def _get_company_doc(doc):
    company_name = doc.get("company")
    if not company_name:
        companies = frappe.get_all("Books Company", pluck="name", limit=1)
        company_name = companies[0] if companies else None
    if not company_name or not frappe.db.exists("Books Company", company_name):
        return None
    return frappe.get_doc("Books Company", company_name)


def validar_nif_remoto(nif, url_base=None, obrigatorio_rede=False):
    nif_limpo = (nif or "").strip()
    if not nif_limpo:
        return False, _("NIF não preenchido.")

    endpoint = (url_base or DEFAULT_NIF_URL).strip()
    try:
        resp = requests.get(endpoint, params={"nif": nif_limpo}, timeout=8)
        resp.raise_for_status()
        data = resp.json() if resp.content else {}
        payload = data.get("message") if isinstance(data, dict) and "message" in data else data

        if isinstance(payload, dict):
            if payload.get("valid") is False or payload.get("valido") is False or payload.get("status") in ("invalid", "invalido", "error"):
                msg = payload.get("message") or payload.get("error") or _("NIF {0} considerado inválido pela validação.").format(nif_limpo)
                return False, msg
            return True, _("NIF {0} validado com sucesso.").format(nif_limpo)

        return True, _("NIF {0} verificado.").format(nif_limpo)
    except Exception as exc:
        msg = _("Não foi possível validar o NIF {0} no serviço externo ({1}).").format(nif_limpo, str(exc))
        if obrigatorio_rede:
            frappe.throw(msg)
        frappe.msgprint(msg, indicator="orange", alert=True)
        return True, msg


def validar_company(doc, method=None):
    nif = (doc.get("nif_empresa") or doc.get("tax_id") or "").strip()
    if nif:
        if not doc.get("tax_id"):
            doc.tax_id = nif
        if hasattr(doc, "nif_empresa") and not doc.get("nif_empresa"):
            doc.nif_empresa = nif

    if doc.get("efatura_ativa"):
        if not nif:
            frappe.throw(_("A empresa deve ter o NIF preenchido para ativar a Faturação Eletrónica."))
        if not (doc.get("chave_publica_agt") or "").strip() or not (doc.get("chave_privada_agt") or "").strip():
            frappe.throw(_("Preencha a Chave Pública e a Chave Privada para ativar a Faturação Eletrónica."))


def validar_customer(doc, method=None):
    nif = (doc.get("nif_angola") or doc.get("tax_id") or "").strip()
    if not nif:
        frappe.throw(_("O cliente {0} deve ter o NIF preenchido na criação/gravação.").format(doc.get("customer_name") or doc.name or ""))

    if not doc.get("tax_id"):
        doc.tax_id = nif
    if hasattr(doc, "nif_angola") and not doc.get("nif_angola"):
        doc.nif_angola = nif

    company_doc = _get_company_doc(doc)
    url_nif = company_doc.get("url_validacao_nif") if company_doc else DEFAULT_NIF_URL
    valido, msg = validar_nif_remoto(nif, url_base=url_nif, obrigatorio_rede=False)
    if not valido:
        frappe.throw(msg)

    if hasattr(doc, "nif_validado_agt"):
        doc.nif_validado_agt = 1


def _linha_e_isenta(item):
    template = (item.get("item_tax_template") or "").strip().lower()
    if not template:
        return False
    termos_isencao = ("isento", "0%", "isencao", "isenção", "zero")
    return any(termo in template for termo in termos_isencao)


def validar_sales_invoice(doc, method=None):
    company_doc = _get_company_doc(doc)
    regime = (company_doc.get("regime_fiscal_iva") if company_doc else "Regime Geral") or "Regime Geral"
    url_nif = (company_doc.get("url_validacao_nif") if company_doc else DEFAULT_NIF_URL) or DEFAULT_NIF_URL

    if company_doc and company_doc.get("efatura_ativa"):
        if not (company_doc.get("chave_publica_agt") or "").strip() or not (company_doc.get("chave_privada_agt") or "").strip():
            frappe.throw(_("A empresa {0} não tem as Chaves Pública e Privada configuradas para faturação eletrónica.").format(company_doc.name))

        serie_nome = (doc.get("naming_series") or "").strip()
        if serie_nome and frappe.db.exists("Books Number Series", serie_nome):
            serie_doc = frappe.get_doc("Books Number Series", serie_nome)
            if not serie_doc.get("serie_adquirida_agt"):
                frappe.throw(_("A série {0} não está marcada como adquirida/autorizada para faturação eletrónica.").format(serie_nome))

    nif_cliente = ""
    if doc.get("customer"):
        nif_cliente = (
            frappe.db.get_value("Books Customer", doc.customer, "nif_angola")
            or frappe.db.get_value("Books Customer", doc.customer, "tax_id")
            or ""
        ).strip()

    if not nif_cliente:
        frappe.throw(
            _("O cliente {0} não tem NIF (Tax ID / NIF Angola) preenchido.").format(
                doc.customer or ""
            )
        )

    valido_nif, msg_nif = validar_nif_remoto(nif_cliente, url_base=url_nif, obrigatorio_rede=False)
    if not valido_nif:
        frappe.throw(msg_nif)

    if regime in ("Regime Simplificado", "Regime de Exclusão"):
        if flt(doc.get("total_taxes_and_charges")) > 0:
            frappe.throw(
                _("A empresa está no {0}: não deve calcular/liquidar IVA na fatura.").format(regime)
            )
        for item in doc.get("items") or []:
            tpl = (item.get("item_tax_template") or "").strip()
            if tpl and not _linha_e_isenta(item):
                frappe.throw(
                    _("Linha #{0}: no {1} não é permitido aplicar taxa tributada de IVA ({2}).").format(
                        item.idx, regime, tpl
                    )
                )

    resumo_linhas = []

    for item in doc.get("items") or []:
        codigo = (item.get("codigo_isencao_iva") or "").strip()
        nome_item = item.item_code or item.item_name or _("Item")

        if _linha_e_isenta(item):
            if not codigo:
                frappe.throw(
                    _("Linha #{0} ({1}): é obrigatório selecionar o Código de Isenção IVA para operações isentas.").format(
                        item.idx, nome_item
                    )
                )
            motivo = MAPA_MOTIVOS_ISENCAO.get(codigo, codigo)
            item.motivo_isencao_iva = motivo
            resumo_linhas.append(f"Linha #{item.idx} ({nome_item}) - {codigo}: {motivo}")
        else:
            if codigo or item.get("motivo_isencao_iva"):
                item.codigo_isencao_iva = ""
                item.motivo_isencao_iva = ""

    if hasattr(doc, "resumo_isencoes_iva"):
        doc.resumo_isencoes_iva = "\n".join(resumo_linhas)


def _montar_payload_agt(doc, company_doc):
    nif_cliente = ""
    if doc.get("customer"):
        nif_cliente = (
            frappe.db.get_value("Books Customer", doc.customer, "nif_angola")
            or frappe.db.get_value("Books Customer", doc.customer, "tax_id")
            or ""
        ).strip()

    itens = []
    for item in doc.get("items") or []:
        itens.append({
            "linha": item.idx,
            "item": item.item_code or item.item_name,
            "quantidade": flt(item.qty),
            "preco_unitario": flt(item.rate, 2),
            "montante": flt(item.amount, 2),
            "template_imposto": item.get("item_tax_template") or "",
            "codigo_isencao_iva": item.get("codigo_isencao_iva") or "",
            "motivo_isencao_iva": item.get("motivo_isencao_iva") or "",
        })

    return {
        "documento": doc.name,
        "serie": doc.get("naming_series") or "",
        "data_emissao": str(doc.get("posting_date") or ""),
        "moeda": doc.get("currency") or "AOA",
        "empresa": {
            "nome": company_doc.company_name if company_doc else (doc.get("company") or ""),
            "nif": (company_doc.get("nif_empresa") or company_doc.get("tax_id")) if company_doc else "",
            "regime_fiscal_iva": company_doc.get("regime_fiscal_iva") if company_doc else "Regime Geral",
            "chave_publica_configurada": bool((company_doc.get("chave_publica_agt") or "").strip()) if company_doc else False,
        },
        "cliente": {
            "nome": doc.get("customer") or "",
            "nif": nif_cliente,
        },
        "totais": {
            "net_total": flt(doc.get("net_total"), 2),
            "total_impostos": flt(doc.get("total_taxes_and_charges"), 2),
            "grand_total": flt(doc.get("grand_total"), 2),
        },
        "resumo_isencoes_iva": doc.get("resumo_isencoes_iva") or "",
        "hash_anterior": doc.get("hash_anterior") or "",
        "assinatura_fiscal": doc.get("assinatura_fiscal") or "",
        "itens": itens,
    }


def enviar_json_agt_apos_salvar(doc, method=None):
    company_doc = _get_company_doc(doc)
    payload = _montar_payload_agt(doc, company_doc)
    payload_json = json.dumps(payload, ensure_ascii=False, indent=2)

    url_envio = (company_doc.get("url_envio_agt") if company_doc else "") or ""
    url_envio = url_envio.strip()

    status_agt = "Aguardando Configuração AGT"
    resposta_texto = "JSON gerado. Configure URL Envio Fatura JSON (AGT) na ficha da empresa para envio automático."

    if url_envio:
        usuario = (company_doc.get("usuario_agt") if company_doc else "") or ""
        senha = ""
        if company_doc and company_doc.get("senha_agt"):
            senha = company_doc.get_password("senha_agt")

        auth = (usuario, senha) if usuario else None
        try:
            resp = requests.post(
                url_envio,
                json=payload,
                auth=auth,
                timeout=15,
            )
            corpo = resp.text[:2000]
            try:
                dados_resp = resp.json()
            except Exception:
                dados_resp = {}

            valido_resp = False
            if resp.ok:
                if isinstance(dados_resp, dict):
                    valido_resp = bool(
                        dados_resp.get("valida")
                        or dados_resp.get("valid")
                        or dados_resp.get("valido")
                        or str(dados_resp.get("status", "")).lower() in ("valida", "válida", "valid", "ok", "aceite")
                    )
                else:
                    valido_resp = True

            status_agt = "Válida" if valido_resp else "Inválida"
            resposta_texto = f"HTTP {resp.status_code}: {corpo}"
        except Exception as exc:
            status_agt = "Inválida"
            resposta_texto = f"Erro de envio à AGT: {exc}"

    if hasattr(doc, "json_enviado_agt"):
        doc.db_set("json_enviado_agt", payload_json, update_modified=False)
    if hasattr(doc, "status_validacao_agt"):
        doc.db_set("status_validacao_agt", status_agt, update_modified=False)
    if hasattr(doc, "resposta_agt"):
        doc.db_set("resposta_agt", resposta_texto, update_modified=False)


def processar_submissao_efatura(doc, method=None):
    ultimo_hash = (
        frappe.db.get_value(
            "Books Sales Invoice",
            {
                "name": ["!=", doc.name],
                "docstatus": 1,
                "assinatura_fiscal": ["!=", ""],
            },
            "assinatura_fiscal",
            order_by="creation desc",
        )
        or ""
    )

    payload_hash = "|".join(
        [
            str(doc.name or ""),
            str(doc.posting_date or ""),
            str(flt(doc.grand_total, 2)),
            str(ultimo_hash),
            now_datetime().isoformat(),
        ]
    )

    novo_hash = hashlib.sha256(payload_hash.encode("utf-8")).hexdigest()

    doc.db_set("hash_anterior", ultimo_hash, update_modified=False)
    doc.db_set("assinatura_fiscal", novo_hash, update_modified=False)
    doc.db_set("estado_efatura", "Validado", update_modified=False)
    enviar_json_agt_apos_salvar(doc, method=method)
