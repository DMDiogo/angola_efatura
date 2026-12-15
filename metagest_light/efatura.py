import hashlib
import json
import re
import unicodedata

import frappe
import requests
from frappe import _
from frappe.utils import flt, now_datetime

from metagest_light.constantes import (
    DEFAULT_NIF_URL,
    NIF_AGT_URL,
    MAPA_MOTIVOS_ISENCAO,
    NIF_CONSUMIDOR_FINAL,
    REGIME_EXCLUSAO,
    REGIME_GERAL,
    REGIME_SIMPLIFICADO,
    REGIMES_IVA,
)

# Chaves que o serviço de validação de NIF pode usar para devolver o nome e o regime.
# Se a resposta real usar outras chaves, basta acrescentá-las aqui.
CHAVES_NOME_NIF = (
    "nome",
    "name",
    "company_name",
    "razao_social",
    "designacao",
    "denominacao",
    "nome_contribuinte",
    "contribuinte",
    "customer_name",
)
CHAVES_REGIME_NIF = (
    "regime",
    "regime_iva",
    "regime_fiscal",
    "regime_fiscal_iva",
    "regime_tributario",
    "tipo_contribuinte",
)

CAMPOS_FISCAIS_ITEM = [
    "isento_iva",
    "codigo_isencao_iva",
    "item_type",
    "retencao_na_fonte",
    "taxa_retencao_na_fonte",
]


def _get_company_doc(doc):
    company_name = doc.get("company")
    if not company_name:
        companies = frappe.get_all("Books Company", pluck="name", limit=1)
        company_name = companies[0] if companies else None
    if not company_name or not frappe.db.exists("Books Company", company_name):
        return None
    return frappe.get_doc("Books Company", company_name)


# ---------------------------------------------------------------------------
# Validação de NIF (serviço externo)
# ---------------------------------------------------------------------------


def limpar_nif(nif):
    return "".join((nif or "").split()).upper()


def _e_consumidor_final(nif):
    return limpar_nif(nif) == NIF_CONSUMIDOR_FINAL


def _procurar_valor(dados, chaves, profundidade=3):
    """Procura a primeira chave (sem distinguir maiúsculas) com texto, até 3 níveis de dicionários."""
    if not isinstance(dados, dict) or profundidade < 0:
        return None

    minusculas = {str(chave).lower(): valor for chave, valor in dados.items()}
    for chave in chaves:
        valor = minusculas.get(chave)
        if isinstance(valor, str) and valor.strip():
            return valor.strip()

    for valor in dados.values():
        if isinstance(valor, dict):
            encontrado = _procurar_valor(valor, chaves, profundidade - 1)
            if encontrado:
                return encontrado
    return None


def normalizar_regime_iva(texto):
    """Converte o texto do regime devolvido pelo serviço numa das opções do campo Regime de IVA."""
    if not texto:
        return None
    codigo = str(texto).strip().upper()
    if codigo == "GNAD":
        return REGIME_GERAL
    if codigo == "EXCL":
        return REGIME_EXCLUSAO
    sem_acentos = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    if "simplific" in sem_acentos:
        return REGIME_SIMPLIFICADO
    if "exclus" in sem_acentos or "nao sujeit" in sem_acentos:
        return REGIME_EXCLUSAO
    if "geral" in sem_acentos:
        return REGIME_GERAL
    return None


