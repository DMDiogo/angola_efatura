### Metagest Light

Validação, assinatura e comunicação de faturas no Frappe (Angola / AGT), sobre o Frappe Books.

**Compatibilidade:** Frappe e Frappe Books, branch `version-16`
(`bench get-app --branch version-16 https://github.com/frappe/frappe-books`).
A app não funciona com o branch `develop` do Frappe Books, porque os doctypes são diferentes.

### Instalação

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app $URL_OF_THIS_REPO --branch main
bench --site $SITE install-app metagest_light
bench --site $SITE migrate
```

Os Custom Fields são criados automaticamente no `install-app` e em cada `migrate`.

### Migrar de `angola_efatura`

```bash
bench --site $SITE uninstall-app angola_efatura
bench remove-app angola_efatura
bench get-app $URL_OF_THIS_REPO --branch main
bench --site $SITE install-app metagest_light
```

Os Custom Fields já existentes ficam na base de dados e são actualizados (não duplicados).

### Contributing

Esta app usa `pre-commit` (ruff, eslint, prettier, pyupgrade):

```bash
cd apps/metagest_light
pre-commit install
```

### License

mit
