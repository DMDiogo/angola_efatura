import frappe
from frappe import _
from frappe.model.document import Document

from metagest_light.isencoes import etiqueta, sincronizar_opcoes_isencao


class Isencoes(Document):
    def validate(self):
        self.motivo = (self.motivo or "").strip()
        self.norma_aplicativa = (self.norma_aplicativa or "").strip()
        self.descricao = (self.descricao or "").strip()

    def on_update(self):
        sincronizar_opcoes_isencao()

    def on_trash(self):
        escolha = etiqueta(self.codigo, self.motivo)
        if frappe.db.exists("Books Item", {"codigo_isencao_iva": escolha}):
            frappe.throw(_("A isenção {0} está a ser usada por itens e não pode ser apagada.").format(self.codigo))

    def after_delete(self):
        sincronizar_opcoes_isencao()