def consultar_nif(nif, url_base=None, obrigatorio_rede=False):
    """Valida o NIF no serviço externo.

    Resposta do serviço (confirmada):
      - NIF válido:   {"message": [nif, "", NOME, morada, telefone, email, "A", ""]}
      - NIF inválido: {}  (HTTP 200, corpo vazio)

    Devolve um dicionário: valido (bool), mensagem, nome (nome oficial), regime (uma das opções
    de Regime de IVA, só se o serviço o devolver), rede_indisponivel (bool) e dados (resposta original).
    Se o serviço estiver indisponível: com `obrigatorio_rede` lança erro; sem ele, aceita o NIF
    e avisa o utilizador.
    """
    resultado = {
        "valido": False,
        "mensagem": "",
        "nome": None,
        "regime": None,
        "rede_indisponivel": False,
        "dados": {},
    }

    nif_limpo = limpar_nif(nif)
    if not nif_limpo:
        resultado["mensagem"] = _("NIF não preenchido.")
        return resultado

    endpoint = (url_base or DEFAULT_NIF_URL).strip()
    try:
        resp = requests.get(endpoint, params={"nif": nif_limpo}, timeout=8)
        resp.raise_for_status()
        data = resp.json() if resp.content else {}
    except Exception as exc:
        msg = _("Não foi possível validar o NIF {0} no serviço externo ({1}).").format(nif_limpo, str(exc))
        if obrigatorio_rede:
            frappe.throw(msg)
        frappe.msgprint(msg, indicator="orange", alert=True)
        resultado.update(valido=True, mensagem=msg, rede_indisponivel=True)
        return resultado

    payload = data.get("message") if isinstance(data, dict) and "message" in data else data
    resultado["dados"] = payload

    nao_encontrado = _("NIF {0} não encontrado ou inválido.").format(nif_limpo)

    # Formato do serviço AGT: {"ObterContribuinte": {"mensagem": ..., "contribuinte": {...}}}
    if isinstance(payload, dict) and "ObterContribuinte" in payload:
        contribuinte = (payload.get("ObterContribuinte") or {}).get("contribuinte") or {}
        nome = str(contribuinte.get("nome") or "").strip()
        if not nome:
            resultado["mensagem"] = nao_encontrado
            return resultado
        resultado.update(
            valido=True,
            nome=nome,
            regime=normalizar_regime_iva(contribuinte.get("regimeIva")),
            mensagem=_("NIF {0} validado com sucesso.").format(nif_limpo),
        )
        return resultado

    # Formato real: lista [nif, ?, nome, morada, telefone, email, estado, ?]
    if isinstance(payload, (list, tuple)):
        nome = str(payload[2]).strip() if len(payload) > 2 and payload[2] else ""
        if not nome:
            resultado["mensagem"] = nao_encontrado
            return resultado
        resultado.update(valido=True, nome=nome, mensagem=_("NIF {0} validado com sucesso.").format(nif_limpo))
        return resultado

    # Formato em dicionário (por compatibilidade); vazio = NIF inexistente.
    if isinstance(payload, dict):
        if not payload:
            resultado["mensagem"] = nao_encontrado
            return resultado

        if (
            payload.get("valid") is False
            or payload.get("valido") is False
            or payload.get("status") in ("invalid", "invalido", "error")
        ):
            resultado["mensagem"] = payload.get("message") or payload.get("error") or nao_encontrado
            return resultado

        resultado["nome"] = _procurar_valor(payload, CHAVES_NOME_NIF)
        resultado["regime"] = normalizar_regime_iva(_procurar_valor(payload, CHAVES_REGIME_NIF))
        resultado.update(valido=True, mensagem=_("NIF {0} validado com sucesso.").format(nif_limpo))
        return resultado

    # Resposta vazia ou num formato inesperado: não aceitar como válido.
    resultado["mensagem"] = nao_encontrado
    return resultado


def validar_nif_remoto(nif, url_base=None, obrigatorio_rede=False):
    """Compatibilidade: devolve apenas (valido, mensagem)."""
    resultado = consultar_nif(nif, url_base=url_base, obrigatorio_rede=obrigatorio_rede)
    return resultado["valido"], resultado["mensagem"]


# ---------------------------------------------------------------------------
# Registo da Empresa (Books Setup Wizard -> Books Company)
# ---------------------------------------------------------------------------


def validar_setup_wizard(doc, method=None):
    """Valida o NIF no registo da Empresa e usa o nome (e regime) devolvidos pelo serviço."""
    nif = limpar_nif(doc.get("nif_empresa"))
    if not nif:
        frappe.throw(_("O NIF da Empresa é obrigatório."))

    # O nome oficial vem do NIF, por isso aqui a rede é obrigatória.
    resultado = consultar_nif(
        nif, url_base=NIF_AGT_URL, obrigatorio_rede=not frappe.conf.get("nif_rede_opcional")
    )
    if not resultado["valido"]:
        frappe.throw(resultado["mensagem"])

    doc.nif_empresa = nif

    nome = resultado["nome"]
    if nome and nome != (doc.get("company_name") or "").strip():
        frappe.msgprint(
            _("Nome da Empresa atualizado para o nome oficial do NIF {0}: {1}").format(nif, nome),
            indicator="blue",
            alert=True,
        )
        doc.company_name = nome

    if resultado["regime"]:
        doc.regime_fiscal_iva = resultado["regime"]

    if (doc.get("regime_fiscal_iva") or "") not in REGIMES_IVA:
        frappe.throw(_("Selecione o Regime de IVA da empresa."))


