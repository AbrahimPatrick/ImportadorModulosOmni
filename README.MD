# Importador de Módulos Omni

Script em Python para baixar e extrair pacotes de módulos do Omni a partir de um CSV.

---

## O que faz

- Lê o CSV pelas colunas id_module e ds_module
- Monta a URL usando o ambiente informado
- Faz autenticação Basic Auth
- Baixa e extrai os ZIPs
- Remove os ZIPs
- Cria pastas no formato: module {id_module} - {ds_module}

---

## Requisitos

- Python 3.9+
- CSV com colunas id_module e ds_module

---

## Query para gerar o CSV

```sql
SELECT id_module, ds_module FROM CORE_MODULE (NOLOCK)
```

Salve o .csv gerado na raiz do projeto.

## Uso (PowerShell)

Com usuário e senha:

```powershell
python download_modules.py --csv "arquivo.csv" --env-url "https://seu-ambiente.plusoftomni.com.br/" --user "SEU_USUARIO" --password "SUA_SENHA"
```

## Com Base64:

```powershell
python download_modules.py --csv "arquivo.csv" --env-url "https://seu-ambiente.plusoftomni.com.br/" --auth-b64 "BASE64_AQUI"
```