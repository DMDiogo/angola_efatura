import re

import frappe
from frappe_books.frappe_books.doctype.books_setup_wizard.books_setup_wizard import BooksSetupWizard

from metagest_light.constantes import PADRAO_NIF
from metagest_light.efatura import dados_nif_empresa, limpar_nif


class SetupWizardNIF(BooksSetupWizard):
    """Wizard do Books em que o NIF preenche o nome oficial, o regime, a morada e o telefone."""

    @frappe.whitelist()
    def preview(self):
        super().preview()
        self.preencher_dados_do_nif()

    def preencher_dados_do_nif(self):
        nif = limpar_nif(self.get("nif_empresa")) or ""

        # Só consulta quando o NIF está completo, para não validar (nem avisar) a meio da escrita.
        if not re.match(PADRAO_NIF, nif):
            self.estado_nif = ""
            return

        try:
            dados = dados_nif_empresa(nif, rede_obrigatoria=False)
        except Exception:
            frappe.log_error(title="Validação do NIF no wizard")
            dados = None
        finally:
            frappe.clear_messages()

        if not dados:
            self.estado_nif = "Não foi possível validar agora."
            return
        if dados.get("rede_indisponivel"):
            self.estado_nif = "Serviço indisponível. O NIF será validado ao submeter."
            return
        if not dados.get("valido"):
            self.estado_nif = ("✘ " + (dados.get("mensagem") or "NIF não encontrado."))[:140]
            return

        if dados.get("nome"):
            self.company_name = dados["nome"]
        self.morada_empresa = (dados.get("morada") or "")[:140]
        if dados.get("telefone") and not self.get("telefone_empresa"):
            self.telefone_empresa = dados["telefone"][:140]

        if dados.get("regime"):
            self.regime_fiscal_iva = dados["regime"]
            self.estado_nif = "✔ NIF validado."
        elif dados.get("regime_codigo"):
            self.estado_nif = f"✔ NIF validado. Regime {dados['regime_codigo']} não reconhecido: escolha-o."
        else:
            self.estado_nif = "✔ NIF validado."
