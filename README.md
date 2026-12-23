# M Studio — API de separação de áudio

Backend inicial para separar uma música em seis stems usando Demucs `htdemucs_6s`:
vocals, drums, bass, guitar, piano e other.

## Executar localmente (ou em um servidor compatível)

Requer Python 3.10, FFmpeg e memória/CPU suficientes.

```bash
pip install -r requirements.txt
uvicorn app:app --host 0.0.0.0 --port 7860
```

Teste de saúde: `GET /health`

Separação: `POST /separate` com `multipart/form-data`, campo `file`.
A resposta é um ZIP com os WAVs separados.

## Implantação

O `Dockerfile` permite implantação em um serviço que aceite containers.
A separação em CPU pode ser muito lenta e pode exceder limites de hospedagem gratuita.
Para uso real, escolha um servidor com memória suficiente e, idealmente, GPU.
Custos, limites e disponibilidade dependem do provedor escolhido.

## Segurança e privacidade

- Não publique arquivos de áudio de outras pessoas sem autorização.
- O servidor processa o arquivo temporariamente e remove a pasta do trabalho após responder.
- Configure `CORS_ORIGINS` para a origem real do app em produção.
- Adicione autenticação, limites de uso, proteção contra abuso e política de privacidade antes de disponibilizar publicamente.
- Este exemplo não oferece fila, armazenamento permanente, login ou histórico de projetos.
