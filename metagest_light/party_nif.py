import re

import frappe
from frappe_books.frappe_books.doctype.books_party.books_party import BooksParty

from metagest_light.constantes import NIF_CONSUMIDOR_FINAL, PADRAO_NIF
from metagest_light.efatura import consultar_contribuinte_com_cache, limpar_nif


class BooksPartyNIF(BooksParty):
    """Cliente do Books em que o NIF (Tax ID) preenche o nome oficial enquanto se escreve."""

    @frappe.whitelist()
    def preview(self, changed: list[str] | None = None):
        super().preview(changed)
        self.preencher_nome_pelo_nif()

    def preencher_nome_pelo_nif(self):
        # Só em registos novos: o nome de um cliente ou fornecedor já criado é o seu identificador.
        if not self.is_new():
            return

        nif = limpar_nif(self.get("tax_id"))
        if nif == NIF_CONSUMIDOR_FINAL or not re.match(PADRAO_NIF, nif):
            return

        try:
            resultado = consultar_contribuinte_com_cache(nif)
        except Exception:
            frappe.log_error(title="Nome do cliente pelo NIF")
            return
        finally:
            frappe.clear_messages()

        if resultado["valido"] and resultado.get("nome"):
            self.name = resultado["nome"]