def copiar_dados_fiscais_do_wizard(doc, method=None):
    """O setup do Books cria a Empresa só com nome e email: aqui entram o NIF e o regime do wizard."""
    nif = frappe.db.get_single_value("Books Setup Wizard", "nif_empresa")
    regime = frappe.db.get_single_value("Books Setup Wizard", "regime_fiscal_iva")

    if nif:
        doc.nif_empresa = nif
        doc.flags.nif_ja_validado = True
    if regime:
        doc.regime_fiscal_iva = regime


def validar_company(doc, method=None):
    nif = (doc.get("nif_empresa") or doc.get("tax_id") or "").strip()
    if nif:
        if not doc.get("tax_id"):
            doc.tax_id = nif
        if hasattr(doc, "nif_empresa") and not doc.get("nif_empresa"):
            doc.nif_empresa = nif

    regime = doc.get("regime_fiscal_iva")
    if regime and regime not in REGIMES_IVA:
        frappe.throw(_("Regime de IVA inválido: {0}.").format(regime))

    mudou_nif = doc.is_new() or doc.has_value_changed("nif_empresa")
    if nif and mudou_nif and not doc.flags.nif_ja_validado:
        valido, msg = validar_nif_remoto(nif, url_base=doc.get("url_validacao_nif") or None)
        if not valido:
            frappe.throw(msg)

    if doc.get("efatura_ativa"):
        if not nif:
            frappe.throw(_("A empresa deve ter o NIF preenchido para ativar a Faturação Eletrónica."))
        if not (doc.get("chave_publica_agt") or "").strip() or not (doc.get("chave_privada_agt") or "").strip():
            frappe.throw(_("Preencha a Chave Pública e a Chave Privada para ativar a Faturação Eletrónica."))


# ---------------------------------------------------------------------------
# Item / Serviço / Produto
# ---------------------------------------------------------------------------


def validar_item(doc, method=None):
    """Isenção de IVA (tipo + motivo) e Retenção na Fonte (apenas para Serviços)."""
    if doc.get("isento_iva"):
        codigo = (doc.get("codigo_isencao_iva") or "").strip()
        if not codigo:
            frappe.throw(_("Selecione o Tipo de Isenção para o item isento de IVA."))
        doc.motivo_isencao_iva = MAPA_MOTIVOS_ISENCAO.get(codigo, codigo)
    else:
        doc.codigo_isencao_iva = ""
        doc.motivo_isencao_iva = ""

    if doc.get("item_type") == "Service" and doc.get("retencao_na_fonte"):
        taxa = flt(doc.get("taxa_retencao_na_fonte"))
        if taxa <= 0 or taxa > 100:
            frappe.throw(_("Indique a Taxa de Retenção na Fonte (entre 0 e 100%) para este serviço."))
    else:
        doc.retencao_na_fonte = 0
        doc.taxa_retencao_na_fonte = 0


def _dados_fiscais_item(item_code, cache=None):
    if not item_code:
        return {}
    cache = cache if cache is not None else {}
    if item_code not in cache:
        cache[item_code] = (
            frappe.db.get_value("Books Item", item_code, CAMPOS_FISCAIS_ITEM, as_dict=True) or {}
        )
    return cache[item_code]


# ---------------------------------------------------------------------------
# Clientes e Faturas
# ---------------------------------------------------------------------------


def validar_customer(doc, method=None):
    nif = (doc.get("nif_angola") or doc.get("tax_id") or "").strip()
    if not nif:
        frappe.throw(_("O cliente {0} deve ter o NIF preenchido na criação/gravação.").format(doc.get("customer_name") or doc.name or ""))

    if not doc.get("tax_id"):
        doc.tax_id = nif
    if hasattr(doc, "nif_angola") and not doc.get("nif_angola"):
        doc.nif_angola = nif

    validado = 0
    if not _e_consumidor_final(nif):
        company_doc = _get_company_doc(doc)
        url_nif = (company_doc.get("url_validacao_nif") if company_doc else "") or DEFAULT_NIF_URL
        resultado = consultar_nif(nif, url_base=url_nif, obrigatorio_rede=False)
        if not resultado["valido"]:
            frappe.throw(resultado["mensagem"])
        validado = 0 if resultado["rede_indisponivel"] else 1

    if hasattr(doc, "nif_validado_agt"):
        doc.nif_validado_agt = validado


