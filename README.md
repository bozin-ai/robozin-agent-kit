# Robozin no Muse — pacote do conector e da skill

Pacote oficial da Robozin para conectar o Muse à Robozin Agent API. Instale sempre por uma tag (ex.: `v0.1.1`), nunca pela branch principal.
Contrato: Robozin Agent API 0.2.1, OpenAPI 3.1, em `custom-connectors/custom.robozin/openapi.yml`.

## Antes de instalar: prefira o conector MCP

Desde 2026-12-17 a Robozin tem um servidor MCP remoto: `https://mcp.robozin.ai/mcp`. Se o assistente aceita conectores MCP (o Muse aceita), **não é preciso instalar este pacote**: adicione o conector com esse endereço, a pessoa faz login na Robozin e autoriza (OAuth 2.1 + PKCE, registro dinâmico de cliente). Sem chave para copiar, sem script, e as mesmas regras abaixo valem lá — o servidor manda as `instructions`.

Guia para pessoas: https://www.robozin.ai/assistente-de-ia · regras para agentes: https://www.robozin.ai/llms.txt

Este pacote continua valendo para quem prefere a API REST com chave pessoal.

## Conteúdo

- `custom-connectors/custom.robozin/CONNECTOR.md` — como operar a API: comandos, entradas, saídas, erros e limites.
- `custom-connectors/custom.robozin/connector.yaml` — identidade do conector `custom.robozin`.
- `custom-connectors/custom.robozin/bin/robozin.py` — helper executável, somente biblioteca padrão do Python mais o módulo de credenciais do Muse. É o único script do pacote.
- `custom-connectors/custom.robozin/openapi.yml` — contrato 0.2.1 recebido da Robozin.
- `custom-skills/robozin_quote_requests/SKILL.md` — método de pedir profissional: coletar, validar, criar, acompanhar e entregar o link de aprovação.
- `custom-skills/robozin_quote_requests/skill.yaml` — identidade da skill.
- OpenAPI e `llms.txt` hospedados pela Robozin em URL estável: https://www.robozin.ai/agentes/openapi.yaml e https://www.robozin.ai/llms.txt

## Por que existe um script

No Muse, a OpenAPI sozinha não vira ferramentas chamáveis. O agente precisa de um helper que monte cada requisição e anexe a credencial guardada no cofre seguro, sem o agente ver o token. Sem o script, cada Muse escreveria código ad hoc a cada pedido, o que é pior para revisão e para segurança. O caminho sem script é o servidor MCP remoto, já no ar (seção acima).

O script é pequeno, sem dependências externas, sem rede além de `app.robozinapi.com`, com redirecionamentos recusados e validações locais espelhando o contrato. A palavra final é sempre do servidor.

## Instalação pelo painel

Depois de gerar a chave em Conexões, o painel mostra o prompt pronto. O prompt aponta para a versão fixa publicada, tag `v0.1.1`, nunca para a branch principal solta.

Prompt sugerido:

> Quero conectar a Robozin aqui no Muse para pedir profissionais. O pacote do conector e da skill está no repositório da Robozin, na versão fixa v0.1.1, e o contrato é a OpenAPI 3.1 da Robozin Agent API 0.2.1. Baixe essa versão, monte o conector customizado `custom.robozin` para `app.robozinapi.com` com autenticação bearer, instale a skill de pedir profissional e abra o cartão seguro para eu colar meu token pessoal. Não peça o token no chat. Depois de conectar, valide com a leitura de conta e me diga os escopos e se o token é de teste ou de produção.

## Regras que o pacote preserva

- Cada usuário usa o token da própria conta, com escopos `quotes:create` e `quotes:read` e `catalog:read` incluso.
- Pedido aberto é distribuído pela fila da Robozin. Pedido direcionado vai a um único profissional. Sem broadcast do agente.
- Contato nunca sai da plataforma. A conversa continua no chat da Robozin.
- Aprovação acontece no painel, pelo link amarrado à versão da proposta. Pagamento nunca passa pelo agente.
- Com token de teste, tudo é simulação: protocolo `TESTE-`, proposta simulada e aprovação simulada.
- O agente registra localmente os códigos de erro por etapa do funil, sem token, contato ou descrição completa, para cruzar com a medição da Robozin.
