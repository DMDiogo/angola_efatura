import frappe

from metagest_light.constantes import MAPA_MOTIVOS_ISENCAO

DT_ISENCOES = "Isencoes"
CAMPO_ITEM = "Books Item-codigo_isencao_iva"


def etiqueta(codigo, descricao):
    """Texto da opção no item: "M00 - Regime Transitório" (só o código, se não houver descrição)."""
    codigo = (codigo or "").strip()
    descricao = (descricao or "").strip()
    return f"{codigo} - {descricao}" if descricao else codigo


def opcoes_isencao():
    linhas = frappe.get_all(
        DT_ISENCOES, filters={"ativo": 1}, fields=["codigo", "descricao"], order_by="codigo asc"
    )
    return "\n" + "\n".join(etiqueta(l.codigo, l.descricao) for l in linhas)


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


def preparar_isencoes():
    """Cria as isenções que faltam, a partir das constantes, e alinha as opções do item."""
    if not frappe.db.exists("DocType", DT_ISENCOES):
        return
    for chave, motivo in MAPA_MOTIVOS_ISENCAO.items():
        codigo, _separador, descricao = chave.partition(" - ")
        codigo = codigo.strip()
        if not codigo or frappe.db.exists(DT_ISENCOES, codigo):
            continue
        doc = frappe.get_doc(
            {
                "doctype": DT_ISENCOES,
                "codigo": codigo,
                "descricao": descricao.strip(),
                "motivo": motivo,
                "ativo": 1,
            }
        )
        doc.flags.ignore_permissions = True
        doc.insert()
    sincronizar_opcoes_isencao()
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
