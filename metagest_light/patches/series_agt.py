import frappe

from metagest_light.series_fiscais import garantir_series_provisorias


def execute():
    """Sites já configurados passam às séries provisórias da AGT (FT FTXXXXXXX/...); no setup é o wizard que as aplica."""
    if not frappe.db.get_single_value("Books Accounting Settings", "setup_complete"):
        return
    for campo, nome in garantir_series_provisorias().items():
        frappe.db.set_single_value("Books Defaults", campo, nome)
