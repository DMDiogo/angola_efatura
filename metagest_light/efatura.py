import hashlib
import json
import re
import time
import unicodedata
from urllib.parse import urlsplit

import frappe
import requests
from frappe import _
from frappe.utils import flt, now_datetime

from metagest_light.constantes import (
    CIDADE_NAO_INFORMADA,
    DEFAULT_NIF_URL,
    DT_ADDRESS,
    DT_NUMBER_SERIES,
    DT_PARTY,
    DT_SETTINGS,
    DT_SETUP_WIZARD,
    DT_TAX,
    NIF_AGT_URL,
    NIF_ANTIGO_URL,
    MAPA_MOTIVOS_ISENCAO,
    NIF_CONSUMIDOR_FINAL,
    PAIS_DAS_MORADAS,
    REGIME_EXCLUSAO,
    REGIME_GERAL,
    REGIME_SIMPLIFICADO,
    REGIMES_IVA,
)
from metagest_light.isencoes import motivo_da_isencao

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


CHAVES_ENDERECO_NIF = (
    "morada",
    "endereco",
    "endereço",
    "address",
    "morada_fiscal",
    "moradafiscal",
    "endereco_fiscal",
    "enderecofiscal",
    "domicilio_fiscal",
    "domiciliofiscal",
)


def _texto_do_endereco(valor):
    """A morada como uma linha de texto: aceita texto, ou um dicionário/lista de partes."""
    if isinstance(valor, str):
        return " ".join(valor.split()) or None
    if isinstance(valor, dict):
        partes = [_texto_do_endereco(v) for v in valor.values()]
    elif isinstance(valor, (list, tuple)):
        partes = [_texto_do_endereco(v) for v in valor]
    else:
        return None
    return ", ".join(p for p in partes if p) or None


def _procurar_endereco(dados):
    """Primeira chave de morada, em qualquer nível (até 3) de um dicionário."""
    if not isinstance(dados, dict):
        return None
    minusculas = {str(k).lower(): v for k, v in dados.items()}
    for chave in CHAVES_ENDERECO_NIF:
        texto = _texto_do_endereco(minusculas.get(chave))
        if texto:
            return texto
    for valor in dados.values():
        if isinstance(valor, dict):
            texto = _procurar_endereco(valor)
            if texto:
                return texto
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
    if codigo == "SIMP":
        return REGIME_SIMPLIFICADO
    sem_acentos = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    if "simplific" in sem_acentos:
        return REGIME_SIMPLIFICADO
    if "exclus" in sem_acentos or "nao sujeit" in sem_acentos:
        return REGIME_EXCLUSAO
    if "geral" in sem_acentos:
        return REGIME_GERAL
    return None


