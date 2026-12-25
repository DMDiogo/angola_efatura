import re

import frappe
from frappe import _
from frappe.model.naming import NamingSeries
from frappe_books.frappe_books.doctype.books_number_series.books_number_series import BooksNumberSeries
from frappe_books.series import series_pattern

from metagest_light.series_fiscais import PREFIXO_INTERNO, serie_agt_fiscal

# O Books recusa "/" no nome da série; a AGT usa-a (FT FT0226S4004N/1). Os restantes caracteres continuam recusados.
INVALIDOS_AGT = re.compile(r"[=?&%.#{}]")


class BooksNumberSeriesAGT(BooksNumberSeries):
    """Série de numeração que aceita a barra, como nas séries da AGT.

    Nas séries fiscais da AGT (nome terminado em "/"), os documentos levam o prefixo INT-, por
    exemplo INT-FT FT0226S4004N/7. O número oficial vai para o campo doc_agt, ao submeter.
    """

    @property
    def pattern(self) -> str:
        base = series_pattern(self.name, self.pad_zeros)
        return PREFIXO_INTERNO + base if serie_agt_fiscal(self.name, self.reference_type) else base

    def validate_series_name(self, name):
        if INVALIDOS_AGT.search(name or ""):
            frappe.throw(_("O nome de uma série não pode ter estes caracteres: = ? & % . # {{ }}"))
        NamingSeries(series_pattern(name, 1)).validate()