def _linha_e_isenta(item, dados_item=None):
    # Isenção definida no Item (campo "Isento de IVA") ou, em último caso, pelo nome do template de imposto.
    if dados_item and dados_item.get("isento_iva"):
        return True
    template = (item.get("item_tax_template") or "").strip().lower()
    if not template:
        return False
    termos_isencao = ("isento", "0%", "isencao", "isenção", "zero")
    return any(termo in template for termo in termos_isencao)


def validar_sales_invoice(doc, method=None):
    company_doc = _get_company_doc(doc)
    regime = (company_doc.get("regime_fiscal_iva") if company_doc else REGIME_GERAL) or REGIME_GERAL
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

    if not _e_consumidor_final(nif_cliente):
        valido_nif, msg_nif = validar_nif_remoto(nif_cliente, url_base=url_nif, obrigatorio_rede=False)
        if not valido_nif:
            frappe.throw(msg_nif)

    cache_itens = {}

    if regime in (REGIME_SIMPLIFICADO, REGIME_EXCLUSAO):
        if flt(doc.get("total_taxes_and_charges")) > 0:
            frappe.throw(
                _("A empresa está no {0}: não deve calcular/liquidar IVA na fatura.").format(regime)
            )
        for item in doc.get("items") or []:
            tpl = (item.get("item_tax_template") or "").strip()
            dados = _dados_fiscais_item(item.get("item_code"), cache_itens)
            if tpl and not _linha_e_isenta(item, dados):
                frappe.throw(
                    _("Linha #{0}: no {1} não é permitido aplicar taxa tributada de IVA ({2}).").format(
                        item.idx, regime, tpl
                    )
                )

    resumo_linhas = []

    for item in doc.get("items") or []:
        dados = _dados_fiscais_item(item.get("item_code"), cache_itens)
        codigo = (item.get("codigo_isencao_iva") or "").strip()
        nome_item = item.item_code or item.item_name or _("Item")

        if _linha_e_isenta(item, dados):
            # Se a linha ainda não tem código, herda o tipo de isenção definido no Item.
            if not codigo and dados.get("isento_iva"):
                codigo = (dados.get("codigo_isencao_iva") or "").strip()
            if not codigo:
                frappe.throw(
                    _("Linha #{0} ({1}): é obrigatório selecionar o Código de Isenção IVA para operações isentas.").format(
                        item.idx, nome_item
                    )
                )
            motivo = MAPA_MOTIVOS_ISENCAO.get(codigo, codigo)
            item.codigo_isencao_iva = codigo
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

    cache_itens = {}
    itens = []
    for item in doc.get("items") or []:
        dados = _dados_fiscais_item(item.get("item_code"), cache_itens)
        retencao = bool(dados.get("retencao_na_fonte"))
        itens.append({
            "linha": item.idx,
            "item": item.item_code or item.item_name,
            "quantidade": flt(item.qty),
            "preco_unitario": flt(item.rate, 2),
            "montante": flt(item.amount, 2),
            "template_imposto": item.get("item_tax_template") or "",
            "codigo_isencao_iva": item.get("codigo_isencao_iva") or "",
            "motivo_isencao_iva": item.get("motivo_isencao_iva") or "",
            "retencao_na_fonte": retencao,
            "taxa_retencao_na_fonte": flt(dados.get("taxa_retencao_na_fonte")) if retencao else 0,
        })

    return {
        "documento": doc.name,
        "serie": doc.get("naming_series") or "",
        "data_emissao": str(doc.get("posting_date") or ""),
        "moeda": doc.get("currency") or "AOA",
        "empresa": {
            "nome": company_doc.company_name if company_doc else (doc.get("company") or ""),
            "nif": (company_doc.get("nif_empresa") or company_doc.get("tax_id")) if company_doc else "",
            "regime_fiscal_iva": company_doc.get("regime_fiscal_iva") if company_doc else REGIME_GERAL,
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