def _aplicar_base_configurada(url):
    """Se o site tiver `angola_erp_url`, os serviços de NIF passam a usar esse endereço (só o servidor muda)."""
    base = (frappe.conf.get("angola_erp_url") or "").strip().rstrip("/")
    if not base:
        return url
    return base + urlsplit(url).path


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
        "endereco": None,
        "rede_indisponivel": False,
        "dados": {},
    }

    nif_limpo = limpar_nif(nif)
    if not nif_limpo:
        resultado["mensagem"] = _("NIF não preenchido.")
        return resultado

    endpoint = _aplicar_base_configurada((url_base or DEFAULT_NIF_URL).strip())
    # Duas tentativas: o serviço de validação pode falhar pontualmente (rede, túnel, TLS).
    falha = None
    data = {}
    for tentativa in range(2):
        try:
            resp = requests.get(endpoint, params={"nif": nif_limpo}, timeout=8)
            resp.raise_for_status()
            data = resp.json() if resp.content else {}
            falha = None
            break
        except Exception as exc:
            falha = exc
            if tentativa == 0:
                time.sleep(1)

    if falha is not None:
        # O detalhe técnico vai para o Error Log; o utilizador vê uma mensagem simples.
        frappe.log_error(title="Validação de NIF indisponível", message=f"{endpoint}\n{falha!r}")
        msg = _("O serviço de validação de NIF está indisponível neste momento. Tente novamente dentro de instantes.")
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
            endereco=_procurar_endereco(contribuinte),
            mensagem=_("NIF {0} validado com sucesso.").format(nif_limpo),
        )
        return resultado

    # Formato real: lista [nif, ?, nome, morada, telefone, email, estado, ?]
    if isinstance(payload, (list, tuple)):
        nome = str(payload[2]).strip() if len(payload) > 2 and payload[2] else ""
        if not nome:
            resultado["mensagem"] = nao_encontrado
            return resultado
        endereco = _texto_do_endereco(payload[3]) if len(payload) > 3 and payload[3] else None
        resultado.update(
            valido=True, nome=nome, endereco=endereco, mensagem=_("NIF {0} validado com sucesso.").format(nif_limpo)
        )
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
        resultado["endereco"] = _procurar_endereco(payload)
        resultado.update(valido=True, mensagem=_("NIF {0} validado com sucesso.").format(nif_limpo))
        return resultado

    # Resposta vazia ou num formato inesperado: não aceitar como válido.
    resultado["mensagem"] = nao_encontrado
    return resultado


def _e_url_antigo(url):
    """URLs dos serviços `validar_nif` e `validar_nif_AGT`, de qualquer servidor: já não servem para clientes."""
    caminho = urlsplit(url or "").path.rstrip("/")
    return caminho.endswith(".validar_nif") or caminho.endswith(".validar_nif_AGT")


def consultar_nif_contribuinte(nif, url_base=None, obrigatorio_rede=False):
    """Consulta o NIF de um cliente, fornecedor ou factura no serviço `validar_nif_AGT_all`.

    Um URL antigo guardado nas Definições da empresa é ignorado.
    """
    url = (url_base or "").strip()
    if not url or _e_url_antigo(url):
        url = DEFAULT_NIF_URL
    return consultar_nif(nif, url_base=url, obrigatorio_rede=obrigatorio_rede)


def _morada_no_servico_antigo(nif):
    """Morada do NIF no serviço antigo (`validar_nif`), quando o serviço principal não a devolve."""
    try:
        antigo = consultar_nif(nif, url_base=NIF_ANTIGO_URL, obrigatorio_rede=False)
    except Exception:
        frappe.log_error(title="Morada do NIF indisponível")
        return None
    if antigo.get("valido") and not antigo.get("rede_indisponivel"):
        return antigo.get("endereco")
    return None


def consultar_contribuinte_com_cache(nif):
    """Nome e validade do NIF de um cliente, com cache curta (o formulário pede o preview a cada edição)."""
    nif_limpo = limpar_nif(nif)
    chave = f"metagest_light:contribuinte:{nif_limpo}"
    guardado = frappe.cache.get_value(chave)
    if guardado:
        return guardado

    resultado = consultar_nif_contribuinte(nif_limpo, obrigatorio_rede=False)
    if resultado["valido"] and not resultado["rede_indisponivel"] and not resultado.get("endereco"):
        resultado["endereco"] = _morada_no_servico_antigo(nif_limpo)
    if not resultado["rede_indisponivel"]:
        frappe.cache.set_value(chave, resultado, expires_in_sec=600 if resultado["valido"] else 60)
    return resultado


def validar_nif_remoto(nif, url_base=None, obrigatorio_rede=False):
    """Compatibilidade: devolve apenas (valido, mensagem)."""
    resultado = consultar_nif_contribuinte(nif, url_base=url_base, obrigatorio_rede=obrigatorio_rede)
    return resultado["valido"], resultado["mensagem"]


# ---------------------------------------------------------------------------
# Registo da Empresa (Books Setup Wizard -> Books Accounting Settings)
# ---------------------------------------------------------------------------


