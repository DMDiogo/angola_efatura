"""Séries fiscais provisórias e número oficial (doc_agt), até a AGT atribuir as séries reais.

Formato das séries da AGT: <tipo> <série>/ , por exemplo "FT FT0226S4004N/". O nome do documento
leva o prefixo INT- (INT-FT FT0226S4004N/7, conta rascunhos) e o número fiscal, FT FT0226S4004N/1,
só se atribui ao submeter, no campo doc_agt, com um contador próprio e sem buracos.
"""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.custom.doctype.property_setter.property_setter import make_property_setter
from frappe.model.naming import make_autoname
from frappe.utils import get_datetime, now_datetime

PREFIXO_INTERNO = "INT-"
DIGITOS_DA_SERIE = 1
PRIMEIRO_NUMERO = 1

# (código, nome da série, descrição, tipo no Books, campo de "Books Defaults" que a usa por defeito)
SERIES_PROVISORIAS = (
    ("FT", "FT FTXXXXXXX/", "Facturas", "SalesInvoice", "sales_invoice_number_series"),
    ("NC", "NC NCXXXXX/", "Notas de Crédito", "SalesInvoice", None),
    ("PP", "PP PPXXXXX/", "Proformas", "SalesQuote", "sales_quote_number_series"),
    ("FF", "FF FFXXXX/", "Compras", "PurchaseInvoice", "purchase_invoice_number_series"),
    ("RC", "RC RCXXXXX/", "Recibos de Venda", "Payment", "payment_number_series"),
    ("RCC", "RCC RCCXXXXX/", "Recibos de Compra", "Payment", None),
    ("JV", "JV JVXXXXX/", "Contabilidade", "JournalEntry", "journal_entry_number_series"),
)
TIPO_POR_CODIGO = {serie[0]: serie[3] for serie in SERIES_PROVISORIAS}

# Documentos com número oficial (doc_agt). A contabilidade (JV) tem série mas não tem doc_agt.
TIPOS_FISCAIS = frozenset({"SalesInvoice", "SalesQuote", "PurchaseInvoice", "Payment"})
DOCTYPES_FISCAIS = ("Books Sales Quote", "Books Sales Invoice", "Books Payment", "Books Purchase Invoice")


def serie_agt_fiscal(nome, tipo):
    """Série no formato da AGT (nome terminado em barra) de um documento fiscal."""
    return (nome or "").strip().endswith("/") and tipo in TIPOS_FISCAIS


def serie_para(codigo, tipo):
    """Nome da série a usar para o código (FT, NC...): as adquiridas à AGT primeiro, depois as provisórias."""
    campos = ["name"]
    ordem = "creation desc"
    if frappe.db.has_column("Books Number Series", "serie_adquirida_agt"):
        campos.append("serie_adquirida_agt")
        ordem = "serie_adquirida_agt desc, creation desc"
    linhas = frappe.get_all(
        "Books Number Series",
        filters={"reference_type": tipo, "name": ["like", f"{codigo} %/"]},
        fields=campos,
        order_by=ordem,
        limit=1,
    )
    return linhas[0].name if linhas else None


def garantir_series_provisorias():
    """Cria as séries que faltam. Devolve {campo de Books Defaults: nome da série} para as que são por defeito."""
    por_defeito = {}
    for _codigo, nome, _descricao, tipo, campo in SERIES_PROVISORIAS:
        if not frappe.db.exists("Books Number Series", nome):
            serie = frappe.get_doc(
                {
                    "doctype": "Books Number Series",
                    "name": nome,
                    "reference_type": tipo,
                    "start": PRIMEIRO_NUMERO,
                    "pad_zeros": DIGITOS_DA_SERIE,
                }
            )
            serie.flags.ignore_permissions = True
            serie.insert()
        if campo:
            por_defeito[campo] = nome
    return por_defeito


def aplicar_series_nos_defaults(doc, method=None):
    """Durante o setup, os Defaults passam a usar as séries provisórias em vez de SINV-, PINV-, etc."""
    if not frappe.flags.get("metagest_em_setup"):
        return
    for campo, nome in garantir_series_provisorias().items():
        doc.set(campo, nome)


def criar_campos_doc_agt():
    """Campo doc_agt (número oficial) nos documentos fiscais, e a série só de leitura."""
    for doctype in DOCTYPES_FISCAIS:
        if not frappe.db.exists("DocType", doctype):
            continue
        meta = frappe.get_meta(doctype)
        campo = {
            "fieldname": "doc_agt",
            "label": "Documento AGT",
            "fieldtype": "Data",
            "read_only": 1,
            "no_copy": 1,
        }
        tem_serie = meta.has_field("number_series")
        if tem_serie:
            campo["insert_after"] = "number_series"
        create_custom_fields({doctype: [campo]}, update=True)
        if tem_serie:
            make_property_setter(doctype, "number_series", "read_only", "1", "Check")
        if doctype == "Books Sales Invoice" and meta.has_field("date"):
            make_property_setter(doctype, "date", "read_only", "1", "Check")
    frappe.db.commit()


def _codigo_da_serie(doc):
    if doc.doctype == "Books Sales Invoice":
        return "NC" if doc.get("return_against") else "FT"
    if doc.doctype == "Books Sales Quote":
        return "PP"
    if doc.doctype == "Books Purchase Invoice":
        return "FF"
    if doc.doctype == "Books Payment":
        return "RCC" if doc.get("payment_type") == "Pay" else "RC"
    return None


def _fixar_data(doc, ao_inserir):
    """Factura de venda: a data é a do momento em que é emitida; não se escolhe nem se recua."""
    if doc.doctype != "Books Sales Invoice":
        return
    agora = now_datetime()
    atual = get_datetime(doc.get("date")) if doc.get("date") else None
    if ao_inserir or not atual or atual.date() != agora.date():
        doc.date = agora


def escolher_serie(doc, method=None):
    """O servidor escolhe a série (a escolha manual não conta); um documento novo nunca herda número oficial."""
    doc.doc_agt = None
    _fixar_data(doc, True)
    codigo = _codigo_da_serie(doc)
    if not codigo:
        return
    nome = serie_para(codigo, TIPO_POR_CODIGO[codigo])
    if nome:
        doc.number_series = nome


def atribuir_doc_agt(doc, method=None):
    """Ao submeter, o documento recebe o número oficial da série, por exemplo FT FT0226S4004N/1.

    O contador fica bloqueado até ao fim da transacção: se o submit falhar, o número volta atrás.
    """
    _fixar_data(doc, False)
    if doc.get("doc_agt"):
        return
    serie = (doc.get("number_series") or "").strip()
    if not serie.endswith("/"):
        return
    numero = make_autoname(f"{serie}.#", doc.doctype, doc)
    if frappe.db.has_column(doc.doctype, "doc_agt") and frappe.db.exists(
        doc.doctype, {"doc_agt": numero, "name": ["!=", doc.name]}
    ):
        frappe.throw(_("O número {0} já foi atribuído a outro documento.").format(numero))
    doc.doc_agt = numero
