"""Constantes partilhadas entre os Custom Fields (setup_fields) e a lógica fiscal (efatura)."""

DEFAULT_NIF_URL = "https://demo.angolaerp.co.ao/api/method/aoerp_tools.util.angola.validar_nif"
NIF_AGT_URL = "https://demo.angolaerp.co.ao/api/method/aoerp_tools.util.angola.validar_nif_AGT"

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
