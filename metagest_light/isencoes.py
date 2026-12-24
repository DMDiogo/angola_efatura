import frappe

from metagest_light.constantes import MAPA_MOTIVOS_ISENCAO
from metagest_light.dados_isencoes import ISENCOES

DT_ISENCOES = "Isencoes"


def etiqueta(codigo, motivo):
    """Texto da opção no item: código e motivo, por exemplo M10 - Isento nos termos da alínea a)... Só o código, se não houver motivo."""
    codigo = (codigo or "").strip()
    motivo = (motivo or "").strip()
    return f"{codigo} - {motivo}" if motivo else codigo


def opcoes_isencao():
    linhas = frappe.get_all(
        DT_ISENCOES, filters={"ativo": 1}, fields=["codigo", "motivo"], order_by="codigo asc"
    )
    return "\n" + "\n".join(etiqueta(linha.codigo, linha.motivo) for linha in linhas)


def sincronizar_opcoes_isencao():
    """As opções de todos os campos de isenção (item, linhas de factura...) seguem as isenções activas."""
    opcoes = opcoes_isencao()
    campos = frappe.get_all(
        "Custom Field", filters={"fieldname": "codigo_isencao_iva"}, fields=["name", "dt", "options"]
    )
    for campo in campos:
        if campo.options != opcoes:
            frappe.db.set_value("Custom Field", campo.name, "options", opcoes, update_modified=False)
            frappe.clear_cache(doctype=campo.dt)


def alinhar_valores_guardados():
    """Itens já gravados com uma etiqueta antiga passam a ter a etiqueta actual do mesmo código.

    Só mexe nos itens (dados de base). As facturas já emitidas não se alteram.
    """
    if not frappe.db.has_column("Books Item", "codigo_isencao_iva"):
        return
    tem_motivo = frappe.db.has_column("Books Item", "motivo_isencao_iva")
    for linha in frappe.get_all(DT_ISENCOES, fields=["codigo", "motivo"]):
        nova = etiqueta(linha.codigo, linha.motivo)
        campos = "codigo_isencao_iva = %(nova)s"
        if tem_motivo:
            campos += ", motivo_isencao_iva = %(motivo)s"
        frappe.db.sql(
            f"UPDATE `tabBooks Item` SET {campos} "
            "WHERE codigo_isencao_iva LIKE %(prefixo)s AND codigo_isencao_iva != %(nova)s",
            {"nova": nova, "motivo": linha.motivo, "prefixo": f"{linha.codigo} - %"},
        )


def preparar_isencoes():
    """Cria as isenções que faltam (lista da AGT, como no demo) e alinha as opções e os itens."""
    if not frappe.db.exists("DocType", DT_ISENCOES):
        return
    for codigo, motivo, norma, descricao in ISENCOES:
        existente = frappe.db.get_value(DT_ISENCOES, codigo, ["name", "norma_aplicativa"], as_dict=True)
        if not existente:
            doc = frappe.get_doc(
                {
                    "doctype": DT_ISENCOES,
                    "codigo": codigo,
                    "motivo": motivo,
                    "norma_aplicativa": norma,
                    "descricao": descricao,
                    "ativo": 1,
                }
            )
            doc.flags.ignore_permissions = True
            doc.insert()
        elif not existente.norma_aplicativa:
            # Veio do preenchimento antigo (sem norma aplicativa): passa aos dados do demo.
            frappe.db.set_value(
                DT_ISENCOES,
                codigo,
                {"motivo": motivo, "norma_aplicativa": norma, "descricao": descricao},
                update_modified=False,
            )
    sincronizar_opcoes_isencao()
    alinhar_valores_guardados()
    frappe.db.commit()


def motivo_da_isencao(escolha):
    """Motivo (texto da factura) da isenção escolhida no item."""
    escolha = (escolha or "").strip()
    codigo = escolha.partition(" - ")[0].strip()
    if codigo:
        motivo = frappe.db.get_value(DT_ISENCOES, codigo, "motivo")
        if motivo:
            return motivo
    return MAPA_MOTIVOS_ISENCAO.get(escolha, escolha)
