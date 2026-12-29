import re

import frappe
from frappe_books.frappe_books.doctype.books_party.books_party import BooksParty

from metagest_light.constantes import DT_PARTY, NIF_CONSUMIDOR_FINAL, PADRAO_NIF
from metagest_light.efatura import consultar_contribuinte_com_cache, garantir_endereco, limpar_nif


class BooksPartyNIF(BooksParty):
    """Cliente ou fornecedor novo: com um NIF válido, o nome oficial e a morada do validador
    substituem o que estiver escrito, ou preenchem o que estiver vazio, logo na pré-visualização.

    O nome só aparece no formulário com o patch ao frontend do Books (aplicar_patch_books.py): sem ele
    o formulário ignora o nome da pré-visualização, e o nome oficial é aplicado ao gravar
    (`definir_nome_do_cliente`).
    """

    @frappe.whitelist()
    def preview(self, changed: list[str] | None = None):
        super().preview(changed)
        self.preencher_pelo_nif()

    def preencher_pelo_nif(self):
        # Só em fichas novas: o nome de uma ficha já criada é o seu identificador.
        if not self.is_new():
            return

        nif = limpar_nif(self.get("tax_id"))
        if nif == NIF_CONSUMIDOR_FINAL or not re.match(PADRAO_NIF, nif):
            return

        try:
            resultado = consultar_contribuinte_com_cache(nif)
        except Exception:
            frappe.log_error(title="Nome e morada do cliente pelo NIF")
            return
        finally:
            frappe.clear_messages()

        if not resultado.get("valido") or resultado.get("rede_indisponivel"):
            return

        # Se já existe uma ficha com o nome oficial, o nome fica como está: ao gravar, o aviso explica.
        nome = resultado.get("nome")
        if nome and not frappe.db.exists(DT_PARTY, nome):
            self.name = nome
            self.set("__newname", nome)

        morada = resultado.get("endereco")
        if morada:
            try:
                self.address = garantir_endereco(morada)
            except Exception:
                frappe.log_error(title="Morada do cliente pelo NIF")
