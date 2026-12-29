"""Patch ao frontend do Books: o nome oficial vindo do NIF substitui o nome escrito no formulário.

Edita frontend/models/baseModels/Party/Party.ts (um import e um método). Corre na pasta da app frappe_books:
    cd ~/frappe-bench-v16/apps/frappe_books
    python3 ~/aplicar_patch_books.py
e depois recompila a interface:
    yarn --cwd frontend build

Verifica tudo antes de escrever; se o ficheiro não for o esperado, não altera nada. Pode correr-se
outra vez (diz que já está aplicado). Repete-o depois de cada atualização do frappe_books.
"""

import os

CAMINHO = os.path.join("frontend", "models", "baseModels", "Party", "Party.ts")

IMPORT_ANTIGO = "import { Fyo } from 'fyo';\n"
IMPORT_NOVO = IMPORT_ANTIGO + "import type { DocValueMap } from 'fyo/core/types';\n"

ANCORA_METODO = "  static override previewMethod = 'preview';\n"
METODO = """  static override previewMethod = 'preview';

  /**
   * A new party takes the official name the server gives it from its NIF, in
   * place of the one typed. Until the NIF is valid the server sends back the
   * name it was sent, so nothing changes.
   */
  override applyPreview(previewed: DocValueMap) {
    super.applyPreview(previewed);
    if (this.notInserted && previewed.name && previewed.name !== this.name) {
      this.name = previewed.name as string;
    }
  }
"""


def main():
    assert os.path.exists(CAMINHO), f"não encontro {CAMINHO}: corre este script na pasta da app frappe_books"
    s = open(CAMINHO, encoding="utf-8").read()
    if "override applyPreview" in s:
        print("Já aplicado: o Party.ts já tem o applyPreview. Não alterei nada.")
        return
    assert s.count(IMPORT_ANTIGO) == 1, "Party.ts: import do Fyo não encontrado uma só vez"
    assert s.count(ANCORA_METODO) == 1, "Party.ts: âncora do previewMethod não encontrada uma só vez"
    s = s.replace(IMPORT_ANTIGO, IMPORT_NOVO).replace(ANCORA_METODO, METODO)
    open(CAMINHO, "w", encoding="utf-8").write(s)
    print("OK: Party.ts alterado. Agora: yarn --cwd frontend build")


main()