def validar_chaves_agt(publica, privada):
    """None se estiver tudo bem; senão, a mensagem de erro. Chaves em branco são aceites."""
    publica = (publica or "").strip()
    privada = (privada or "").strip()
    if not publica and not privada:
        return None
    if not publica or not privada:
        return _("Preencha as duas chaves (pública e privada) ou deixe ambas em branco.")
    try:
        from cryptography.hazmat.primitives import serialization

        chave_priv = serialization.load_pem_private_key(privada.encode(), password=None)
        chave_pub = serialization.load_pem_public_key(publica.encode())
        formato = (serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        if chave_priv.public_key().public_bytes(*formato) != chave_pub.public_bytes(*formato):
            return _("A chave privada não corresponde à chave pública.")
    except Exception:
        # Formato que não conseguimos ler como PEM: aceita, sem verificar o par.
        pass
    return None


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

    erro_chaves = validar_chaves_agt(doc.get("chave_publica_agt"), doc.get("chave_privada_agt"))
    if erro_chaves:
        frappe.throw(erro_chaves)


def copiar_dados_fiscais_do_wizard(doc, method=None):
    """O setup do Books grava a empresa nas Definições Contabilísticas: aí entram o NIF e o regime do wizard.

    Só actua durante o setup (antes de o Books marcar "setup_complete").
    """
    if frappe.db.get_single_value(DT_SETTINGS, "setup_complete"):
        return

    # O Books marca o setup como completo antes de gravar os Defaults: esta marca diz às séries que ainda é o setup.
    frappe.flags.metagest_em_setup = True

    nif = frappe.db.get_single_value(DT_SETUP_WIZARD, "nif_empresa")
    regime = frappe.db.get_single_value(DT_SETUP_WIZARD, "regime_fiscal_iva")

    if nif:
        doc.nif_empresa = limpar_nif(nif)
        doc.flags.nif_ja_validado = True
    if regime:
        doc.regime_fiscal_iva = regime

    for campo in ("telefone_empresa", "morada_empresa", "chave_publica_agt", "chave_privada_agt"):
        valor = frappe.db.get_single_value(DT_SETUP_WIZARD, campo)
        if valor:
            doc.set(campo, valor)
    if doc.get("chave_publica_agt") or doc.get("chave_privada_agt"):
        doc.flags.limpar_chaves_do_wizard = True


def limpar_chaves_do_wizard(doc, method=None):
    """Depois de as chaves AGT estarem nas Definições, não ficam guardadas no wizard."""
    if not doc.flags.get("limpar_chaves_do_wizard"):
        return
    for campo in ("chave_publica_agt", "chave_privada_agt"):
        frappe.db.set_single_value(DT_SETUP_WIZARD, campo, "")


def validar_company(doc, method=None):
    """Validações da empresa (Books Accounting Settings)."""
    copiar_dados_fiscais_do_wizard(doc)

    erro_chaves = validar_chaves_agt(doc.get("chave_publica_agt"), doc.get("chave_privada_agt"))
    if erro_chaves:
        frappe.throw(erro_chaves)

    nif = limpar_nif(doc.get("nif_empresa"))

    regime = doc.get("regime_fiscal_iva")
    if regime and regime not in REGIMES_IVA:
        frappe.throw(_("Regime de IVA inválido: {0}.").format(regime))

    if nif and doc.has_value_changed("nif_empresa") and not doc.flags.nif_ja_validado:
        valido, msg = validar_nif_remoto(nif, url_base=doc.get("url_validacao_nif") or None)
        if not valido:
            frappe.throw(msg)

    if doc.get("efatura_ativa"):
        if not nif:
            frappe.throw(_("A empresa deve ter o NIF preenchido para ativar a Faturação Eletrónica."))
        if not (doc.get("chave_publica_agt") or "").strip() or not (doc.get("chave_privada_agt") or "").strip():
            frappe.throw(_("Preencha a Chave Pública e a Chave Privada para ativar a Faturação Eletrónica."))


def _get_company_doc():
    """No Frappe Books 16 a empresa são as Definições Contabilísticas (documento único)."""
    return frappe.get_single(DT_SETTINGS)


# ---------------------------------------------------------------------------
# Item / Serviço / Produto
# ---------------------------------------------------------------------------


def validar_item(doc, method=None):
    """Isenção de IVA (tipo + motivo) e Retenção na Fonte (apenas para Serviços)."""
    if doc.get("isento_iva"):
        codigo = (doc.get("codigo_isencao_iva") or "").strip()
        if not codigo:
            frappe.throw(_("Selecione o Tipo de Isenção para o item isento de IVA."))
        doc.motivo_isencao_iva = motivo_da_isencao(codigo)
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
# Clientes (Books Party) e Faturas
# ---------------------------------------------------------------------------


def nome_do_endereco(morada):
    """Nome (identificador) da morada no Books, no mesmo formato das que se criam à mão: rua, cidade, país."""
    linha1 = " ".join((morada or "").split())[:100]
    return f"{linha1}, {CIDADE_NAO_INFORMADA}, {PAIS_DAS_MORADAS}"


def garantir_endereco(morada):
    """Devolve o nome da morada no Books, criando-a se ainda não existir."""
    nome = nome_do_endereco(morada)
    if not frappe.db.exists(DT_ADDRESS, nome):
        endereco = frappe.get_doc(
            {
                "doctype": DT_ADDRESS,
                "name": nome,
                "address_line1": " ".join(morada.split())[:100],
                "city": CIDADE_NAO_INFORMADA,
                "country": PAIS_DAS_MORADAS,
            }
        )
        endereco.flags.ignore_permissions = True
        endereco.insert()
    return nome


def _ligar_endereco_do_nif(doc, resultado):
    """Põe a morada devolvida pelo validador no campo Address, sem tocar numa morada escolhida à mão."""
    morada = resultado.get("endereco")
    if not morada:
        return
    atual = doc.get("address")
    if not atual or atual == nome_do_endereco(morada):
        doc.address = garantir_endereco(morada)


def _cliente_com_nif(doc):
    """Clientes, fornecedores e partes com os dois papéis: todos têm NIF obrigatório e validado."""
    return True


def definir_nome_do_cliente(doc, method=None):
    """Antes de dar nome ao cliente novo: com o NIF validado, o nome passa a ser o oficial do contribuinte."""
    if not _cliente_com_nif(doc):
        return
    nif = limpar_nif(doc.get("tax_id"))
    if not nif or _e_consumidor_final(nif):
        return

    resultado = consultar_contribuinte_com_cache(nif)
    if resultado["valido"] and resultado.get("nome"):
        nome = resultado["nome"]
        if frappe.db.exists(DT_PARTY, nome):
            frappe.throw(
                _("Já existe uma ficha com o nome oficial {0}. Se for cliente e fornecedor, use o papel Both nessa ficha.").format(nome)
            )
        doc.name = nome
        doc.set("__newname", nome)


def _validar_iva_cativo(doc):
    """IVA Cativo: 50 ou 100 quando marcado; 0 quando não."""
    if not doc.get("iva_cativo"):
        doc.percentagem_iva_cativo = "0"
        return
    if str(doc.get("percentagem_iva_cativo") or "0") not in ("50", "100"):
        frappe.throw(_("Indique a percentagem do IVA Cativo: 50 ou 100."))


def validar_party(doc, method=None):
    """Clientes precisam de NIF (Tax ID) válido. Fornecedores não são validados."""
    if not _cliente_com_nif(doc):
        return

    nome = doc.get("__newname") or doc.name or ""
    nif = limpar_nif(doc.get("tax_id"))
    if not nif:
        frappe.throw(_("O cliente/fornecedor {0} deve ter o NIF preenchido.").format(nome))
    doc.tax_id = nif

    if _e_consumidor_final(nif) and doc.get("role") == "Supplier":
        frappe.throw(_("O NIF {0} é só do Cliente Diversos e não pode ser usado num fornecedor.").format(nif))
    _validar_iva_cativo(doc)

    validado = 0
    if _e_consumidor_final(nif):
        # Só pode existir um "Cliente Diversos" (NIF do consumidor final).
        outro = frappe.db.get_value(DT_PARTY, {"tax_id": nif, "name": ["!=", doc.name or ""]}, "name")
        if outro:
            frappe.throw(
                _("Só pode existir um cliente com o NIF {0} (Cliente Diversos). Já existe: {1}.").format(nif, outro)
            )
    else:
        resultado = consultar_contribuinte_com_cache(nif)
        if not resultado["valido"]:
            frappe.throw(resultado["mensagem"])
        validado = 0 if resultado["rede_indisponivel"] else 1
        _ligar_endereco_do_nif(doc, resultado)

    doc.nif_validado_agt = validado


TERMOS_ISENCAO = ("isento", "isencao", "isenção")


def _taxa_total_do_imposto(imposto, cache):
    """Soma das taxas de um imposto (Books Tax); None se o imposto não existir."""
    if imposto not in cache:
        try:
            imposto_doc = frappe.get_cached_doc(DT_TAX, imposto)
            cache[imposto] = sum(flt(linha.rate) for linha in imposto_doc.get("details") or [])
        except frappe.DoesNotExistError:
            cache[imposto] = None
    return cache[imposto]


def _linha_e_isenta(item, dados_item=None, cache_impostos=None):
    """Isenta se o Item está marcado como isento, ou se o imposto da linha tem taxa total 0."""
    if dados_item and dados_item.get("isento_iva"):
        return True

    imposto = (item.get("tax") or "").strip()
    if not imposto:
        return False
    if any(termo in imposto.lower() for termo in TERMOS_ISENCAO):
        return True
    taxa = _taxa_total_do_imposto(imposto, cache_impostos if cache_impostos is not None else {})
    return taxa is not None and flt(taxa) == 0


def _codigo_item_da_linha(item):
    return item.get("item") or item.get("item_code") or ""


def _total_impostos(doc):
    return sum(flt(linha.get("amount")) for linha in doc.get("taxes") or [])


def _nif_do_cliente(doc):
    party = doc.get("party")
    if not party:
        return ""
    return limpar_nif(frappe.db.get_value(DT_PARTY, party, "tax_id"))


def _chaves_agt_configuradas(company_doc):
    return bool(
        (company_doc.get("chave_publica_agt") or "").strip()
        and (company_doc.get("chave_privada_agt") or "").strip()
    )


def validar_sales_invoice(doc, method=None):
    company_doc = _get_company_doc()
    regime = company_doc.get("regime_fiscal_iva") or REGIME_GERAL
    url_nif = company_doc.get("url_validacao_nif") or DEFAULT_NIF_URL

    if not frappe.conf.get("efatura_opcional") and not _chaves_agt_configuradas(company_doc):
        frappe.throw(
            _("A facturação electrónica não está configurada. Preencha as Chaves Pública e Privada (AGT) nas Definições da empresa para poder emitir facturas.")
        )

    if company_doc.get("efatura_ativa"):
        if not (company_doc.get("chave_publica_agt") or "").strip() or not (company_doc.get("chave_privada_agt") or "").strip():
            frappe.throw(
                _("A empresa {0} não tem as Chaves Pública e Privada configuradas para faturação eletrónica.").format(
                    company_doc.get("company_name") or ""
                )
            )

        serie_nome = (doc.get("number_series") or "").strip()
        if serie_nome and frappe.db.exists(DT_NUMBER_SERIES, serie_nome):
            serie_doc = frappe.get_doc(DT_NUMBER_SERIES, serie_nome)
            if not serie_doc.get("serie_adquirida_agt"):
                frappe.throw(_("A série {0} não está marcada como adquirida/autorizada para faturação eletrónica.").format(serie_nome))

    nif_cliente = _nif_do_cliente(doc)
    if not nif_cliente:
        frappe.throw(_("O cliente {0} não tem NIF (Tax ID / NIF Angola) preenchido.").format(doc.get("party") or ""))

    if not _e_consumidor_final(nif_cliente):
        valido_nif, msg_nif = validar_nif_remoto(nif_cliente, url_base=url_nif, obrigatorio_rede=False)
        if not valido_nif:
            frappe.throw(msg_nif)

    cache_itens = {}
    cache_impostos = {}

    if regime in (REGIME_SIMPLIFICADO, REGIME_EXCLUSAO):
        if _total_impostos(doc) > 0:
            frappe.throw(_("A empresa está no {0}: não deve calcular/liquidar IVA na fatura.").format(regime))
        for item in doc.get("items") or []:
            imposto = (item.get("tax") or "").strip()
            dados = _dados_fiscais_item(_codigo_item_da_linha(item), cache_itens)
            if imposto and not _linha_e_isenta(item, dados, cache_impostos):
                frappe.throw(
                    _("Linha #{0}: no {1} não é permitido aplicar taxa tributada de IVA ({2}).").format(
                        item.idx, regime, imposto
                    )
                )

    resumo_linhas = []

    for item in doc.get("items") or []:
        codigo_item = _codigo_item_da_linha(item)
        dados = _dados_fiscais_item(codigo_item, cache_itens)
        codigo = (item.get("codigo_isencao_iva") or "").strip()
        nome_item = codigo_item or _("Item")

        if _linha_e_isenta(item, dados, cache_impostos):
            # Se a linha ainda não tem código, herda o tipo de isenção definido no Item.
            if not codigo and dados.get("isento_iva"):
                codigo = (dados.get("codigo_isencao_iva") or "").strip()
            if not codigo:
                frappe.throw(
                    _("Linha #{0} ({1}): é obrigatório selecionar o Código de Isenção IVA para operações isentas.").format(
                        item.idx, nome_item
                    )
                )
            motivo = motivo_da_isencao(codigo)
            item.codigo_isencao_iva = codigo
            item.motivo_isencao_iva = motivo
            resumo_linhas.append(f"Linha #{item.idx} ({nome_item}) - {codigo}: {motivo}")
        else:
            if codigo or item.get("motivo_isencao_iva"):
                item.codigo_isencao_iva = ""
                item.motivo_isencao_iva = ""

    doc.resumo_isencoes_iva = "\n".join(resumo_linhas)


def _montar_payload_agt(doc, company_doc):
    cache_itens = {}
    itens = []
    for item in doc.get("items") or []:
        codigo_item = _codigo_item_da_linha(item)
        dados = _dados_fiscais_item(codigo_item, cache_itens)
        retencao = bool(dados.get("retencao_na_fonte"))
        itens.append({
            "linha": item.idx,
            "item": codigo_item,
            "quantidade": flt(item.get("qty") or item.get("quantity")),
            "preco_unitario": flt(item.get("rate"), 2),
            "montante": flt(item.get("amount"), 2),
            "imposto": item.get("tax") or "",
            "codigo_isencao_iva": item.get("codigo_isencao_iva") or "",
            "motivo_isencao_iva": item.get("motivo_isencao_iva") or "",
            "retencao_na_fonte": retencao,
            "taxa_retencao_na_fonte": flt(dados.get("taxa_retencao_na_fonte")) if retencao else 0,
        })

    return {
        "documento": doc.get("doc_agt") or doc.name,
        "serie": doc.get("number_series") or "",
        "data_emissao": str(doc.get("date") or ""),
        "moeda": doc.get("currency") or "AOA",
        "empresa": {
            "nome": company_doc.get("company_name") or "",
            "nif": company_doc.get("nif_empresa") or "",
            "regime_fiscal_iva": company_doc.get("regime_fiscal_iva") or REGIME_GERAL,
            "chave_publica_configurada": bool((company_doc.get("chave_publica_agt") or "").strip()),
        },
        "cliente": {
            "nome": doc.get("party") or "",
            "nif": _nif_do_cliente(doc),
        },
        "totais": {
            "net_total": flt(doc.get("net_total"), 2),
            "total_impostos": flt(_total_impostos(doc), 2),
            "grand_total": flt(doc.get("grand_total"), 2),
        },
        "resumo_isencoes_iva": doc.get("resumo_isencoes_iva") or "",
        "hash_anterior": doc.get("hash_anterior") or "",
        "assinatura_fiscal": doc.get("assinatura_fiscal") or "",
        "itens": itens,
    }


def enviar_json_agt_apos_salvar(doc, method=None):
    company_doc = _get_company_doc()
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


# O hash de cada documento encadeia no do documento anterior da mesma série (confirmar a regra com a AGT).
HASH_POR_SERIE = True


def processar_submissao_efatura(doc, method=None):
    filtros = {
        "name": ["!=", doc.name],
        "docstatus": 1,
        "assinatura_fiscal": ["!=", ""],
    }
    if HASH_POR_SERIE:
        filtros["number_series"] = doc.get("number_series")
    ultimo_hash = (
        frappe.db.get_value(
            "Books Sales Invoice",
            filtros,
            "assinatura_fiscal",
            order_by="creation desc",
        )
        or ""
    )

    # O número oficial (doc_agt, atribuído ao submeter); o nome interno só serve de alternativa.
    numero = str(doc.get("doc_agt") or doc.name or "")
    payload_hash = "|".join(
        [
            numero,
            str(doc.date or ""),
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


def _codigo_regime(dados):
    """Código bruto do regime (regimeIva) na resposta do serviço AGT."""
    if not isinstance(dados, dict):
        return None
    contribuinte = (dados.get("ObterContribuinte") or {}).get("contribuinte") or {}
    return contribuinte.get("regimeIva")


def dados_nif_empresa(nif, rede_obrigatoria=True):
    """Nome, regime e morada do NIF (serviço AGT; a morada vem do serviço antigo), com cache curta."""
    nif_limpo = limpar_nif(nif)
    chave = f"metagest_light:nif_empresa:{nif_limpo}"
    guardado = frappe.cache.get_value(chave)
    if guardado:
        return guardado

    agt = consultar_nif(nif_limpo, url_base=NIF_AGT_URL, obrigatorio_rede=rede_obrigatoria)
    resposta = {
        "valido": bool(agt["valido"]),
        "mensagem": agt["mensagem"],
        "nome": agt["nome"],
        "regime": agt["regime"],
        "regime_codigo": _codigo_regime(agt.get("dados")),
        "morada": None,
        "telefone": None,
        "rede_indisponivel": agt["rede_indisponivel"],
    }
    if agt["rede_indisponivel"]:
        return resposta

    if resposta["valido"]:
        # Serviço antigo: [nif, "", NOME, morada, telefone, email, estado, ""]
        try:
            antigo = consultar_nif(nif_limpo, url_base=NIF_ANTIGO_URL, obrigatorio_rede=False)
            dados = antigo.get("dados")
            if isinstance(dados, (list, tuple)) and len(dados) > 3 and dados[3]:
                resposta["morada"] = str(dados[3]).strip()
            if isinstance(dados, (list, tuple)) and len(dados) > 4 and dados[4]:
                resposta["telefone"] = str(dados[4]).strip()
        except Exception:
            frappe.log_error(title="Morada do NIF indisponível")

    frappe.cache.set_value(chave, resposta, expires_in_sec=600 if resposta["valido"] else 60)
    return resposta


@frappe.whitelist()
def validar_nif_empresa(nif: str):
    """Valida o NIF da Empresa e devolve nome, regime e morada."""
    frappe.only_for("System Manager")
    return dados_nif_empresa(nif, rede_obrigatoria=not frappe.conf.get("nif_rede_opcional"))
