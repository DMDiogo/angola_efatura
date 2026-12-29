"""Constantes partilhadas entre os Custom Fields (setup_fields) e a lógica fiscal (efatura)."""

# Doctypes do Frappe Books (branch version-16) usados pela app.
DT_SETTINGS = "Books Accounting Settings"  # dados da empresa (documento único)
DT_SETUP_WIZARD = "Books Setup Wizard"
DT_PARTY = "Books Party"  # clientes e fornecedores
DT_ITEM = "Books Item"
DT_SALES_INVOICE = "Books Sales Invoice"
DT_SALES_INVOICE_ITEM = "Books Sales Invoice Item"
DT_NUMBER_SERIES = "Books Number Series"
DT_TAX = "Books Tax"
DT_ADDRESS = "Books Address"

# Clientes, fornecedores e facturas (empresas e pessoas singulares).
DEFAULT_NIF_URL = "https://tl.angolaerp.co.ao/api/method/aoerp_tools.util.angola.validar_nif_AGT_all"
# Serviço antigo: só serve para a morada e o telefone no wizard.
NIF_ANTIGO_URL = "https://tl.angolaerp.co.ao/api/method/aoerp_tools.util.angola.validar_nif"
NIF_AGT_URL = "https://tl.angolaerp.co.ao/api/method/aoerp_tools.util.angola.validar_nif_AGT"

# NIF usado em vendas a "Consumidor Final" (não existe no serviço de validação).
NIF_CONSUMIDOR_FINAL = "999999999"

REGIME_GERAL = "Regime Geral"
REGIME_SIMPLIFICADO = "Regime Simplificado"
REGIME_EXCLUSAO = "Regime de Exclusão"
REGIMES_IVA = (REGIME_GERAL, REGIME_SIMPLIFICADO, REGIME_EXCLUSAO)

MAPA_MOTIVOS_ISENCAO = {
    "M00 - Regime Transitório": "Operação abrangida pelo regime transitório de IVA.",
    "M02 - Transmissão de bens e serviços não sujeita": "Operação fora do campo de incidência / não sujeita a IVA.",
    "M04 - Isento nos termos do CIVA": "Isenção de IVA nos termos do Código do Imposto sobre o Valor Acrescentado.",
}

# Opções de um campo Select do Frappe: uma por linha, a primeira vazia.
OPCOES_REGIME_IVA = "\n".join(REGIMES_IVA)
OPCOES_CODIGO_ISENCAO = "\n" + "\n".join(MAPA_MOTIVOS_ISENCAO)

# NIF "completo": empresa (10 dígitos) ou pessoa singular (9 dígitos + 2 letras + 3 dígitos).
PADRAO_NIF = r"^(\d{10}|\d{9}[A-Z]{2}\d{3})$"

# Só um cliente pode ter o NIF do consumidor final.
NOME_CLIENTE_DIVERSOS = "Cliente Diversos"

# O validador devolve a morada como texto livre, sem cidade. O Books exige cidade e país na morada.
PAIS_DAS_MORADAS = "Angola"
CIDADE_NAO_INFORMADA = "N/D"
